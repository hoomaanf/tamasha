from __future__ import annotations

import argparse
import copy
import os
import signal
import sys
import traceback

from PyQt6.QtCore import QCoreApplication, Qt, QTimer
from PyQt6.QtGui import QSurfaceFormat
from PyQt6.QtWidgets import QApplication

from . import APP_ID, APP_NAME, VERSION


def _excepthook(t, v, tb):
    # PyQt6 aborts the whole app on an unhandled exception inside a slot unless a hook is installed.
    traceback.print_exception(t, v, tb)


def _parse_args(argv):
    ap = argparse.ArgumentParser(prog="tamasha", description=f"{APP_NAME} media player")
    ap.add_argument("paths", nargs="*", help="files, folders or URLs")
    ap.add_argument("--new-instance", action="store_true", help="don't hand over to a running instance")
    args, rest = ap.parse_known_args(argv[1:])  # unknown args (e.g. -platform) go to Qt
    return args, [argv[0]] + rest


def main(argv=None) -> int:
    sys.excepthook = _excepthook
    argv = list(sys.argv if argv is None else argv)
    args, qt_argv = _parse_args(argv)

    # --- OpenGL setup must happen before QApplication ---
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    fmt = QSurfaceFormat()
    fmt.setRenderableType(QSurfaceFormat.RenderableType.OpenGLES)
    fmt.setVersion(3, 2)
    QSurfaceFormat.setDefaultFormat(fmt)

    app = QApplication(qt_argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(VERSION)
    app.setDesktopFileName(APP_ID)   # Wayland app-id: matches packaging/tamasha.desktop

    from .core.bookmarks import Bookmarks
    from .core.context import AppContext
    from .core.history import History
    from .core.actions import ActionRegistry
    from .core.player import Player
    from .core.playlist import Playlist
    from .core.session import Session
    from .core.settings import Settings
    from .core.single_instance import SingleInstance
    from .core.utils import is_url
    from .features import load_all
    from .ui.main_window import MainWindow
    from .ui.menus import DEFAULT_LAYOUT
    from .ui.theme import apply_theme

    settings = Settings()
    paths = [p if is_url(p) else os.path.abspath(os.path.expanduser(p)) for p in args.paths]

    single = SingleInstance(f"{APP_ID}-{os.getuid()}")
    if settings.get("general.single_instance") and not args.new_instance:
        if single.try_send(paths):
            # say so: a silent exit looks like "the app does not start at all"
            print(f"{APP_NAME} is already running - handed it the file(s). "
                  f"Use --new-instance for a second window.")
            return 0   # handed over to the running instance

    apply_theme(app, settings)

    player = Player(settings)
    playlist = Playlist(settings)
    history = History()
    bookmarks = Bookmarks()
    session = Session(settings, player, playlist, history)
    actions = ActionRegistry(settings)
    ctx = AppContext(app, settings, actions, player, playlist, history, session, bookmarks=bookmarks)
    ctx.menu_layout = copy.deepcopy(DEFAULT_LAYOUT)

    load_all(ctx)                       # features + user plugins register their actions here
    window = MainWindow(ctx)

    def handle_message(msg_paths):
        window.bring_to_front()
        if msg_paths:
            session.open_paths(msg_paths)

    single.listen()
    single.message.connect(handle_message)

    if settings.get("window.maximized"):
        window.showMaximized()
    else:
        window.show()
    if paths:
        session.open_paths(paths)

    # Ctrl+C in the terminal closes cleanly
    signal.signal(signal.SIGINT, lambda *_: app.quit())
    tick = QTimer()
    tick.start(500)
    tick.timeout.connect(lambda: None)
    app.aboutToQuit.connect(ctx.shutdown)

    for key, ids in actions.conflicts().items():
        print(f"[hotkeys] conflict on {key}: {', '.join(ids)}")

    return app.exec()
