"""
Thin Qt wrapper around libmpv (python-mpv).

All mpv property observers run on mpv's own thread; we only emit Qt signals
from them, and Qt queues those onto the GUI thread. Nothing else in the app
should touch `self.mpv` directly: add a method here instead (the seek-bar
thumbnail grabber also lives here, because it owns a second mpv instance).
"""
from __future__ import annotations

import locale
import math
import sys
import threading
import time
import traceback
from collections import OrderedDict

import mpv
from PyQt6.QtCore import QObject, Qt, QThread, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QImage


def _ab_value(v) -> float:
    """mpv reports an unset ab-loop point as the string 'no' -> -1.0."""
    return float(v) if isinstance(v, (int, float)) else -1.0


class Player(QObject):
    position_changed = pyqtSignal(float)
    duration_changed = pyqtSignal(float)
    pause_changed = pyqtSignal(bool)
    volume_changed = pyqtSignal(float)
    mute_changed = pyqtSignal(bool)
    speed_changed = pyqtSignal(float)
    tracks_changed = pyqtSignal(list)
    chapters_changed = pyqtSignal(list)
    title_changed = pyqtSignal(str)
    file_loaded = pyqtSignal(str)
    ab_loop_changed = pyqtSignal(float, float)     # -1.0 = point unset
    eof_reached = pyqtSignal()
    stopped = pyqtSignal()
    error = pyqtSignal(str)

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        locale.setlocale(locale.LC_NUMERIC, "C")  # libmpv requires this, or it may crash
        self.settings = settings
        self.path: str | None = None
        self.position = 0.0
        self.duration = 0.0
        self.paused = True
        self.volume = float(settings.get("audio.volume", 100))
        self.speed = 1.0
        self.tracks: list[dict] = []
        self.chapters: list[dict] = []
        self._last_pos_emit = -1.0
        self._ab_a = -1.0
        self._ab_b = -1.0
        self._thumbnails: ThumbnailProvider | None = None

        opts = dict(
            vo="libmpv",              # render through our QOpenGLWidget (works on Wayland and X11)
            keep_open="yes",          # stay on the last frame; Session decides what comes next
            idle="yes",
            # python-mpv turns cover art off on every instance it creates; a player wants it:
            # an audio file with an embedded cover gets a picture instead of a black screen
            audio_display="embedded-first",
            osc="no",
            input_default_bindings="no",
            input_vo_keyboard="no",
            hwdec=settings.get("video.hwdec", "auto-safe"),
            volume=self.volume,
            volume_max=settings.get("audio.volume_max", 200),
            mute="yes" if settings.get("audio.mute") else "no",
            sub_auto="fuzzy",
            ytdl="yes",
            loglevel="warn",
            log_handler=self._log,
        )
        for k, v in (settings.get("mpv_options") or {}).items():
            opts[str(k).replace("-", "_")] = v

        self.mpv = mpv.MPV(**opts)
        self._observe()
        self.mpv.event_callback("file-loaded")(self._on_file_loaded)

    # ------------------------------------------------------------------
    # mpv-thread callbacks (only emit signals here)
    # ------------------------------------------------------------------
    def _log(self, level, prefix, text):
        if level in ("error", "fatal"):
            self.error.emit(f"{prefix}: {text.strip()}")

    def _observe(self):
        o = self.mpv.observe_property
        o("time-pos", self._on_time)
        o("duration", self._on_duration)
        o("pause", self._on_pause)
        o("volume", self._on_volume)
        o("mute", self._on_mute)
        o("speed", self._on_speed)
        o("track-list", self._on_tracks)
        o("chapter-list", self._on_chapters)
        o("media-title", self._on_title)
        o("eof-reached", self._on_eof)
        o("ab-loop-a", self._on_ab_loop)
        o("ab-loop-b", self._on_ab_loop)

    def _on_time(self, _n, v):
        if v is None:
            return
        v = float(v)
        self.position = v
        if abs(v - self._last_pos_emit) >= 0.1:
            self._last_pos_emit = v
            self.position_changed.emit(v)

    def _on_duration(self, _n, v):
        self.duration = float(v or 0.0)
        self.duration_changed.emit(self.duration)

    def _on_pause(self, _n, v):
        self.paused = bool(v)
        self.pause_changed.emit(self.paused)

    def _on_volume(self, _n, v):
        if v is not None:
            self.volume = float(v)
            self.volume_changed.emit(self.volume)

    def _on_mute(self, _n, v):
        self.mute_changed.emit(bool(v))

    def _on_speed(self, _n, v):
        if v is not None:
            self.speed = float(v)
            self.speed_changed.emit(self.speed)

    def _on_tracks(self, _n, v):
        self.tracks = list(v or [])
        self.tracks_changed.emit(self.tracks)

    def _on_chapters(self, _n, v):
        self.chapters = list(v or [])
        self.chapters_changed.emit(self.chapters)

    def _on_title(self, _n, v):
        self.title_changed.emit(v or "")

    def _on_ab_loop(self, name, v):
        if str(name).endswith("b"):
            self._ab_b = _ab_value(v)
        else:
            self._ab_a = _ab_value(v)
        self.ab_loop_changed.emit(self._ab_a, self._ab_b)

    def _on_eof(self, _n, v):
        if v:
            self.eof_reached.emit()

    def _on_file_loaded(self, _event):
        self.file_loaded.emit(self.path or "")

    # ------------------------------------------------------------------
    # generic access
    # ------------------------------------------------------------------
    def get(self, name: str, default=None):
        try:
            v = self.mpv[name]
            return default if v is None else v
        except Exception:
            return default

    def set(self, name: str, value) -> None:
        try:
            self.mpv[name] = value
        except Exception as e:
            print(f"[player] set {name}={value!r} failed: {e}", file=sys.stderr)

    def add(self, name: str, amount) -> None:
        self.command("add", name, amount)

    def command(self, *args) -> None:
        try:
            self.mpv.command(*args)
        except Exception as e:
            print(f"[player] command {args} failed: {e}", file=sys.stderr)

    def osd(self, text: str, ms: int = 1200) -> None:
        self.command("show-text", text, ms)

    def osd_progress(self) -> None:
        self.command("show-progress")

    def has_video(self) -> bool:
        """True when the current file has a real video track (cover art does not count)."""
        return any(t.get("type") == "video" and not t.get("image") for t in self.tracks)

    def has_cover(self) -> bool:
        """True when the file carries embedded cover art (mpv shows it as the picture)."""
        return any(t.get("type") == "video" and t.get("image") for t in self.tracks)

    # ------------------------------------------------------------------
    # playback
    # ------------------------------------------------------------------
    def open(self, path: str, start: float = 0.0) -> None:
        self.path = str(path)
        self.position = start
        self.duration = 0.0
        self._last_pos_emit = -1.0
        opt = f"start={start:.3f}" if start and start > 0 else None
        try:
            if opt:
                self.mpv.command("loadfile", self.path, "replace", -1, opt)  # mpv >= 0.38
            else:
                self.mpv.command("loadfile", self.path, "replace")
        except Exception:
            if not opt:
                raise
            self.mpv.command("loadfile", self.path, "replace", opt)       # older mpv
        self.set("pause", False)
        # mpv starts unpaused and does not notify us when a property already holds the value
        # we set, so keep the cached flag honest: playback has begun.
        self.paused = False

    def stop(self) -> None:
        self.command("stop")
        self.path = None
        self.position = 0.0
        self.duration = 0.0
        self.paused = True
        self.stopped.emit()

    def is_paused(self) -> bool:
        """Live 'pause' state read from mpv; our cached flag can lag behind."""
        try:
            return bool(self.mpv.pause)
        except Exception:
            return self.paused

    def toggle_pause(self) -> None:
        self.set("pause", not self.is_paused())

    def seek(self, amount: float, mode: str = "relative", precision: str = "exact") -> None:
        """mode: relative | absolute | absolute-percent ; precision: exact | keyframes"""
        self.command("seek", amount, f"{mode}+{precision}")

    def frame_step(self) -> None:
        self.command("frame-step")

    def frame_back_step(self) -> None:
        self.command("frame-back-step")

    def set_volume(self, v: float) -> None:
        vmax = float(self.settings.get("audio.volume_max", 200))
        self.set("volume", max(0.0, min(vmax, float(v))))

    def add_volume(self, delta: float) -> None:
        self.set_volume(self.volume + delta)

    def set_speed(self, s: float) -> None:
        self.set("speed", round(max(0.1, min(8.0, s)), 2))

    def add_subtitle(self, path: str) -> None:
        self.command("sub-add", path, "select")

    # ------------------------------------------------------------------
    # seek-bar thumbnails (second, hidden mpv instance)
    # ------------------------------------------------------------------
    @property
    def thumbnails(self) -> "ThumbnailProvider":
        """Created on first use: starting a second mpv instance is not free."""
        if self._thumbnails is None:
            self._thumbnails = ThumbnailProvider(self)
        return self._thumbnails

    def shutdown(self) -> None:
        if self._thumbnails is not None:
            self._thumbnails.shutdown()
            self._thumbnails = None
        try:
            self.mpv.terminate()
        except Exception:
            pass


