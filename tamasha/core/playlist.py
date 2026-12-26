from __future__ import annotations

import os
import random

from PyQt6.QtCore import QObject, pyqtSignal

from .utils import natural_key


class Playlist(QObject):
    changed = pyqtSignal()
    current_changed = pyqtSignal(int)
    MAX_UNDO = 20

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.items: list[str] = []
        self.current = -1
        self._undo: list[tuple[list[str], int]] = []

    # modes live in settings so they persist
    @property
    def repeat(self) -> str:
        return self.settings.get("playback.repeat", "off")

    @property
    def shuffle(self) -> bool:
        return bool(self.settings.get("playback.shuffle", False))

    # ---- undo -----------------------------------------------------------
    def _snapshot(self) -> None:
        self._undo.append((list(self.items), self.current))
        if len(self._undo) > self.MAX_UNDO:
            del self._undo[0]

    def can_undo(self) -> bool:
        return bool(self._undo)

    def undo(self) -> bool:
        if not self._undo:
            return False
        current_path = self.path_at(self.current)
        items, old_current = self._undo.pop()
        self.items = items
        if current_path in self.items:
            self.current = self.items.index(current_path)
        elif 0 <= old_current < len(self.items):
            self.current = old_current
        else:
            self.current = -1
        self.changed.emit()
        self.current_changed.emit(self.current)
        return True

    # ---- editing --------------------------------------------------------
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

    def replace(self, paths, current: int = -1, undo: bool = True) -> None:
        items = list(paths)
        if not items:
            self.clear()
            return
        if undo:
            self._snapshot()
        self.items = items
        self.current = current if 0 <= current < len(items) else -1
        self.changed.emit()
        self.current_changed.emit(self.current)

    def clear(self) -> None:
        if self.items:
            self._snapshot()
        self.items.clear()
        self.current = -1
        self.changed.emit()
        self.current_changed.emit(-1)

    def remove(self, indices) -> None:
        idx = sorted(set(i for i in indices if 0 <= i < len(self.items)), reverse=True)
        if not idx:
            return
        self._snapshot()
        removed_current = self.current in idx
        below = sum(1 for i in idx if i < self.current)
        for i in idx:
            self.items.pop(i)
        self.current = -1 if removed_current else self.current - below
        self.changed.emit()
        self.current_changed.emit(self.current)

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
        new_items = [self.items[i] for i in order]
        if new_items == self.items:
            return
        self._snapshot()
        self.items = new_items
        if self.current >= 0:
            self.current = order.index(self.current)
        self.changed.emit()

    def move_next(self, indices) -> bool:
        """Move selected entries to just after the playing item (or to the top)."""
        idx = sorted(set(i for i in indices
                         if 0 <= i < len(self.items) and i != self.current))
        if not idx:
            return False
        current_path = self.path_at(self.current)
        picked = [self.items[i] for i in idx]
        picked_set = set(idx)
        remaining = [item for i, item in enumerate(self.items) if i not in picked_set]
        if current_path is not None and current_path in remaining:
            pos = remaining.index(current_path) + 1
        else:
            pos = 0
        new_items = remaining[:pos] + picked + remaining[pos:]
        if new_items == self.items:
            return False
        self._snapshot()
        self.items = new_items
        if current_path is not None and current_path in self.items:
            self.current = self.items.index(current_path)
        self.changed.emit()
        self.current_changed.emit(self.current)
        return True

    def sort(self, key: str = "name") -> None:
        if len(self.items) < 2:
            return
        current_path = self.path_at(self.current)

        def sort_key(item: str):
            if "://" in item:
                label = item
            else:
                label = item if key == "path" else os.path.basename(item)
            return natural_key(label)

        new_items = sorted(self.items, key=sort_key)
        if new_items == self.items:
            return
        self._snapshot()
        self.items = new_items
        if current_path is not None and current_path in self.items:
            self.current = self.items.index(current_path)
        self.changed.emit()
        self.current_changed.emit(self.current)

    def set_current(self, i: int) -> None:
        self.current = i
        self.current_changed.emit(i)

    def reorder(self, order: list[int]) -> None:
        """order[k] = old index of the item that is now at position k. Does not emit changed."""
        if sorted(order) != list(range(len(self.items))):
            return
        new_items = [self.items[i] for i in order]
        if new_items == self.items:
            return
        self._snapshot()
        self.items = new_items
        self.current = order.index(self.current) if self.current in order else -1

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
