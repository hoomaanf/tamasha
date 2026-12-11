from __future__ import annotations

import os

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QShortcut, QKeySequence
from PyQt6.QtWidgets import QAbstractItemView, QDockWidget, QListWidget, QListWidgetItem, QMenu


class PlaylistDock(QDockWidget):
    def __init__(self, ctx, parent=None):
        super().__init__("Playlist", parent)
        self.setObjectName("PlaylistDock")
        self.ctx = ctx
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.list.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list.setFocusPolicy(Qt.FocusPolicy.ClickFocus)
        self.setWidget(self.list)

        pl = ctx.playlist
        pl.changed.connect(self.refresh)
        pl.current_changed.connect(lambda _i: self.refresh())
        self.list.itemDoubleClicked.connect(lambda it: ctx.session.play_index(self.list.row(it)))
        self.list.model().rowsMoved.connect(self._on_moved)
        self.list.customContextMenuRequested.connect(self._menu)
        QShortcut(QKeySequence(Qt.Key.Key_Delete), self.list, activated=self._remove_selected)
        self.refresh()

    def refresh(self) -> None:
        pl = self.ctx.playlist
        self.list.clear()
        for i, path in enumerate(pl.items):
            name = path if "://" in path else os.path.basename(path)
            mark = "▶ " if i == pl.current else ""
            item = QListWidgetItem(f"{mark}{i + 1}. {name}")
            item.setData(Qt.ItemDataRole.UserRole, i)
            item.setToolTip(path)
            self.list.addItem(item)

    def _on_moved(self, *_):
        order = [self.list.item(r).data(Qt.ItemDataRole.UserRole) for r in range(self.list.count())]
        self.ctx.playlist.reorder(order)
        QTimer.singleShot(0, self.refresh)   # rebuild labels once the drop has finished

    def _remove_selected(self) -> None:
        self.ctx.playlist.remove([self.list.row(i) for i in self.list.selectedItems()])

    def _menu(self, pos) -> None:
        menu = QMenu(self)
        item = self.list.itemAt(pos)
        if item is not None:
            menu.addAction("Play", lambda: self.ctx.session.play_index(self.list.row(item)))
            menu.addAction("Remove", self._remove_selected)
            menu.addSeparator()
        menu.addAction("Clear playlist", self.ctx.playlist.clear)
        menu.exec(self.list.mapToGlobal(pos))