class ThumbnailProvider(QObject):
    """
    Renders seek-bar thumbnails with a second, hidden mpv instance (vo=null) that
    lives in its own thread. Results are cached in fixed time buckets; only the
    newest request is answered, stale ones are dropped inside the worker.

    ready(path, bucket_seconds, QImage)
    """

    BUCKET = 5.0                 # seconds per cached step
    CACHE_MAX = 240              # ~20 min of video at 5 s steps

    ready = pyqtSignal(str, float, object)
    _job = pyqtSignal(str, float, int, int)     # path, seconds, generation, width

    def __init__(self, parent=None):
        super().__init__(parent)
        self._generation = 0
        self._cache: OrderedDict[tuple[str, int], QImage] = OrderedDict()
        self._thread = QThread(self)
        self._thread.setObjectName("tamasha-thumbnails")
        self._worker = _ThumbWorker()
        self._worker.moveToThread(self._thread)
        self._job.connect(self._worker.grab)
        self._worker.done.connect(self._on_done)
        self._thread.start()

    @staticmethod
    def bucket_of(seconds: float) -> float:
        return math.floor(max(0.0, float(seconds)) / ThumbnailProvider.BUCKET) * ThumbnailProvider.BUCKET

    def lookup(self, path: str, seconds: float) -> QImage | None:
        """Cached frame for the bucket that contains `seconds`, or None."""
        return self._cache.get((path, int(self.bucket_of(seconds))))

    def request(self, path: str, seconds: float, width: int) -> None:
        """Ask for the frame of the bucket containing `seconds` (cached ones come back immediately)."""
        self._generation += 1
        bucket = int(self.bucket_of(seconds))
        hit = self._cache.get((str(path), bucket))
        if hit is not None:
            self._cache.move_to_end((str(path), bucket))
            self.ready.emit(str(path), float(bucket), hit)
            return
        self._worker.latest = self._generation      # lets the worker drop superseded jobs
        self._job.emit(str(path), float(bucket), self._generation, int(width))

    def _on_done(self, path: str, seconds: float, image, generation: int) -> None:
        if generation != self._generation:
            return                                  # a newer hover already won
        if image is not None and not image.isNull():
            key = (path, int(seconds))
            self._cache[key] = image
            self._cache.move_to_end(key)
            while len(self._cache) > self.CACHE_MAX:
                self._cache.popitem(last=False)
        self.ready.emit(path, seconds, image)

    def shutdown(self) -> None:
        self._worker.abort = True
        self._thread.quit()
        if self._thread.wait(4000):                 # the worker bails out of its waits on abort
            self._worker.close()                    # thread is gone: safe to free mpv here
        # if it did not stop (hung media), leave the instance to the process exit instead of
        # terminating mpv underneath a running call


