"""Small helpers shared by core, ui and features."""
from __future__ import annotations

import re
from pathlib import Path

VIDEO_EXTS = {
    ".mkv", ".mp4", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".mpg", ".mpeg",
    ".ts", ".m2ts", ".mts", ".3gp", ".ogv", ".vob", ".rmvb", ".divx",
}
AUDIO_EXTS = {
    ".mp3", ".flac", ".wav", ".ogg", ".opus", ".m4a", ".aac", ".wma", ".ape", ".mka",
    ".ac3", ".dts", ".alac", ".aiff",
}
MEDIA_EXTS = VIDEO_EXTS | AUDIO_EXTS
SUB_EXTS = {".srt", ".ass", ".ssa", ".sub", ".vtt", ".sup"}

_url_re = re.compile(r"^[a-z][a-z0-9+.\-]*://", re.I)


def is_url(s: str) -> bool:
    return bool(_url_re.match(s))


def natural_key(s: str):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


def fmt_time(sec) -> str:
    if sec is None or sec != sec or sec < 0:
        sec = 0
    s = int(sec)
    h, r = divmod(s, 3600)
    m, s = divmod(r, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def parse_time(text: str):
    """'90' / '1:30' / '1:02:03' -> seconds, or None if invalid."""
    text = text.strip()
    if not text:
        return None
    try:
        parts = [float(p) for p in text.split(":")]
    except ValueError:
        return None
    if len(parts) > 3:
        return None
    total = 0.0
    for p in parts:
        total = total * 60 + p
    return total


def expand_paths(paths) -> list[str]:
    """Files stay, URLs stay, folders are scanned recursively for media (natural order)."""
    out: list[str] = []
    for raw in paths:
        raw = str(raw)
        if is_url(raw):
            out.append(raw)
            continue
        p = Path(raw).expanduser()
        if p.is_dir():
            files = [str(f) for f in p.rglob("*") if f.is_file() and f.suffix.lower() in MEDIA_EXTS]
            out.extend(sorted(files, key=natural_key))
        elif p.is_file():
            out.append(str(p))
    return out


def track_label(t: dict) -> str:
    bits = [f"{t.get('id')}."]
    if t.get("title"):
        bits.append(str(t["title"]))
    if t.get("lang"):
        bits.append(f"[{t['lang']}]")
    if t.get("codec"):
        bits.append(f"({t['codec']})")
    return " ".join(bits)
