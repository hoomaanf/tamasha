"""JSON settings with dotted-path access, defaults, change signal and debounced autosave."""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .. import APP_ID


def config_dir() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    d = base / APP_ID
    d.mkdir(parents=True, exist_ok=True)
    return d


DEFAULTS: dict = {
    "general": {"single_instance": True, "last_dir": ""},
    "ui": {"skin": "dark", "follow_system": True, "style": "auto", "system_icons": True,
           "show_remaining": False, "playlist_visible": False},
    "window": {"width": 1100, "height": 680, "maximized": False, "always_on_top": False},
    "playback": {
        "resume": True,
        "autoplay_next": True,
        "keep_awake": True,       # no screen blanking / idle suspend while playing
        "repeat": "off",          # off | all | one
        "shuffle": False,
        "seek_small": 5,
        "seek_medium": 30,
        "seek_large": 60,
        "speed_step": 0.1,
    },
    "video": {"hwdec": "auto-safe", "shaders": [], "visualizer": "bars"},
    "subtitles": {
        "font": "sans-serif",
        "font_size": 38.0,
        "bold": False,
        "italic": False,
        "color": "#FFFFFFFF",
        "outline_color": "#FF000000",
        "back_color": "#AF000000",
        "outline_size": 1.65,
        "shadow_offset": 0.0,
        "blur": 0.0,
        "border_style": "outline-and-shadow",
        "line_spacing": 0.0,
        "position": 100.0,
        "align_x": "center",
        "align_y": "bottom",
        "margin_x": 19,
        "margin_y": 34,
        "auto": "exact",
        "codepage": "auto",
        "ass_override": "scale",
    },
    "playlist": {
        "auto_duration": True,    # read lengths in the background (per item and the total)
        "autosave": True,         # remember the playlist between sessions
    },
    "audio": {"volume": 100, "volume_max": 200, "volume_step": 5, "mute": False,
              # graphic equalizer (see core/eq.py); "Custom" is not a preset name
              "eq": {"enabled": False, "preset": "Flat", "preamp": 0.0,
                     "bands": [0.0] * 10}},
    # seek bar extras (Stage A): hover thumbnails, chapter ticks, A-B region
    "seekbar": {
        "preview": True,
        "preview_width": 240,
        "preview_delay_ms": 120,
        "chapter_marks": True,
        "bookmark_marks": True,
        "ab_region": True,
    },
    # action_id -> "Ctrl+X"  or  ["Ctrl+X", "Y"]   (overrides the default shortcut)
    "hotkeys": {},
    # mouse gesture -> action_id
    "mouse": {
        "click": "playback.toggle_pause",
        "double_click": "view.fullscreen",
        "middle_click": "playback.toggle_pause",
        "wheel_up": "audio.volume_up",
        "wheel_down": "audio.volume_down",
    },
    # raw mpv options passed straight to libmpv, e.g. {"sub-codepage": "cp1256"}
    "mpv_options": {},
}


def _merge(base: dict, over: dict) -> dict:
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            _merge(base[k], v)
        else:
            base[k] = v
    return base


class Settings(QObject):
    changed = pyqtSignal(str)

    def __init__(self, path: Path | None = None):
        super().__init__()
        self.path = path or (config_dir() / "settings.json")
        self.data = copy.deepcopy(DEFAULTS)
        self._load()
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(600)
        self._timer.timeout.connect(self.save)

    def _load(self) -> None:
        try:
            _merge(self.data, json.loads(self.path.read_text("utf-8")))
        except FileNotFoundError:
            pass
        except Exception as e:  # corrupt file: keep a backup, start from defaults
            print(f"[settings] could not read {self.path}: {e}")
            try:
                self.path.rename(self.path.with_suffix(".json.bak"))
            except OSError:
                pass

    def get(self, key: str, default=None):
        cur = self.data
        for part in key.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def set(self, key: str, value) -> None:
        parts = key.split(".")
        cur = self.data
        for p in parts[:-1]:
            if not isinstance(cur.get(p), dict):
                cur[p] = {}
            cur = cur[p]
        if parts[-1] in cur and cur[parts[-1]] == value:
            return
        cur[parts[-1]] = value
        self.changed.emit(key)
        self._timer.start()

    def save(self) -> None:
        try:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), "utf-8")
            os.replace(tmp, self.path)
        except OSError as e:
            print(f"[settings] save failed: {e}")
