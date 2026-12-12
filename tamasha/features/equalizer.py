"""
Audio equalizer: ten bands, presets and a preamp (core/eq.py builds the chain).

The equalizer owns mpv's `af`. A base chain coming from the raw-mpv-options box
(Preferences -> Advanced) is kept, and the equalizer is appended to it, so turning
the equalizer off restores exactly the user's own filters.
"""
from __future__ import annotations

from PyQt6.QtCore import QObject, QTimer
from PyQt6.QtWidgets import QApplication

from ..core import eq


class EqualizerFeature(QObject):
    def __init__(self, ctx):
        super().__init__(ctx.app)
        self.ctx = ctx
        self._dialog = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(120)     # a drag emits on every pixel: rebuild `af` once
        self._timer.timeout.connect(self._apply)

        ctx.settings.changed.connect(self._on_setting)
        ctx.player.file_loaded.connect(lambda _path: self._apply())
        self._apply()

    # ---- public --------------------------------------------------------
    def state(self) -> dict:
        return eq.normalize(self.ctx.settings.get("audio.eq"))

    def toggle(self, on: bool) -> None:
        self.save({**self.state(), "enabled": bool(on)})
        self.ctx.player.osd("Equalizer: " + ("on" if on else "off"))

    def save(self, state: dict) -> None:
        self.ctx.settings.set("audio.eq", eq.normalize(state))
        self._timer.start()

    def open_dialog(self) -> None:
        if self._dialog is None:
            from ..ui.equalizer import EqDialog       # imported lazily: keeps startup fast
            # opened from the (modal) Preferences dialog? then be a child of it, or the
            # modeless equalizer would be visible but unable to take input
            parent = QApplication.activeModalWidget() or self.ctx.window
            self._dialog = EqDialog(self.state(), parent)
            self._dialog.changed.connect(self.save)
            self._dialog.destroyed.connect(self._dialog_gone)
        self._dialog.set_state(self.state())
        self._dialog.show()
        self._dialog.raise_()
        self._dialog.activateWindow()

    def _dialog_gone(self, *_args) -> None:
        self._dialog = None

    # ---- mpv -----------------------------------------------------------
    def _apply(self) -> None:
        base = str((self.ctx.settings.get("mpv_options") or {}).get("af", "") or "")
        self.ctx.player.set("af", eq.merge(base, eq.chain(self.state())))

    def _on_setting(self, key: str) -> None:
        if key == "mpv_options":
            self._timer.start()
        elif key == "audio.eq":
            self.ctx.actions.set_checked("audio.equalizer", bool(self.state()["enabled"]))
            if self._dialog is not None:
                self._dialog.set_state(self.state())
            self._timer.start()


def register(ctx):
    feature = EqualizerFeature(ctx)
    A = ctx.actions
    A.add("audio.equalizer", "Equalizer", feature.toggle,
          checkable=True, checked=bool(feature.state()["enabled"]))
    A.add("audio.equalizer_settings", "Equalizer…", feature.open_dialog, "Ctrl+Shift+E")