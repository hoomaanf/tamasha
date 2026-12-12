"""
Media durations for the playlist: read in the background, remembered on disk.

Reading a duration means asking mpv to open the file, so it happens on a worker
thread with a hidden mpv instance, one file at a time. The playlist never waits
for it, and the answers survive a restart (`~/.config/tamasha/durations.json`),
keyed by path and validated against size + mtime so a replaced file is read again.
"""
from __future__ import annotations

import json
import locale
import os
import threading
import time
from pathlib import Path

import mpv
from PyQt6.QtCore import QObject, QThread, pyqtSignal, pyqtSlot

from .settings import config_dir

BATCH = 16
MAX_ENTRIES = 5000
CACHE_VERSION = 2      # bumped when the meaning of an entry changes (v1: audio files cached as 0)


class DurationCache(QObject):
    """ready(path, seconds); 0.0 = "mpv could not tell" (still cached, never re-read)."""

    ready = pyqtSignal(str, float)
    _job = pyqtSignal(object)                     # list[str] to look at

    def __init__(self, parent=None):
        super().__init__(parent)
        self.path = config_dir() / "durations.json"
        self.data: dict[str, dict] = {}
        self._load()
        self._pending: list[str] = []
        self._queued: set[str] = set()
        self._busy = False
        self._thread: QThread | None = None
        self._worker: _ProbeWorker | None = None

    # ---- cache ---------------------------------------------------------
    def get(self, path: str) -> float | None:
        """Seconds, 0.0 when mpv could not read it, None when it is not known (yet)."""
        entry = self.data.get(str(path))
        if entry is None:
            return None
        if not _is_url(str(path)):
            try:
                st = os.stat(path)
            except OSError:
                return None
            if entry.get("s") != st.st_size or abs(float(entry.get("m", 0.0)) - st.st_mtime) > 1.0:
                return None                        # the file changed: read it again
        return float(entry.get("d") or 0.0)

    def forget(self, paths) -> None:
        """Drop what we know about these paths, so the next request() reads them again."""
        changed = False
        for p in paths:
            if self.data.pop(str(p), None) is not None:
                changed = True
            self._queued.discard(str(p))
        if changed:
            self._save()

    # ---- probing -------------------------------------------------------
    def request(self, paths) -> None:
        """Ask for the durations mpv has not told us yet (URLs are skipped: no size, no end)."""
        for p in paths:
            p = str(p)
            if _is_url(p) or p in self._queued or self.get(p) is not None:
                continue
            self._queued.add(p)
            self._pending.append(p)
        self._pump()

    def _pump(self) -> None:
        if self._busy or not self._pending:
            return
        self._start_worker()
        batch, self._pending = self._pending[:BATCH], self._pending[BATCH:]
        self._busy = True
        self._job.emit(batch)

    def _start_worker(self) -> None:
        if self._thread is not None:
            return
        self._thread = QThread(self)
        self._thread.setObjectName("tamasha-durations")
        self._worker = _ProbeWorker()
        self._worker.moveToThread(self._thread)
        self._job.connect(self._worker.probe)
        self._worker.done.connect(self._on_done)
        self._worker.idle.connect(self._on_idle)
        self._thread.start()

    def _on_done(self, path: str, seconds: float) -> None:
        entry = {"d": round(float(seconds), 2), "ts": time.time()}
        try:
            st = os.stat(path)
            entry["s"], entry["m"] = st.st_size, st.st_mtime
        except OSError:
            entry["s"], entry["m"] = 0, 0.0
        self.data[str(path)] = entry
        self._queued.discard(path)
        self.ready.emit(str(path), float(seconds))

    def _on_idle(self) -> None:
        self._busy = False
        self._save()                 # a batch is done: keep the work even if we are killed next
        self._pump()

    # ---- disk ----------------------------------------------------------
    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text("utf-8"))
        except FileNotFoundError:
            return
        except Exception as e:
            print(f"[durations] ignoring unreadable durations: {e}")
            return
        if not isinstance(raw, dict):
            return
        if raw.get("version") != CACHE_VERSION:
            return                      # older/unknown format: read everything again once
        entries = raw.get("data")
        if not isinstance(entries, dict):
            return
        for path, entry in entries.items():
            if isinstance(entry, dict):
                try:
                    float(entry.get("d") or 0.0)
                except (TypeError, ValueError):
                    continue
                self.data[str(path)] = entry

    def _save(self) -> None:
        if len(self.data) > MAX_ENTRIES:
            keep = sorted(self.data.items(), key=lambda kv: kv[1].get("ts", 0.0), reverse=True)
            self.data = dict(keep[:MAX_ENTRIES])
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"version": CACHE_VERSION, "data": self.data},
                                      ensure_ascii=False), "utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            print(f"[durations] save failed: {e}")

    # ---- lifetime ------------------------------------------------------
    def shutdown(self) -> None:
        self._pending.clear()
        self._save()
        if self._thread is None:
            return
        self._worker.abort = True
        self._thread.quit()
        if self._thread.wait(4000):               # the worker bails out of its waits on abort
            self._worker.close()
        self._thread = None
        self._worker = None


class _ProbeWorker(QObject):
    """Owns the hidden mpv that reads durations. Lives in the cache's thread."""

    done = pyqtSignal(str, float)
    idle = pyqtSignal()

    OPTS = dict(
        # vo/ao null: nothing is rendered or heard. Neither stream type may be disabled:
        # with no selectable streams at all (an mp3 with audio=no, say) mpv does not even
        # load the file, and then there is no duration to report.
        vo="null", ao="null",
        pause="yes", idle="yes", keep_open="yes",
        osc="no", hwdec="no", ytdl="no", load_scripts="no",
        input_default_bindings="no", input_vo_keyboard="no", loglevel="error",
    )

    def __init__(self):
        super().__init__()
        self.abort = False
        self._mpv = None
        self._loaded = threading.Event()

    def _ensure(self):
        if self._mpv is None:
            locale.setlocale(locale.LC_NUMERIC, "C")   # libmpv crashes with anything else
            m = mpv.MPV(**self.OPTS)
            m.event_callback("file-loaded")(lambda _event: self._loaded.set())
            self._mpv = m
        return self._mpv

    def close(self) -> None:
        if self._mpv is not None:
            try:
                self._mpv.terminate()
            except Exception:
                pass
            self._mpv = None

    @pyqtSlot(object)
    def probe(self, paths) -> None:
        try:
            for path in paths:
                if self.abort:
                    return
                self.done.emit(path, self._duration(path))
        finally:
            self.idle.emit()

    def _duration(self, path: str) -> float:
        m = self._ensure()
        self._loaded.clear()
        try:
            m.command("loadfile", path, "replace")
        except Exception:
            return 0.0
        if not self._wait(self._loaded.is_set, 8.0):
            return 0.0
        for _ in range(100):                  # usually available right away, not always
            duration = m.duration
            if duration:
                return float(duration)
            if self.abort:
                return 0.0
            time.sleep(0.02)
        return float(m.duration or 0.0)

    def _wait(self, cond, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.abort:
                return False
            if cond():
                return True
            time.sleep(0.01)
        return False


def _is_url(path: str) -> bool:
    return "://" in path