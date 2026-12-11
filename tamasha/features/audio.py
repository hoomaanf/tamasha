from __future__ import annotations

from ..core.utils import track_label
from ..ui.menus import add_radio_items


def register(ctx):
    A, P, st = ctx.actions, ctx.player, ctx.settings

    def vol(sign):
        def run():
            P.add_volume(sign * float(st.get("audio.volume_step", 5)))
            P.osd(f"Volume: {P.get('volume', 0):.0f}%")
        return run

    def toggle_mute():
        P.set("mute", not bool(P.get("mute", False)))

    def delay(delta):
        def run():
            v = 0.0 if delta is None else float(P.get("audio-delay", 0.0)) + delta
            P.set("audio-delay", round(v, 3))
            P.osd(f"Audio delay: {P.get('audio-delay', 0.0) * 1000:.0f} ms")
        return run

    A.add("audio.volume_up", "Volume up", vol(+1), "Up")
    A.add("audio.volume_down", "Volume down", vol(-1), "Down")
    A.add("audio.toggle_mute", "Mute", toggle_mute, "M")
    A.add("audio.delay_minus", "Audio delay -0.1s", delay(-0.1), "Ctrl+Shift+Left")
    A.add("audio.delay_plus", "Audio delay +0.1s", delay(+0.1), "Ctrl+Shift+Right")
    A.add("audio.delay_reset", "Reset audio delay", delay(None))

    # persist volume / mute
    P.volume_changed.connect(lambda v: st.set("audio.volume", round(v)))
    P.mute_changed.connect(lambda m: st.set("audio.mute", bool(m)))

    def tracks_menu(menu):
        tracks = [t for t in P.tracks if t.get("type") == "audio"]
        items = [(track_label(t), t["id"]) for t in tracks]
        selected = {t["id"] for t in tracks if t.get("selected")}
        add_radio_items(menu, items, lambda v: v in selected, lambda v: P.set("aid", v))

    ctx.dynamic_menus["audio_tracks"] = tracks_menu
