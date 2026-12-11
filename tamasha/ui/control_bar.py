from __future__ import annotations

from PyQt6.QtCore import QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSlider, QToolButton, QVBoxLayout, QWidget

from ..core.utils import fmt_time
from . import icons
from .seekbar import SeekBar
from .theme import signals as theme_signals


class ClickLabel(QLabel):
    clicked = pyqtSignal()

    def mouseReleaseEvent(self, e):
        self.clicked.emit()


class IconButton(QToolButton):
    """Button whose icon comes from our built-in set (tinted per scheme)."""

    def __init__(self, icon_name: str, fallback: str):
        super().__init__()
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)   # Space/Enter must stay with the window shortcuts
        self.setIconSize(QSize(20, 20))
        self.setAutoRaise(True)
        self._name, self._fallback = icon_name, fallback
        self.refresh_icon()

    def set_icon(self, icon_name: str, fallback: str) -> None:
        self._name, self._fallback = icon_name, fallback
        self.refresh_icon()

    def refresh_icon(self) -> None:
        icon = icons.icon(self._name)
        if icon.isNull():                              # not in our set: fall back to text
            self.setIcon(QIcon())
            self.setText(self._fallback)
        else:
            self.setText("")
            self.setIcon(icon)


class ControlBar(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.setObjectName("ControlBar")
        self.ctx = ctx
        p = ctx.player
        self._pos = 0.0
        self._dur = 0.0

        self.seek = SeekBar()
        self.time_label = ClickLabel("00:00 / 00:00")
        self.time_label.setMinimumWidth(110)
        self.time_label.setCursor(Qt.CursorShape.PointingHandCursor)

        self.btn_play = self._button("playback.toggle_pause", "play", "▶")
        self.btn_stop = self._button("playback.stop", "stop", "■")
        self.btn_prev = self._button("playback.prev", "prev", "⏮")
        self.btn_next = self._button("playback.next", "next", "⏭")
        self.btn_mute = self._button("audio.toggle_mute", "volume_high", "🔊")
        self.btn_list = self._button("playlist.toggle", "playlist", "☰")
        self.btn_full = self._button("view.fullscreen", "fullscreen", "⛶")

        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.volume.setRange(0, int(ctx.settings.get("audio.volume_max", 200)))
        self.volume.setFixedWidth(110)
        self.volume.setValue(int(p.volume))
        self.volume.valueChanged.connect(p.set_volume)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(8, 4, 8, 6)
        outer.setSpacing(2)
        outer.addWidget(self.seek)
        row = QHBoxLayout()
        row.setSpacing(2)
        for w in (self.btn_play, self.btn_stop, self.btn_prev, self.btn_next):
            row.addWidget(w)
        row.addSpacing(10)
        row.addWidget(self.time_label)
        row.addStretch(1)
        row.addWidget(self.btn_mute)
        row.addWidget(self.volume)
        row.addSpacing(8)
        row.addWidget(self.btn_list)
        row.addWidget(self.btn_full)
        outer.addLayout(row)

        # seeking: live (keyframe) preview while dragging, exact on release
        self._pending: float | None = None
        self._seek_timer = QTimer(self)
        self._seek_timer.setSingleShot(True)
        self._seek_timer.setInterval(40)
        self._seek_timer.timeout.connect(self._flush_seek)
        self.seek.preview.connect(self._queue_seek)
        self.seek.committed.connect(self._commit_seek)
        self.time_label.clicked.connect(self._toggle_remaining)

        p.position_changed.connect(self._on_pos)
        p.duration_changed.connect(self._on_dur)
        p.pause_changed.connect(self._on_pause)
        p.volume_changed.connect(self._on_volume)
        p.mute_changed.connect(self._on_mute)
        p.stopped.connect(self._on_stopped)
        p.file_loaded.connect(self._on_file_loaded)
        theme_signals.changed.connect(self._on_theme_changed)
        self._have_file = False              # set by file_loaded / stopped
        self._refresh_play_icon()
        self._on_mute(bool(ctx.settings.get("audio.mute")))

    def _on_theme_changed(self, _skin: str) -> None:
        """Dark <-> light: our icons are tinted per scheme, so re-render them."""
        for button in self.findChildren(IconButton):
            button.refresh_icon()

    def _button(self, action_id: str, icon_name: str, fallback: str) -> IconButton:
        b = IconButton(icon_name, fallback)
        b.setToolTip(self.ctx.actions.tooltip(action_id))
        b.clicked.connect(lambda _=False, a=action_id: self.ctx.actions.trigger(a))
        return b

    # ---- seeking -------------------------------------------------------
    def _queue_seek(self, sec: float):
        self._pending = sec
        if not self._seek_timer.isActive():
            self._seek_timer.start()

    def _flush_seek(self):
        if self._pending is not None:
            self.ctx.player.seek(self._pending, "absolute", "keyframes")
            self._pending = None

    def _commit_seek(self, sec: float):
        self._seek_timer.stop()
        self._pending = None
        self.ctx.player.seek(sec, "absolute", "exact")

    # ---- player -> UI --------------------------------------------------
    def _on_pos(self, sec: float):
        self._pos = sec
        self.seek.set_position(sec)
        self._update_time()

    def _on_dur(self, sec: float):
        self._dur = sec
        self.seek.set_duration(sec)
        self._update_time()

    def _on_pause(self, _paused: bool):
        self._refresh_play_icon()

    def _on_file_loaded(self, _path: str):
        self._have_file = True
        self._refresh_play_icon()

    def _refresh_play_icon(self) -> None:
        """Show the action: "pause" while a file is playing, "play" otherwise.

        The state comes from the player, never from a cached flag here: mpv starts
        unpaused and sends no "pause changed" event for it, so a local copy would go stale.
        """
        if self._have_file and not self.ctx.player.is_paused():
            self.btn_play.set_icon("pause", "⏸")
        else:
            self.btn_play.set_icon("play", "▶")

    def _on_volume(self, v: float):
        self.volume.blockSignals(True)
        self.volume.setValue(int(v))
        self.volume.blockSignals(False)

    def _on_mute(self, muted: bool):
        if muted:
            self.btn_mute.set_icon("volume_muted", "🔇")
        else:
            self.btn_mute.set_icon("volume_high", "🔊")

    def _on_stopped(self):
        self._pos = self._dur = 0.0
        self.seek.set_duration(0)
        self.seek.setValue(0)
        self._update_time()
        self._have_file = False
        self._refresh_play_icon()

    def _toggle_remaining(self):
        s = self.ctx.settings
        s.set("ui.show_remaining", not s.get("ui.show_remaining"))
        self._update_time()

    def _update_time(self):
        if self.ctx.settings.get("ui.show_remaining") and self._dur > 0:
            cur = "-" + fmt_time(max(0.0, self._dur - self._pos))
        else:
            cur = fmt_time(self._pos)
        self.time_label.setText(f"{cur} / {fmt_time(self._dur)}")
