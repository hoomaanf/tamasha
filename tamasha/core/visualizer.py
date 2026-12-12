"""
The picture for audio-only files: an FFmpeg visualizer fed into the video output.

mpv shows embedded cover art by itself (`--audio-display=embedded-first`), so this
is only for files that have neither a real video track nor a cover. The graph
splits the audio track: one branch goes to the audio output, the other through a
visualizer to the video output. mpv applies `--af` (the equalizer) *after* the
`[ao]` label, so the sound is untouched.
"""
from __future__ import annotations

MODES = ("bars", "waves", "scope")
LABELS = {"bars": "Bars", "waves": "Waves", "scope": "Scope", "off": "Off"}

_SIZE = "s=1280x720"
_BLUE = "0x3d8bfd"                     # Tamasha's accent, so it matches the control bar

CHAINS = {
    # a filled spectrum, low frequencies on the left
    "bars": (f"[aid1]asplit[ao][vis];"
             f"[vis]showfreqs={_SIZE}:mode=bar:ascale=log:fscale=log:"
             f"win_size=2048:colors={_BLUE},format=yuv420p[vo]"),
    # the waveform scrolling to the left
    "waves": (f"[aid1]asplit[ao][vis];"
              f"[vis]showwaves={_SIZE}:mode=cline:rate=30:colors={_BLUE},"
              f"format=yuv420p[vo]"),
    # Lissajous: a straight line for a pure tone, loops for music
    "scope": (f"[aid1]asplit[ao][vis];"
              f"[vis]avectorscope={_SIZE}:mode=lissajous_xy,format=yuv420p[vo]"),
}


def chain(mode) -> str:
    """The lavfi-complex graph for a mode; '' for off or anything unknown."""
    return CHAINS.get(str(mode), "")