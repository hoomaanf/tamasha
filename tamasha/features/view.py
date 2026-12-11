from __future__ import annotations

import time
from pathlib import Path

from PyQt6.QtCore import Qt

from .. import APP_NAME
from ..ui.menus import add_radio_items

ASPECTS = [("Auto", -1.0), ("4:3", 4 / 3), ("16:9", 16 / 9), ("16:10", 16 / 10), ("21:9", 21 / 9), ("1:1", 1.0)]
COLOR_PROPS = [("brightness", "Brightness"), ("contrast", "Contrast"), ("saturation", "Saturation"),
               ("gamma", "Gamma"), ("hue", "Hue")]


def register(ctx):
    A, P, st = ctx.actions, ctx.player, ctx.settings

    # ---- window ----
    A.add("view.fullscreen", "Fullscreen", lambda on: ctx.window.set_fullscreen(on), "Return", checkable=True)
    A.add("view.exit_fullscreen", "Exit fullscreen", lambda: ctx.window.set_fullscreen(False), "Esc")

    def on_top(on):
        # Works on X11. Wayland compositors (KWin) ignore this hint; use a KWin window rule there.
        w = ctx.window
        w.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, on)
        w.show()
        st.set("window.always_on_top", on)

    A.add("view.always_on_top", "Always on top", on_top, "Ctrl+T", checkable=True,
          checked=bool(st.get("window.always_on_top")))

    # ---- zoom / flip ----
    def zoom(delta):
        def run():
            z = 0.0 if delta is None else float(P.get("video-zoom", 0.0)) + delta
            P.set("video-zoom", round(z, 2))
            P.osd(f"Zoom: {2 ** float(P.get('video-zoom', 0.0)) * 100:.0f}%")
        return run

    A.add("view.zoom_in", "Zoom in", zoom(+0.1))
    A.add("view.zoom_out", "Zoom out", zoom(-0.1))
    A.add("view.zoom_reset", "Reset zoom", zoom(None))
    A.add("view.flip_h", "Flip horizontally", lambda: P.command("vf", "toggle", "hflip"))
    A.add("view.flip_v", "Flip vertically", lambda: P.command("vf", "toggle", "vflip"))

    # ---- color ----
    def color(prop, label, sign):
        def run():
            v = max(-100, min(100, int(P.get(prop, 0)) + 2 * sign))
            P.set(prop, v)
            P.osd(f"{label}: {v}")
        return run

    for prop, label in COLOR_PROPS:
        A.add(f"view.{prop}_up", f"{label} +", color(prop, label, +1))
        A.add(f"view.{prop}_down", f"{label} -", color(prop, label, -1))

    def color_reset():
        for prop, _ in COLOR_PROPS:
            P.set(prop, 0)
        P.osd("Color reset")

    A.add("view.color_reset", "Reset color", color_reset)

    # ---- screenshot ----
    def screenshot():
        d = Path.home() / "Pictures" / APP_NAME
        d.mkdir(parents=True, exist_ok=True)
        f = d / time.strftime("shot_%Y%m%d_%H%M%S.png")
        P.command("screenshot-to-file", str(f), "subtitles")
        P.osd(f"Saved {f.name}")

    A.add("view.screenshot", "Screenshot", screenshot, "Ctrl+E")

    # ---- dynamic radio menus ----
    def aspect_menu(menu):
        cur = float(P.get("video-aspect-override", -1.0))
        add_radio_items(
            menu, ASPECTS, lambda v: abs(v - cur) < 0.01,
            lambda v: (P.set("video-aspect-override", v), P.osd("Aspect: " + next(n for n, x in ASPECTS if x == v))),
        )

    def rotate_menu(menu):
        cur = int(P.get("video-rotate", 0) or 0)
        add_radio_items(menu, [(f"{d}°", d) for d in (0, 90, 180, 270)], lambda v: v == cur,
                        lambda v: P.set("video-rotate", v))

    ctx.dynamic_menus["aspect"] = aspect_menu
    ctx.dynamic_menus["rotate"] = rotate_menu
