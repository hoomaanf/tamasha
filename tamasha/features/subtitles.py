from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import QFileDialog

from ..core.utils import SUB_EXTS, track_label
from ..ui.menus import add_radio_items

SUB_FILTER = "Subtitles (" + " ".join("*" + e for e in sorted(SUB_EXTS)) + ");;All files (*)"


def register(ctx):
    A, P, st = ctx.actions, ctx.player, ctx.settings

    def toggle():
        on = not bool(P.get("sub-visibility", True))
        P.set("sub-visibility", on)
        P.osd("Subtitles: " + ("on" if on else "off"))

    def load():
        start = str(Path(P.path).parent) if P.path and "://" not in P.path else str(Path.home())
        f, _ = QFileDialog.getOpenFileName(ctx.window, "Load subtitle", start, SUB_FILTER)
        if f:
            P.add_subtitle(f)

    def delay(delta):
        def run():
            v = 0.0 if delta is None else float(P.get("sub-delay", 0.0)) + delta
            P.set("sub-delay", round(v, 3))
            P.osd(f"Subtitle delay: {P.get('sub-delay', 0.0) * 1000:.0f} ms")
        return run

    def adjust(prop, delta, label):
        def run():
            P.add(prop, delta)
            P.osd(f"{label}: {P.get(prop):.2f}" if prop == "sub-scale" else f"{label}: {P.get(prop)}")
        return run

    A.add("subtitles.toggle", "Show subtitles", toggle, "V")
    A.add("subtitles.load", "Load subtitle file…", load, "Alt+O")
    A.add("subtitles.delay_minus", "Subtitle delay -0.1s", delay(-0.1), "Alt+Left")
    A.add("subtitles.delay_plus", "Subtitle delay +0.1s", delay(+0.1), "Alt+Right")
    A.add("subtitles.delay_reset", "Reset subtitle delay", delay(None))
    A.add("subtitles.scale_up", "Larger", adjust("sub-scale", +0.1, "Subtitle size"))
    A.add("subtitles.scale_down", "Smaller", adjust("sub-scale", -0.1, "Subtitle size"))
    A.add("subtitles.pos_up", "Move up", adjust("sub-pos", -1, "Subtitle position"))
    A.add("subtitles.pos_down", "Move down", adjust("sub-pos", +1, "Subtitle position"))

    def tracks_menu(menu):
        tracks = [t for t in P.tracks if t.get("type") == "sub"]
        selected = {t["id"] for t in tracks if t.get("selected")}
        items = [("Off", "no")] + [(track_label(t), t["id"]) for t in tracks]
        add_radio_items(menu, items, lambda v: (v == "no" and not selected) or v in selected,
                        lambda v: P.set("sid", v))

    ctx.dynamic_menus["sub_tracks"] = tracks_menu
