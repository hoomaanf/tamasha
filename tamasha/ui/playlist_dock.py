"""
The playlist dock, PotPlayer style.

A row is "▶ 3. name …………… 12:34": the name is elided - the list never scrolls
sideways and the full name is the tooltip - and the duration sits on the right.
The bottom line is the playlist itself: number of items and total time.

Rows can be dragged inside the list to reorder, dragged in from a file manager to
add files (appended, or inserted where they were dropped), and moved with
Ctrl+Up / Ctrl+Down or the context menu.

Durations are read in the background by core/durations.py (a hidden mpv, cached
on disk), so the list never waits for them. Double-clicking the bottom line
forgets what was cached and reads everything again.
"""
from __future__ import annotations

import os

from PyQt6.QtCore import QEvent, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QKeySequence, QPalette, QShortcut
from PyQt6.QtWidgets import (
    QAbstractItemView, QApplication, QDockWidget, QLabel, QListWidget, QListWidgetItem, QMenu,
    QStyle, QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout, QWidget,
)

from ..core.durations import DurationCache
from ..core.utils import expand_paths, fmt_time


class PlaylistDelegate(QStyledItemDelegate):
    """Name on the left (elided), duration right-aligned on the same row."""

    TIME_ROLE = Qt.ItemDataRole.UserRole + 1
    PAD = 6

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        name = opt.text
        duration = str(index.data(self.TIME_ROLE) or "")
        opt.text = ""                                   # the style draws the background only
        style = opt.widget.style() if opt.widget is not None else QApplication.style()
        style.drawControl(QStyle.ControlElement.CE_ItemViewItem, opt, painter, opt.widget)

        rect = opt.rect.adjusted(self.PAD, 0, -self.PAD, 0)
        if rect.width() <= 0 or rect.height() <= 0:
            return
        painter.save()
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        painter.setPen(opt.palette.color(
            QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text))
        fm = painter.fontMetrics()
        if duration:
            w = fm.horizontalAdvance(duration)
            painter.drawText(QRect(rect.right() - w + 1, rect.top(), w, rect.height()),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, duration)
            rect.setRight(rect.right() - w - 10)
        painter.drawText(rect, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                         fm.elidedText(name, Qt.TextElideMode.ElideRight, max(0, rect.width())))
        painter.restore()


class PlaylistList(QListWidget):
    """The list itself: drag rows to reorder, drag files in from outside to add them."""

    files_dropped = pyqtSignal(list, int)               # paths, row to insert at (-1 = append)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.viewport().setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDropIndicatorShown(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
        else:
            super().dragEnterEvent(event)

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragMoveEvent(event)

    def dropEvent(self, event):
        if event.mimeData().hasUrls():
            paths = [u.toLocalFile() or u.toString() for u in event.mimeData().urls()]
            row = self.indexAt(event.position().toPoint()).row()     # -1: below the last row
            event.setDropAction(Qt.DropAction.CopyAction)
            event.accept()
            # never rebuild the list from inside its own drop handler: Qt is still using it
            QTimer.singleShot(0, lambda: self.files_dropped.emit(paths, row))
            return
        super().dropEvent(event)                    # the list reordering itself


