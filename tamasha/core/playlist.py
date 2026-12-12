from __future__ import annotations

import random

from PyQt6.QtCore import QObject, pyqtSignal


class Playlist(QObject):
    changed = pyqtSignal()
    current_changed = pyqtSignal(int)

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.items: list[str] = []
        self.current = -1

    # modes live in settings so they persist
    @property
    def repeat(self) -> str:
        return self.settings.get("playback.repeat", "off")

    @property
    def shuffle(self) -> bool:
        return bool(self.settings.get("playback.shuffle", False))

    def path_at(self, i: int):
        return self.items[i] if 0 <= i < len(self.items) else None

    def add(self, paths) -> int:
        paths = list(paths)
        if not paths:
            return -1
        first = len(self.items)
        self.items.extend(paths)
        self.changed.emit()
        return first

    def insert(self, index: int, paths) -> int:
        """Insert at `index` (clamped to the ends); returns where the first item landed."""
        paths = list(paths)
        if not paths:
            return -1
        index = max(0, min(int(index), len(self.items)))
        self.items[index:index] = paths
        if self.current >= index:
            self.current += len(paths)
        self.changed.emit()
        return index

    def clear(self) -> None:
        self.items.clear()
        self.current = -1
        self.changed.emit()
        self.current_changed.emit(-1)

    def remove(self, indices) -> None:
        idx = sorted(set(i for i in indices if 0 <= i < len(self.items)), reverse=True)
        if not idx:
            return
        removed_current = self.current in idx
        below = sum(1 for i in idx if i < self.current)
        for i in idx:
            self.items.pop(i)
        self.current = -1 if removed_current else self.current - below
        self.changed.emit()
        self.current_changed.emit(self.current)

    def set_current(self, i: int) -> None:
        self.current = i
        self.current_changed.emit(i)

    def reorder(self, order: list[int]) -> None:
        """order[k] = old index of the item that is now at position k. Does not emit changed."""
        if sorted(order) != list(range(len(self.items))):
            return
        self.items = [self.items[i] for i in order]
        self.current = order.index(self.current) if self.current in order else -1

    def move(self, indices, delta: int) -> None:
        """Shift the given rows by `delta` positions; a multi-selection keeps its order."""
        n = len(self.items)
        selected = {i for i in indices if 0 <= i < n}
        if not selected or delta == 0:
            return
        step = 1 if delta > 0 else -1
        order = list(range(n))              # order[pos] = original index now at pos
        positions = set(selected)
        for _ in range(abs(int(delta))):
            moved = False
            # move the row closest to the destination first, so a block keeps its order
            for p in sorted(positions, reverse=step > 0):
                q = p + step
                if q < 0 or q >= n or q in positions:
                    continue
                order[p], order[q] = order[q], order[p]
                positions.discard(p)
                positions.add(q)
                moved = True
            if not moved:
                break                       # already at the edge
        self.items = [self.items[i] for i in order]
        if self.current >= 0:
            self.current = order.index(self.current)
        self.changed.emit()

    def next_index(self, auto: bool = False):
        n = len(self.items)
        if n == 0:
            return None
        cur = self.current
        if auto and self.repeat == "one" and cur >= 0:
            return cur
        if self.shuffle and n > 1:
            return random.choice([i for i in range(n) if i != cur])
        nxt = cur + 1
        if nxt >= n:
            return 0 if self.repeat == "all" else None
        return nxt

    def prev_index(self):
        n = len(self.items)
        if n == 0:
            return None
        if self.shuffle and n > 1:
            return random.choice([i for i in range(n) if i != self.current])
        prv = self.current - 1
        if prv < 0:
            return n - 1 if self.repeat == "all" else None
        return prv