class _ThumbWorker(QObject):
    """Owns the hidden mpv instance. Lives in the provider's thread and never touches widgets."""

    done = pyqtSignal(str, float, object, int)      # path, seconds, QImage|None, generation

    OPTS = dict(
        vo="null",                 # no window, no GPU: a software frame grab is enough
        ao="null", audio="no", sid="no",
        pause="yes", idle="yes", keep_open="yes",
        hr_seek="yes",             # exact seeks, that is the whole point here
        osc="no", hwdec="no",      # keep the second instance as light as possible
        input_default_bindings="no", input_vo_keyboard="no",
        load_scripts="no", ytdl="no", loglevel="error",
    )

    def __init__(self):
        super().__init__()
        self.abort = False
        self.latest = 0
        self._mpv = None
        self._path: str | None = None
        self._restarted = threading.Event()

    # ---- mpv plumbing --------------------------------------------------
    def _ensure(self):
        if self._mpv is None:
            m = mpv.MPV(**self.OPTS)
            # "playback-restart" is the signal that the requested seek has really been
            # decoded and handed to the video output; without it we would screenshot
            # the previous frame.
            m.event_callback("playback-restart")(lambda _e: self._restarted.set())
            m.event_callback("file-loaded")(lambda _e: self._restarted.set())
            self._mpv = m
        return self._mpv

    def close(self) -> None:
        if self._mpv is not None:
            try:
                self._mpv.terminate()
            except Exception:
                pass
            self._mpv = None

    def _idle_at(self, seconds: float) -> bool:
        m = self._mpv
        try:
            pos = m.time_pos
            return bool(m.core_idle) and pos is not None and abs(float(pos) - seconds) <= 0.3
        except Exception:
            return False

    def _wait_for(self, cond, timeout: float) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.abort:
                return False
            if cond():
                return True
            time.sleep(0.01)
        return False

    # ---- the actual work ----------------------------------------------
    @pyqtSlot(str, float, int, int)
    def grab(self, path: str, seconds: float, generation: int, width: int) -> None:
        image = None
        try:
            image = self._grab(path, seconds, width, generation)
        except Exception:
            traceback.print_exc()
        if not self.abort and generation == self.latest:
            self.done.emit(path, seconds, image, generation)

    def _grab(self, path: str, seconds: float, width: int, generation: int):
        m = self._ensure()
        if self.abort or generation != self.latest:
            return None
        if self._path != path:
            self._path = path
            self._restarted.clear()
            m.command("loadfile", path, "replace", -1, f"start={seconds:.3f}")
            ready = self._wait_for(self._restarted.is_set, 2.5)
        elif not self._idle_at(seconds):
            self._restarted.clear()
            m.command("seek", seconds, "absolute+exact")
            ready = self._wait_for(self._restarted.is_set, 2.5)
        else:
            ready = True           # already parked on the right frame, nothing to wait for
        if not ready and not self._idle_at(seconds):
            return None
        if not self._wait_for(lambda: self._idle_at(seconds), 1.5):
            return None
        for _ in range(15):
            if self.abort or generation != self.latest:
                return None
            try:
                raw = m.command("screenshot-raw", "video")
                return self._to_image(raw, width)
            except Exception:
                time.sleep(0.02)   # the video output may not have a frame yet
        return None

    @staticmethod
    def _to_image(raw, width: int):
        img = QImage(bytes(raw["data"]), int(raw["w"]), int(raw["h"]), int(raw["stride"]),
                     QImage.Format.Format_RGB32)     # mpv hands out bgr0 (= RGB32 on little-endian)
        if sys.byteorder != "little":
            img = img.rgbSwapped()
        img = img.copy()                             # detach from the command's buffer
        if width > 0 and img.width() > width:
            img = img.scaled(width, max(1, round(img.height() * width / img.width())),
                             Qt.AspectRatioMode.KeepAspectRatio,
                             Qt.TransformationMode.SmoothTransformation)
        return img
