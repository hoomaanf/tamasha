"""
Per-file bookmarks: named positions you can jump back to (PotPlayer's bookmarks).

A bookmark is added under its time and renamed later in Bookmarks…; it shows as a
golden tick under the seek bar and in Playback -> Bookmarks.
"""
from __future__ import annotations

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import QApplication, QMenu

from ..core.utils import fmt_time


class BookmarkFeature(QObject):
    def __init__(self, ctx):
        super().__init__(ctx.app)
        self.ctx = ctx
        self.seek = None
        self._dialog = None
        ctx.bookmarks.changed.connect(self._on_store)
        ctx.player.file_loaded.connect(lambda _path: self._refresh())
        ctx.player.stopped.connect(self._refresh)
        ctx.settings.changed.connect(self._on_setting)
        QTimer.singleShot(0, self.attach)        # the main window does not exist yet

    # ---- seek-bar marks ------------------------------------------------
    def attach(self) -> None:
        w = self.ctx.window
        if w is None or self.seek is not None:
            return
        try:
            self.seek = w.controls.seek
        except AttributeError:
            print("[bookmarks] no seek bar, bookmark marks disabled")
            return
        self._refresh()

    def _refresh(self) -> None:
        if self.seek is None:
            return
        times = self.ctx.bookmarks.times(self.ctx.player.path)
        self.seek.set_bookmarks(times if self.ctx.settings.get("seekbar.bookmark_marks", True) else [])

    def _on_store(self, media: str) -> None:
        if media == self.ctx.player.path:
            self._refresh()

    def _on_setting(self, key: str) -> None:
        if key == "seekbar.bookmark_marks":
            self._refresh()

    # ---- actions -------------------------------------------------------
    def add(self) -> None:
        player = self.ctx.player
        if not player.path:
            player.osd("Open a file first")
            return
        entry = self.ctx.bookmarks.add(player.path, player.position, fmt_time(player.position))
        player.osd(f"Bookmark {fmt_time(entry['t'])} added")

    def jump(self, seconds: float) -> None:
        self.ctx.player.seek(float(seconds), "absolute")

    def next(self) -> None:
        self._step(+1)

    def prev(self) -> None:
        self._step(-1)

    def _step(self, sign: int) -> None:
        player = self.ctx.player
        times = self.ctx.bookmarks.times(player.path)
        if not times:
            player.osd("No bookmarks in this file")
            return
        pos = player.position
        later = [t for t in times if t > pos + 0.5]
        earlier = [t for t in times if t < pos - 0.5]
        target = (min(later) if later else None) if sign > 0 else (max(earlier) if earlier else None)
        if target is None:
            player.osd("No more bookmarks")
            return
        player.seek(target, "absolute")

    def manage(self) -> None:
        if self._dialog is None:
            from ..ui.bookmarks import BookmarkDialog      # imported lazily: keeps startup fast
            parent = QApplication.activeModalWidget() or self.ctx.window
            self._dialog = BookmarkDialog(self.ctx, parent)
            self._dialog.destroyed.connect(self._dialog_gone)
        self._dialog.refresh()
        self._dialog.show()
        self._dialog.raise_()
        self._dialog.activateWindow()

    def _dialog_gone(self, *_args) -> None:
        self._dialog = None

    # ---- menu ----------------------------------------------------------
    def menu(self, menu: QMenu) -> None:
        items = self.ctx.bookmarks.list(self.ctx.player.path)
        for i, b in enumerate(items, 1):
            clock = fmt_time(b["t"])
            label = f"{i}. {b['n'] or clock}"
            if b["n"] and b["n"] != clock:
                label += f"   ({clock})"
            act = QAction(label, menu)
            act.triggered.connect(lambda _checked=False, t=b["t"]: self.jump(t))
            menu.addAction(act)
        if not items:
            act = QAction("No bookmarks in this file", menu)
            act.setEnabled(False)
            menu.addAction(act)
        menu.addSeparator()
        for action_id in ("bookmarks.add", "bookmarks.manage"):
            act = self.ctx.actions.qaction(action_id)
            if act is not None:
                menu.addAction(act)


def register(ctx):
    feature = BookmarkFeature(ctx)
    A = ctx.actions
    A.add("bookmarks.add", "Add bookmark", feature.add, "Ctrl+B")
    A.add("bookmarks.next", "Next bookmark", feature.next, "Ctrl+Alt+Right")
    A.add("bookmarks.prev", "Previous bookmark", feature.prev, "Ctrl+Alt+Left")
    A.add("bookmarks.manage", "Bookmarks…", feature.manage, "Ctrl+Shift+B")
    ctx.dynamic_menus["bookmarks"] = feature.menu