"""
The equalizer's state and the mpv audio filter chain it turns into.

Ten bands an octave apart (31 Hz … 16 kHz), each a peaking biquad from FFmpeg's
`equalizer` filter, with a preamp in front so a boosted curve does not clip. The
result is a plain string for mpv's `af` property.

`af` is shared: whatever the raw-mpv-options box in Preferences put there is the
base chain, and the equalizer is appended to it (see `merge`), so switching the
equalizer off restores exactly what the user had.
"""
from __future__ import annotations

BANDS = (31, 62, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
BAND_LABELS = ("31", "62", "125", "250", "500", "1k", "2k", "4k", "8k", "16k")
GAIN_MAX = 12.0                 # dB, the classic ±12 dB graphic-equalizer range
PREAMP_MAX = 12.0

# The classic Winamp/PotPlayer curves (gains in dB, low band first).
PRESETS: dict[str, list[float]] = {
    "Flat":              [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "Classical":         [0, 0, 0, 0, 0, 0, -4.5, -4.5, -4.5, -6],
    "Club":              [0, 0, 8, 5, 5, 5, 3, 0, 0, 0],
    "Dance":             [9, 7, 2, 0, 0, -5, -7, -7, 0, 0],
    "Full Bass":         [-8, -8, -8, 0, 4, 9, 12, 12, 11, 10],
    "Full Bass & Treble": [7, 5, 0, -7, -4, 2, 8, 9, 9, 9],
    "Full Treble":       [-9, -9, -9, -4, 2, 11, 12, 12, 12, 12],
    "Headphones":        [4, 11, 5, -3, -2, 1, 4, 9, 12, 12],
    "Large Hall":        [10, 10, 5, 5, 0, -4, -4, -4, 0, 0],
    "Live":              [-4.5, 0, 4, 5, 5, 5, 4, 2, 2, 2],
    "Loudness":          [6, 2, 0, -2, 0, 0, 4, 8, 9, 9],
    "Party":             [7, 7, 0, 0, 0, 0, 0, 0, 7, 7],
    "Pop":               [-1.5, -1, 0, 2, 4, 4, 2, 0, -1, -1.5],
    "Reggae":            [0, 0, 0, -5.5, 0, 6.5, 6.5, 0, 0, 0],
    "Rock":              [8, 5, -5.5, -8, -3, 4, 8.5, 11, 11, 11],
    "Ska":               [-2.5, -5, -4, 0, 4, 5.5, 9, 11, 10.5, 9.5],
    "Soft":              [5, 3, 0, -2, -4, -2, 0, 3, 5, 5],
    "Soft Rock":         [4, 4, 2, 0, -4, -5, -3, 0, 2, 8],
    "Techno":            [8, 5.5, 0, -5.5, -5, 0, 8, 5.5, 0, 0],
    "Vocal":             [-3, -6, -3, 1.5, 5, 5.5, 6, 4, 0, -2.5],
}
CUSTOM = "Custom"
DEFAULT_PRESET = "Flat"


def default_state() -> dict:
    return {"enabled": False, "preset": DEFAULT_PRESET, "preamp": 0.0,
            "bands": [0.0] * len(BANDS)}


def _clamp(v, low: float, high: float) -> float:
    try:
        return max(low, min(high, float(v)))
    except (TypeError, ValueError):
        return 0.0


def normalize(state) -> dict:
    """A settings.json the user edited by hand must not break playback."""
    state = state if isinstance(state, dict) else {}
    bands = state.get("bands")
    bands = list(bands) if isinstance(bands, (list, tuple)) else []
    bands = [_clamp(g, -GAIN_MAX, GAIN_MAX) for g in bands[: len(BANDS)]]
    bands += [0.0] * (len(BANDS) - len(bands))
    preset = str(state.get("preset") or DEFAULT_PRESET)
    if preset not in PRESETS and preset != CUSTOM:
        preset = CUSTOM if any(bands) else DEFAULT_PRESET
    return {
        "enabled": bool(state.get("enabled", False)),
        "preset": preset,
        "preamp": _clamp(state.get("preamp", 0.0), -PREAMP_MAX, PREAMP_MAX),
        "bands": [round(b, 1) for b in bands],
    }


def preset_of(bands) -> str:
    """Name of the preset this curve is, or "Custom"."""
    for name, gains in PRESETS.items():
        if all(abs(a - b) < 0.05 for a, b in zip(gains, bands)):
            return name
    return CUSTOM


def gains_of(name: str) -> list[float]:
    return list(PRESETS.get(name, PRESETS[DEFAULT_PRESET]))


def chain(state) -> str:
    """The mpv filter chain for this state; '' when the equalizer does nothing."""
    s = normalize(state)
    if not s["enabled"]:
        return ""
    filters = []
    if abs(s["preamp"]) >= 0.05:
        filters.append(f"volume={_num(s['preamp'])}dB")
    for hz, gain in zip(BANDS, s["bands"]):
        if abs(gain) >= 0.05:
            # t=o/w=1: a peaking biquad exactly one octave wide, the graphic-EQ shape
            filters.append(f"equalizer=f={hz}:t=o:w=1:g={_num(gain)}")
    return ",".join(filters)


def merge(base: str, eq_chain: str) -> str:
    """Put the equalizer after whatever else wants `af`."""
    base = (base or "").strip().strip(",")
    if not eq_chain:
        return base
    return f"{base},{eq_chain}" if base else eq_chain


def _num(v: float) -> str:
    return f"{round(float(v), 1):g}"
