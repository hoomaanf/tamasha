"""
The bookmark manager: the named positions of the file that is playing.

Modeless, like the equalizer, so playback keeps going while you tidy the list.
Bookmarks are added instantly under their time; this window is where they get
their names.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
    QPushButton, QVBoxLayout,
)

from ..core.utils import fmt_time


class BookmarkDialog(QDialog):
    def __init__(self, ctx, parent=None):
        super().__init__(parent)
        self.ctx = ctx
        self.setWindowTitle("Bookmarks")
        self.setModal(False)
        self.resize(520, 340)

        self.where = QLabel()
        self.where.setWordWrap(True)
        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _item: self._jump())

        self.b_add = QPushButton("Add at current position")
        self.b_jump = QPushButton("Jump")
        self.b_rename = QPushButton("Rename…")
        self.b_delete = QPushButton("Delete")
        self.b_close = QPushButton("Close")
        self.b_add.clicked.connect(self._add)
        self.b_jump.clicked.connect(self._jump)
        self.b_rename.clicked.connect(self._rename)
        self.b_delete.clicked.connect(self._delete)
        self.b_close.clicked.connect(self.close)

        buttons = QHBoxLayout()
        buttons.addWidget(self.b_add)
        buttons.addStretch(1)
        buttons.addWidget(self.b_jump)
        buttons.addWidget(self.b_rename)
        buttons.addWidget(self.b_delete)
        buttons.addWidget(self.b_close)

        lay = QVBoxLayout(self)
        lay.addWidget(self.where)
        lay.addWidget(self.list, 1)
        lay.addLayout(buttons)

        ctx.bookmarks.changed.connect(lambda _media: self.refresh())
        ctx.player.file_loaded.connect(lambda _path: self.refresh())
        self.refresh()

    # ---- data ----------------------------------------------------------
    def _media(self) -> str | None:
        return self.ctx.player.path

    def _selected_id(self) -> int | None:
        item = self.list.currentItem()
        return None if item is None else item.data(Qt.ItemDataRole.UserRole)

    def refresh(self) -> None:
        media = self._media()
        items = self.ctx.bookmarks.list(media)
        self.list.clear()
        for i, b in enumerate(items, 1):
            clock = fmt_time(b["t"])
            label = f"{i:>2}.  {clock}"
            if b["n"] and b["n"] != clock:
                label += f"    {b['n']}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, b["id"])
            self.list.addItem(item)
        if not items:
            item = QListWidgetItem("No bookmarks in this file" if media else "Nothing is playing")
            item.setFlags(Qt.ItemFlag.NoItemFlags)
            self.list.addItem(item)
        if media:
            name = media if "://" in media else Path(media).name
            self.where.setText(f"{name}  —  {len(items)} bookmark" + ("" if len(items) == 1 else "s"))
        else:
            self.where.setText("")
        for b in (self.b_jump, self.b_rename, self.b_delete):
            b.setEnabled(bool(items))
        self.b_add.setEnabled(bool(media))

    # ---- buttons -------------------------------------------------------
    def _add(self) -> None:
        media, player = self._media(), self.ctx.player
        if not media:
            return
        entry = self.ctx.bookmarks.add(media, player.position, fmt_time(player.position))
        for row in range(self.list.count()):          # select the bookmark we just made
            item = self.list.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == entry["id"]:
                self.list.setCurrentItem(item)
                break

    def _jump(self) -> None:
        media, id = self._media(), self._selected_id()
        if not media or id is None:
            return
        entry = self.ctx.bookmarks.get(media, id)
        if entry is not None:
            self.ctx.player.seek(entry["t"], "absolute")

    def _rename(self) -> None:
        media, id = self._media(), self._selected_id()
        if not media or id is None:
            return
        entry = self.ctx.bookmarks.get(media, id)
        if entry is None:
            return
        text, ok = QInputDialog.getText(self, "Rename bookmark", "Name:",
                                        QLineEdit.EchoMode.Normal, entry["n"])
        if ok:
            self.ctx.bookmarks.rename(media, id, text)

    def _delete(self) -> None:
        media, id = self._media(), self._selected_id()
        if media and id is not None:
            self.ctx.bookmarks.remove(media, id)