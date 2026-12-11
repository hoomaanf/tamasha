"""Glue between player, playlist and history: what to play, what comes next, where to resume."""
from __future__ import annotations

from PyQt6.QtCore import QObject, QTimer

from .utils import expand_paths, is_url


class Session(QObject):
    def __init__(self, settings, player, playlist, history):
        super().__init__()
        self.settings = settings
        self.player = player
        self.playlist = playlist
        self.history = history
        player.eof_reached.connect(self._on_eof)
        self._timer = QTimer(self)
        self._timer.setInterval(10_000)
        self._timer.timeout.connect(self.save_progress)
        self._timer.start()

    def open_paths(self, paths, append: bool = False, play: bool = True) -> None:
        files = expand_paths(paths)
        if not files:
            return
        if not append:
            self.playlist.clear()
        first = self.playlist.add(files)
        if play and first >= 0:
            self.play_index(first)

    def play_index(self, i: int) -> None:
        path = self.playlist.path_at(i)
        if path is None:
            return
        self.save_progress()
        self.playlist.set_current(i)
        start = 0.0
        if self.settings.get("playback.resume") and not is_url(path):
            start = self.history.get(path)
        self.player.open(path, start)

    def next(self, auto: bool = False) -> None:
        i = self.playlist.next_index(auto)
        if i is not None:
            self.play_index(i)

    def prev(self) -> None:
        if self.player.position > 3:       # like most players: first restart the current file
            self.player.seek(0, "absolute")
            return
        i = self.playlist.prev_index()
        if i is not None:
            self.play_index(i)

    def stop(self) -> None:
        self.save_progress()
        self.player.stop()

    def _on_eof(self) -> None:
        if self.player.path:
            self.history.forget(self.player.path)
        if self.settings.get("playback.autoplay_next"):
            self.next(auto=True)

    def save_progress(self) -> None:
        p = self.player
        if p.path and not is_url(p.path) and p.duration > 0:
            self.history.update(p.path, p.position, p.duration)

    def shutdown(self) -> None:
        self.save_progress()
        self.history.save()
