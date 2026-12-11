"""Remembers resume positions per file."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

from .settings import config_dir


class History:
    MAX = 500

    def __init__(self, path: Path | None = None):
        self.path = path or (config_dir() / "history.json")
        self.data: dict[str, dict] = {}
        try:
            self.data = json.loads(self.path.read_text("utf-8"))
        except FileNotFoundError:
            pass
        except Exception as e:
            print(f"[history] ignoring unreadable history: {e}")

    def get(self, media: str) -> float:
        e = self.data.get(media)
        return float(e["pos"]) if e else 0.0

    def update(self, media: str, pos: float, dur: float) -> None:
        if dur <= 0:
            return
        if pos < 5 or dur - pos < 10:  # barely started, or basically finished
            self.data.pop(media, None)
            return
        self.data[media] = {"pos": round(pos, 1), "dur": round(dur, 1), "ts": time.time()}

    def forget(self, media: str) -> None:
        self.data.pop(media, None)

    def recent(self, n: int = 10) -> list[str]:
        items = sorted(self.data.items(), key=lambda kv: kv[1].get("ts", 0), reverse=True)
        return [k for k, _ in items[:n] if os.path.exists(k) or "://" in k]

    def save(self) -> None:
        if len(self.data) > self.MAX:
            keep = sorted(self.data.items(), key=lambda kv: kv[1].get("ts", 0), reverse=True)[: self.MAX]
            self.data = dict(keep)
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False), "utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            print(f"[history] save failed: {e}")
