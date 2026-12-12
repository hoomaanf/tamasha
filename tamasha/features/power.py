"""
Power: while media plays, the screen must not blank and the machine must not
suspend itself (core/inhibit.py does the actual D-Bus work).
"""
from __future__ import annotations

from ..core.inhibit import Inhibitor


def register(ctx):
    P, A, st = ctx.player, ctx.actions, ctx.settings
    keeper = Inhibitor(st, P, parent=ctx.app)
    ctx.app.aboutToQuit.connect(keeper.shutdown)    # hand the locks back before we go

    def toggle(on: bool) -> None:
        st.set("playback.keep_awake", bool(on))     # the inhibitor follows settings.changed
        P.osd("Keep screen awake: " + ("on" if on else "off"))

    A.add("power.keep_awake", "Keep screen awake while playing", toggle, checkable=True,
          checked=bool(st.get("playback.keep_awake", True)))

    def sync(key: str) -> None:
        if key == "playback.keep_awake":            # changed from Preferences as well
            A.set_checked("power.keep_awake", bool(st.get("playback.keep_awake", True)))

    st.changed.connect(sync)
