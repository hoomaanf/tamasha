"""
Named positions per file, like PotPlayer's bookmarks.

Keyed by the same media string History uses (the path mpv was given), so a file
keeps its bookmarks wherever it is opened from. Writes are debounced: a bookmark
is not worth losing to a crash, but also not worth a disk write per click.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .settings import config_dir


class Bookmarks(QObject):
    changed = pyqtSignal(str)            # the media string whose bookmarks changed

    MAX_PER_FILE = 100
    MAX_FILES = 500

    def __init__(self, path: Path | None = None, parent=None):
        super().__init__(parent)
        self.path = path or (config_dir() / "bookmarks.json")
        self.data: dict[str, list[dict]] = {}
        self._stamp: dict[str, float] = {}
        self._load()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(600)
        self._timer.timeout.connect(self.save)

    # ---- disk ----------------------------------------------------------
    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text("utf-8"))
        except FileNotFoundError:
            return
        except Exception as e:                    # corrupt file: start empty, keep nothing broken
            print(f"[bookmarks] ignoring unreadable bookmarks: {e}")
            return
        if not isinstance(raw, dict):
            return
        now = time.time()
        for media, items in raw.items():
            clean = []
            for it in items if isinstance(items, list) else []:
                if not isinstance(it, dict):
                    continue
                try:
                    t = float(it.get("t"))
                except (TypeError, ValueError):
                    continue
                clean.append({"id": int(it.get("id") or len(clean) + 1),
                              "t": round(max(0.0, t), 2),
                              "n": str(it.get("n") or "")[:120]})
            clean.sort(key=lambda b: b["t"])
            if clean:
                self.data[str(media)] = clean
                self._stamp[str(media)] = now

    def save(self) -> None:
        self._timer.stop()
        if len(self.data) > self.MAX_FILES:
            keep = sorted(self.data, key=lambda m: self._stamp.get(m, 0.0), reverse=True)
            self.data = {m: self.data[m] for m in keep[: self.MAX_FILES]}
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False), "utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            print(f"[bookmarks] save failed: {e}")

    # ---- reading -------------------------------------------------------
    def list(self, media: str | None) -> list[dict]:
        if not media:
            return []
        return [dict(b) for b in self.data.get(media, [])]

    def has(self, media: str | None) -> bool:
        return bool(media and self.data.get(media))

    def times(self, media: str | None) -> list[float]:
        if not media:
            return []
        return [float(b["t"]) for b in self.data.get(media, [])]

    def get(self, media: str, id: int) -> dict | None:
        for b in self.data.get(media, []):
            if b["id"] == id:
                return dict(b)
        return None

    # ---- writing -------------------------------------------------------
    def add(self, media: str, t: float, name: str = "") -> dict:
        items = self.data.setdefault(media, [])
        t = round(max(0.0, float(t)), 2)
        items[:] = [b for b in items if abs(b["t"] - t) > 0.5]   # same moment: one bookmark
        entry = {"id": max([b["id"] for b in items] + [0]) + 1,
                 "t": t, "n": str(name or "").strip()[:120]}
        items.append(entry)
        items.sort(key=lambda b: b["t"])
        del items[: -self.MAX_PER_FILE]
        self._touch(media)
        return dict(entry)

    def rename(self, media: str, id: int, name: str) -> bool:
        for b in self.data.get(media, []):
            if b["id"] == id:
                b["n"] = str(name or "").strip()[:120]
                self._touch(media)
                return True
        return False

    def remove(self, media: str, id: int) -> bool:
        items = self.data.get(media, [])
        kept = [b for b in items if b["id"] != id]
        if len(kept) == len(items):
            return False
        if kept:
            self.data[media] = kept
        else:
            self.data.pop(media, None)
        self._touch(media)
        return True

    def clear(self, media: str) -> bool:
        if not self.data.pop(media, None):
            return False
        self._touch(media)
        return True

    # ---- plumbing ------------------------------------------------------
    def _touch(self, media: str) -> None:
        self._stamp[media] = time.time()
        self._timer.start()
        self.changed.emit(media)