class PlaylistDock(QDockWidget):
    def __init__(self, ctx, parent=None):
        super().__init__("Playlist", parent)
        self.setObjectName("PlaylistDock")
        self.ctx = ctx
        self.durations = DurationCache(self)

        self.list = PlaylistList()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.list.setItemDelegate(PlaylistDelegate(self.list))
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.list.setWordWrap(False)

        self.total = QLabel()
        self.total.setObjectName("PlaylistTotal")
        self.total.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.total.setContentsMargins(8, 4, 12, 4)      # keep the time off the edge
        self.total.setToolTip("Double-click to recalculate the whole playlist time")
        self.total.installEventFilter(self)

        sheet = QWidget()
        lay = QVBoxLayout(sheet)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.list, 1)
        lay.addWidget(self.total)
        self.setWidget(sheet)

        pl = ctx.playlist
        pl.changed.connect(self.refresh)
        pl.current_changed.connect(lambda _i: self.refresh())
        self.list.itemDoubleClicked.connect(lambda it: ctx.session.play_index(self.list.row(it)))
        self.list.model().rowsMoved.connect(self._on_moved)
        self.list.customContextMenuRequested.connect(self._menu)
        self.list.itemSelectionChanged.connect(self._update_total)
        self.list.files_dropped.connect(self._add_paths)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.list, activated=self._remove_selected)
        for keys, delta in (("Ctrl+Up", -1), ("Ctrl+Down", +1)):
            shortcut = QShortcut(QKeySequence(keys), self.list,
                                 activated=lambda d=delta: self._move_selected(d))
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        self.durations.ready.connect(self._on_duration)
        ctx.settings.changed.connect(self._on_setting)
        ctx.app.aboutToQuit.connect(self.durations.shutdown)
        self.refresh()

    # ---- rows ----------------------------------------------------------
    def refresh(self) -> None:
        pl = self.ctx.playlist
        self.list.clear()
        for i, path in enumerate(pl.items):
            name = path if "://" in path else os.path.basename(path)
            mark = "▶ " if i == pl.current else ""
            item = QListWidgetItem(f"{mark}{i + 1}. {name}")
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setData(PlaylistDelegate.TIME_ROLE, self._time_text(path))
            item.setToolTip(path)                       # full name (and where it lives)
            self.list.addItem(item)
        if self._auto():
            self.durations.request(pl.items)
        self._update_total()

    def _time_text(self, path: str, duration: float | None = None) -> str:
        if duration is None:
            duration = self.durations.get(path)
        return fmt_time(duration) if duration else ""

    def _on_duration(self, path: str, seconds: float) -> None:
        items = self.ctx.playlist.items
        for row, item_path in enumerate(items):
            if item_path != path:
                continue
            item = self.list.item(row)
            if item is not None:
                item.setData(PlaylistDelegate.TIME_ROLE, self._time_text(path, seconds))
        self._update_total()

    # ---- adding files by drag & drop -----------------------------------
    def _add_paths(self, paths, row: int) -> None:
        files = expand_paths(paths)
        if not files:
            return
        pl = self.ctx.playlist
        at = pl.insert(row, files) if row >= 0 else pl.add(files)
        if not self.list.selectedItems():
            item = self.list.item(at)
            if item is not None:
                self.list.scrollToItem(item)
        if pl.current < 0:                  # nothing was playing: start what was dropped
            self.ctx.session.play_index(at)

    # ---- bottom line ---------------------------------------------------
    def _auto(self) -> bool:
        return bool(self.ctx.settings.get("playlist.auto_duration", True))

    def _update_total(self) -> None:
        items = self.ctx.playlist.items
        if not items:
            self.total.setText("Playlist is empty")
            return
        local = [p for p in items if "://" not in p]
        durations = [self.durations.get(p) for p in local]
        pending = sum(1 for d in durations if d is None)
        seconds = sum(d for d in durations if d)

        parts = [f"{len(items)} item{'' if len(items) == 1 else 's'}"]
        if seconds:
            parts.append(f"{fmt_time(seconds)} total")
        if pending:
            parts.append("…" if self._auto() else "double-click to total")

        selected = sorted(self.list.row(i) for i in self.list.selectedItems())
        if len(selected) > 1:                           # PotPlayer shows the selection too
            have = [self.durations.get(items[r]) or 0.0 for r in selected if r < len(items)]
            sel_seconds = sum(have)
            parts.insert(0, f"{len(selected)} selected" +
                         (f" · {fmt_time(sel_seconds)}" if sel_seconds else ""))
        self.total.setText("   ·   ".join(parts))

    def recalculate(self) -> None:
        """Forget the cached durations and read the whole playlist again."""
        items = self.ctx.playlist.items
        self.durations.forget(items)
        for row in range(self.list.count()):
            item = self.list.item(row)
            if item is not None:
                item.setData(PlaylistDelegate.TIME_ROLE, "")
        self.durations.request(items)
        self._update_total()

    def eventFilter(self, obj, event):
        if obj is self.total and event.type() == QEvent.Type.MouseButtonDblClick:
            self.recalculate()
            return True
        return False

    def _on_setting(self, key: str) -> None:
        if key == "playlist.auto_duration":
            if self._auto():
                self.durations.request(self.ctx.playlist.items)
            self._update_total()

    # ---- the list itself ------------------------------------------------
    def _on_moved(self, *_):
        order = [self.list.item(r).data(Qt.ItemDataRole.UserRole) for r in range(self.list.count())]
        self.ctx.playlist.reorder(order)
        QTimer.singleShot(0, self.refresh)   # rebuild labels once the drop has finished

    def _move_selected(self, delta: int) -> None:
        items = self.ctx.playlist.items
        rows = sorted({self.list.row(i) for i in self.list.selectedItems()})
        if not rows:
            return
        moved = [items[r] for r in rows]
        self.ctx.playlist.move(rows, delta)          # emits changed -> refresh()
        self.list.clearSelection()
        for row, path in enumerate(self.ctx.playlist.items):
            if path in moved:
                item = self.list.item(row)
                if item is not None:
                    item.setSelected(True)
        if rows:
            self.list.scrollToItem(self.list.item(max(0, min(len(items) - 1, rows[0] + delta))))

    def _remove_selected(self) -> None:
        self.ctx.playlist.remove([self.list.row(i) for i in self.list.selectedItems()])

    def _menu(self, pos) -> None:
        menu = QMenu(self)
        item = self.list.itemAt(pos)
        if item is not None:
            menu.addAction("Play", lambda: self.ctx.session.play_index(self.list.row(item)))
            menu.addAction("Remove", self._remove_selected)
            menu.addSeparator()
            menu.addAction("Move up", lambda: self._move_selected(-1))
            menu.addAction("Move down", lambda: self._move_selected(+1))
            menu.addSeparator()
        menu.addAction("Recalculate the total time", self.recalculate)
        menu.addAction("Clear playlist", self.ctx.playlist.clear)
        menu.exec(self.list.mapToGlobal(pos))