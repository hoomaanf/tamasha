from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QWidget

from .. import APP_NAME
from ..core.utils import SUB_EXTS
from .control_bar import ControlBar
from .gl_video import GLVideoWidget
from .icons import app_icon
from .menus import build_context_menu
from .playlist_dock import PlaylistDock

AUTOHIDE_MS = 2500


class MainWindow(QMainWindow):
    fullscreen_changed = pyqtSignal(bool)

    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        ctx.window = self
        s = ctx.settings
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.setAcceptDrops(True)

        self.video = GLVideoWidget(ctx.player)
        self.controls = ControlBar(ctx)
        central = QWidget()
        central.setObjectName("Central")
        lay = QVBoxLayout(central)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.video, 1)
        lay.addWidget(self.controls, 0)
        self.setCentralWidget(central)

        self.playlist_dock = PlaylistDock(ctx, self)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.playlist_dock)
        self.playlist_dock.setVisible(bool(s.get("ui.playlist_visible")))
        self._persist_dock = True
        self.playlist_dock.visibilityChanged.connect(self._on_dock_visibility)

        self.resize(int(s.get("window.width")), int(s.get("window.height")))
        if s.get("window.always_on_top"):
            self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)

        # every registered action becomes a window shortcut (also those added later by plugins)
        for a in ctx.actions.all():
            self.addAction(a)
        ctx.actions.action_added.connect(self.addAction)

        # fullscreen auto-hide
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.setInterval(AUTOHIDE_MS)
        self._hide_timer.timeout.connect(self._autohide)
        self._was_maximized = False
        self._dock_was_visible = False

        # single click is delayed so a double click doesn't also fire it
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(lambda: self._mouse_action("click"))

        v = self.video
        v.clicked.connect(lambda: self._click_timer.start(QApplication.doubleClickInterval()))
        v.double_clicked.connect(self._on_double)
        v.middle_clicked.connect(lambda: self._mouse_action("middle_click"))
        v.wheel_scrolled.connect(lambda d: self._mouse_action("wheel_up" if d > 0 else "wheel_down"))
        v.context_requested.connect(self._show_menu)
        v.mouse_moved.connect(self._on_mouse_moved)

        self.fullscreen_changed.connect(lambda on: ctx.actions.set_checked("view.fullscreen", on))
        ctx.player.title_changed.connect(self._on_title)
        ctx.player.error.connect(lambda m: print(f"[mpv] {m}"))

    # ---- mouse bindings ------------------------------------------------
    def _mouse_action(self, gesture: str) -> None:
        action_id = self.ctx.settings.get(f"mouse.{gesture}")
        if action_id:
            self.ctx.actions.trigger(action_id)

    def _on_double(self) -> None:
        self._click_timer.stop()
        self._mouse_action("double_click")

    def _show_menu(self, global_pos: QPoint) -> None:
        self._click_timer.stop()
        menu = build_context_menu(self.ctx, self)
        self.video.unsetCursor()
        menu.exec(global_pos)
        menu.deleteLater()

    # ---- fullscreen ----------------------------------------------------
    def set_fullscreen(self, on: bool) -> None:
        if on == self.isFullScreen():
            return
        self._persist_dock = False
        if on:
            self._was_maximized = self.isMaximized()
            self._dock_was_visible = self.playlist_dock.isVisible()
            self.playlist_dock.hide()
            self.showFullScreen()
            self._arm_autohide()
        else:
            self._hide_timer.stop()
            self.controls.show()
            self.video.unsetCursor()
            self.showMaximized() if self._was_maximized else self.showNormal()
            if self._dock_was_visible:
                self.playlist_dock.show()
        self._persist_dock = True
        self.fullscreen_changed.emit(on)

    def _arm_autohide(self) -> None:
        self.controls.show()
        self.video.unsetCursor()
        self._hide_timer.start()

    def _autohide(self) -> None:
        if not self.isFullScreen():
            return
        if self.controls.underMouse():
            self._hide_timer.start()
            return
        self.controls.hide()
        self.video.setCursor(Qt.CursorShape.BlankCursor)

    def _on_mouse_moved(self) -> None:
        if self.isFullScreen():
            self._arm_autohide()

    # ---- misc ----------------------------------------------------------
    def _on_title(self, title: str) -> None:
        self.setWindowTitle(f"{title} - {APP_NAME}" if title else APP_NAME)

    def _on_dock_visibility(self, visible: bool) -> None:
        self.ctx.actions.set_checked("playlist.toggle", visible)
        if self._persist_dock and not self.isFullScreen():
            self.ctx.settings.set("ui.playlist_visible", visible)

    def bring_to_front(self) -> None:
        if self.isMinimized():
            self.showNormal()
        self.show()
        self.raise_()
        self.activateWindow()

    # drag & drop: media -> play (Shift = append), subtitle files -> load into current video
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        paths = [u.toLocalFile() or u.toString() for u in e.mimeData().urls()]
        subs = [p for p in paths if "." + p.rsplit(".", 1)[-1].lower() in SUB_EXTS]
        if subs and len(subs) == len(paths) and self.ctx.player.path:
            for p in subs:
                self.ctx.player.add_subtitle(p)
            return
        append = bool(e.modifiers() & Qt.KeyboardModifier.ShiftModifier)
        self.ctx.session.open_paths(paths, append=append)

    def closeEvent(self, e):
        s = self.ctx.settings
        if not self.isFullScreen():
            s.set("window.maximized", self.isMaximized())
            if not self.isMaximized():
                s.set("window.width", self.width())
                s.set("window.height", self.height())
        self.ctx.shutdown()
        super().closeEvent(e)
