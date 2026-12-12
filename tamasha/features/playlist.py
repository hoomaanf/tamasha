from __future__ import annotations

from PyQt6.QtWidgets import QCheckBox, QFormLayout, QLabel, QWidget

try:                                    # the dialog module is imported lazily; keep the page optional
    from ..ui.preferences import PreferencesDialog
except Exception:                       # pragma: no cover - only if ui.preferences is refactored
    PreferencesDialog = None

REPEAT_MODES = ["off", "all", "one"]


class PlaylistPage(QWidget):
    def __init__(self, ctx):
        super().__init__()
        self.ctx = ctx
        s = ctx.settings
        form = QFormLayout(self)
        self.auto = QCheckBox("Calculate the playlist's total time automatically")
        self.auto.setChecked(bool(s.get("playlist.auto_duration", True)))
        form.addRow(self.auto)
        form.addRow(QLabel("Each item's length and the playlist total are read in the background by a\n"
                           "hidden mpv instance and cached, so a second run is instant. With this off,\n"
                           "the times are only calculated when you double-click the line under the\n"
                           "playlist (or Playlist menu → Recalculate the total time)."))

    def apply(self) -> None:
        self.ctx.settings.set("playlist.auto_duration", self.auto.isChecked())


def register(ctx):
    A, P, st = ctx.actions, ctx.player, ctx.settings

    def toggle(on):
        ctx.window.playlist_dock.setVisible(on)
        st.set("ui.playlist_visible", on)

    def cycle_repeat():
        cur = st.get("playback.repeat", "off")
        nxt = REPEAT_MODES[(REPEAT_MODES.index(cur) + 1) % len(REPEAT_MODES)] if cur in REPEAT_MODES else "off"
        st.set("playback.repeat", nxt)
        P.osd(f"Repeat: {nxt}")

    def shuffle(on):
        st.set("playback.shuffle", on)
        P.osd("Shuffle: " + ("on" if on else "off"))

    A.add("playlist.toggle", "Show playlist", toggle, "F6", checkable=True,
          checked=bool(st.get("ui.playlist_visible")))
    A.add("playlist.cycle_repeat", "Repeat mode (off / all / one)", cycle_repeat, "Ctrl+R")
    A.add("playlist.toggle_shuffle", "Shuffle", shuffle, "Ctrl+H", checkable=True,
          checked=bool(st.get("playback.shuffle")))
    A.add("playlist.clear", "Clear playlist", ctx.playlist.clear)

    if PreferencesDialog is not None and not any(t == "Playlist" for t, _c in PreferencesDialog.PAGES):
        PreferencesDialog.PAGES.append(("Playlist", PlaylistPage))