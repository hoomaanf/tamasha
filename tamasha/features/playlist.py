from __future__ import annotations

REPEAT_MODES = ["off", "all", "one"]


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
