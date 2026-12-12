"""
Audio files get a picture instead of a black rectangle: Bars / Waves / Scope
(core/visualizer.py builds the graphs), or the cover art mpv already shows.

Real video files are left alone, and so are files with embedded cover art - mpv
displays that by itself. The window is chosen in Video -> Visualization and stored
in `"video": {"visualizer": "bars"}`.
"""
from __future__ import annotations

from PyQt6.QtCore import QObject
from PyQt6.QtWidgets import QMenu

from ..core import visualizer
from ..ui.menus import add_radio_items


class VisualizerFeature(QObject):
    def __init__(self, ctx):
        super().__init__(ctx.app)
        self.ctx = ctx
        self._applied = ""              # the graph mpv holds right now
        ctx.player.tracks_changed.connect(lambda _tracks: self.apply())
        ctx.player.file_loaded.connect(lambda _path: self.apply())
        ctx.player.stopped.connect(self.apply)
        ctx.settings.changed.connect(self._on_setting)

    # ---- state ---------------------------------------------------------
    def mode(self) -> str:
        mode = str(self.ctx.settings.get("video.visualizer", "bars") or "bars")
        return mode if mode in visualizer.MODES or mode == "off" else "bars"

    def _wanted(self) -> bool:
        player = self.ctx.player
        if not player.path or self.mode() == "off":
            return False
        if player.has_video():                    # a real picture of its own
            return False
        if player.has_cover() and self._covers_shown():
            return False                          # mpv draws the cover art for us
        return any(t.get("type") == "audio" for t in player.tracks)

    def _covers_shown(self) -> bool:
        """Cover art only appears when mpv's audio-display is on (python-mpv starts it off)."""
        value = self.ctx.player.get("audio-display", "embedded-first")
        if isinstance(value, bool):        # mpv reports "no" as False, the choices as strings
            return value
        return str(value or "").lower() != "no"

    def apply(self) -> None:
        chain = visualizer.chain(self.mode()) if self._wanted() else ""
        if chain == self._applied:
            return
        self._applied = chain
        self.ctx.player.set("lavfi-complex", chain)

    def set_mode(self, mode: str) -> None:
        self.ctx.settings.set("video.visualizer", mode)
        self.apply()
        self.ctx.player.osd("Visualization: " + visualizer.LABELS.get(mode, "Off"))

    def _on_setting(self, key: str) -> None:
        if key == "video.visualizer":
            self.apply()

    # ---- menu ----------------------------------------------------------
    def menu(self, menu: QMenu) -> None:
        current = self.mode()
        items = [("Off", "off")] + [(visualizer.LABELS[m], m) for m in visualizer.MODES]
        add_radio_items(menu, items, lambda value: value == current, self.set_mode)


def register(ctx):
    ctx.dynamic_menus["visualizer"] = VisualizerFeature(ctx).menu