"""Read and write playlists in M3U/M3U8 and XSPF format."""
from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import unquote, urlparse
from xml.etree import ElementTree as ET

from .utils import is_url

PLAYLIST_EXTS = {".m3u", ".m3u8", ".xspf"}
PLAYLIST_FILTER = (
    "Playlists (*.m3u *.m3u8 *.xspf);;"
    "M3U playlist (*.m3u *.m3u8);;"
    "XSPF playlist (*.xspf);;"
    "All files (*)"
)
XSPF_NS = "http://xspf.org/ns/0/"


def _read_text(path: Path) -> str:
    data = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1256", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _file_uri_to_path(uri: str):
    parsed = urlparse(uri)
    if parsed.scheme.lower() != "file":
        return None
    if parsed.netloc and parsed.netloc not in ("", "localhost"):
        return None
    return unquote(parsed.path)


def resolve_entry(entry: str, base_dir: Path) -> str:
    """Turn a playlist entry into an absolute path or keep a URL."""
    entry = entry.strip()
    if not entry:
        return ""
    if entry.lower().startswith("file://"):
        local = _file_uri_to_path(entry)
        if local:
            return local
    if is_url(entry):
        return entry
    p = Path(entry).expanduser()
    if not p.is_absolute():
        p = base_dir / p
    return os.path.normpath(str(p))


def _read_m3u(path: Path) -> list[str]:
    out: list[str] = []
    base = path.parent
    for line in _read_text(path).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        resolved = resolve_entry(line, base)
        if resolved:
            out.append(resolved)
    return out


def _read_xspf(path: Path) -> list[str]:
    try:
        root = ET.fromstring(_read_text(path))
    except ET.ParseError as e:
        raise ValueError(f"invalid XSPF playlist: {e}") from e
    out: list[str] = []
    base = path.parent
    for el in root.iter():
        tag = el.tag.rsplit("}", 1)[-1]
        if tag != "location":
            continue
        resolved = resolve_entry(el.text or "", base)
        if resolved:
            out.append(resolved)
    return out


def read_playlist_file(path) -> list[str]:
    p = Path(path).expanduser()
    ext = p.suffix.lower()
    if ext == ".xspf":
        return _read_xspf(p)
    if ext in (".m3u", ".m3u8"):
        return _read_m3u(p)
    # no known extension: sniff XML vs line based playlist
    text = _read_text(p)
    if text.lstrip().startswith("<"):
        return _read_xspf(p)
    out: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            resolved = resolve_entry(line, p.parent)
            if resolved:
                out.append(resolved)
    return out


def _m3u_bytes(items) -> bytes:
    lines = ["#EXTM3U"]
    for item in items:
        item = str(item)
        title = item if is_url(item) else Path(item).name
        lines.append(f"#EXTINF:-1,{title}")
        lines.append(item)
    return ("\n".join(lines) + "\n").encode("utf-8")


def _xspf_bytes(items) -> bytes:
    ET.register_namespace("", XSPF_NS)
    playlist = ET.Element(f"{{{XSPF_NS}}}playlist", {"version": "1"})
    ET.SubElement(playlist, f"{{{XSPF_NS}}}title").text = "Tamasha playlist"
    track_list = ET.SubElement(playlist, f"{{{XSPF_NS}}}trackList")
    for item in items:
        item = str(item)
        track = ET.SubElement(track_list, f"{{{XSPF_NS}}}track")
        if is_url(item):
            location = item
            title = item
        else:
            p = Path(os.path.abspath(os.path.expanduser(item)))
            location = p.as_uri()
            title = p.name
        ET.SubElement(track, f"{{{XSPF_NS}}}location").text = location
        ET.SubElement(track, f"{{{XSPF_NS}}}title").text = title
    try:
        ET.indent(playlist, space="  ")
    except AttributeError:
        pass
    return ET.tostring(playlist, encoding="utf-8", xml_declaration=True)


def save_playlist_file(path, items) -> Path:
    p = Path(path).expanduser()
    if p.suffix.lower() not in PLAYLIST_EXTS:
        p = p.with_suffix(".m3u8")
    p.parent.mkdir(parents=True, exist_ok=True)
    data = _xspf_bytes(items) if p.suffix.lower() == ".xspf" else _m3u_bytes(items)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, p)
    return p
