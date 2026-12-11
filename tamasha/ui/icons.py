"""
Icon set: the desktop's icon theme first, our own tinted SVG as fallback.

Buttons ask for a neutral name ("play", "volume_muted", ...). We look up the
freedesktop name in the desktop theme (Breeze, Papirus, Adwaita, ...), so Tamasha
looks native. If the theme has no such icon - or the theme cannot work with the
current skin (a light icon set on the dark skin) - we draw our own SVG tinted to
the scheme, so icons are never invisible and never turn into text glyphs.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QByteArray, QSize, Qt
from PyQt6.QtGui import QGuiApplication, QIcon, QPainter, QPixmap
from PyQt6.QtSvg import QSvgRenderer

# our name -> freedesktop/theme names, tried in order
THEME_NAMES: dict[str, tuple[str, ...]] = {
    "play": ("media-playback-start", "player_start"),
    "pause": ("media-playback-pause", "player_pause"),
    "stop": ("media-playback-stop", "player_stop"),
    "prev": ("media-skip-backward", "player_rew"),
    "next": ("media-skip-forward", "player_fwd"),
    "volume_high": ("audio-volume-high", "audio-volume-medium"),
    "volume_muted": ("audio-volume-muted", "audio-volume-low"),
    "playlist": ("view-media-playlist", "media-playlist"),
    "fullscreen": ("view-fullscreen", "view-fullscreen-symbolic"),
    "folder_open": ("document-open", "folder-open", "folder"),
    "url": ("insert-link", "internet-web-browser", "web-browser"),
}

# 24x24 viewBox, {c} = icon colour
SVG: dict[str, str] = {
    "play": '<path d="M8 5l11 7-11 7z" fill="{c}"/>',
    "pause": '<rect x="7" y="5" width="3.6" height="14" rx="1.2" fill="{c}"/>'
             '<rect x="13.4" y="5" width="3.6" height="14" rx="1.2" fill="{c}"/>',
    "stop": '<rect x="6.5" y="6.5" width="11" height="11" rx="1.8" fill="{c}"/>',
    "prev": '<rect x="5.5" y="5.5" width="2.4" height="13" rx="1" fill="{c}"/>'
            '<path d="M19 5.5v13L9.4 12z" fill="{c}"/>',
    "next": '<rect x="16.1" y="5.5" width="2.4" height="13" rx="1" fill="{c}"/>'
            '<path d="M5 5.5v13L14.6 12z" fill="{c}"/>',
    "volume_high": '<path d="M4 9.2h3.2L12 5.2v13.6L7.2 14.8H4z" fill="{c}"/>'
                   '<path d="M15.3 9.4a3.6 3.6 0 0 1 0 5.2M17.9 6.9a7.2 7.2 0 0 1 0 10.2" '
                   'fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round"/>',
    "volume_muted": '<path d="M4 9.2h3.2L12 5.2v13.6L7.2 14.8H4z" fill="{c}"/>'
                    '<path d="M15.4 9.6l5 4.8M20.4 9.6l-5 4.8" fill="none" stroke="{c}" '
                    'stroke-width="1.8" stroke-linecap="round"/>',
    "playlist": '<path d="M4 6.5h11M4 12h11M4 17.5h7" fill="none" stroke="{c}" '
                'stroke-width="2" stroke-linecap="round"/>'
                '<path d="M16.3 8.6l5.2 3.4-5.2 3.4z" fill="{c}"/>',
    "fullscreen": '<path d="M4 9V5.5A1.5 1.5 0 0 1 5.5 4H9M15 4h3.5A1.5 1.5 0 0 1 20 5.5V9'
                  'M20 15v3.5a1.5 1.5 0 0 1-1.5 1.5H15M9 20H5.5A1.5 1.5 0 0 1 4 18.5V15" '
                  'fill="none" stroke="{c}" stroke-width="2" stroke-linecap="round"/>',
    "folder_open": '<path d="M3.6 6.6h5l1.7 2.1h9.1v8.6a1.7 1.7 0 0 1-1.7 1.7H5.3a1.7 1.7 0 0 1-1.7-1.7z" '
                   'fill="none" stroke="{c}" stroke-width="1.8" stroke-linejoin="round"/>',
    "url": '<circle cx="12" cy="12" r="7.8" fill="none" stroke="{c}" stroke-width="1.8"/>'
           '<path d="M4.3 12h15.4M12 4.3c2.4 2.4 2.4 13 0 15.4M12 4.3c-2.4 2.4-2.4 13 0 15.4" '
           'fill="none" stroke="{c}" stroke-width="1.5"/>',
}

# window / task bar icon: the real artwork lives next to this file (see
# packaging/icons/build-icons.sh); APP_SVG is the drawn fallback when it is missing.
APP_SVG = ('<rect x="3" y="3" width="42" height="42" rx="10" fill="#2b2b31"/>'
           '<path d="M19.5 14.5l15.5 9.5-15.5 9.5z" fill="#3d8bfd"/>')
APP_VIEWBOX = "0 0 48 48"
_APP_ART = Path(__file__).with_name("app_icon.png")

TINT = {"dark": "#e6e6ec", "light": "#26262c"}      # built-in icon colour per scheme

_color = TINT["dark"]
_use_theme = True
_cache: dict[tuple[str, str, int, int, bool], QIcon] = {}


def configure(scheme: str, use_theme_icons: bool) -> None:
    """Called by ui.theme: scheme picks the tint, the flag allows desktop theme icons."""
    global _color, _use_theme
    color = TINT.get(scheme, TINT["dark"])
    if (color, use_theme_icons) != (_color, _use_theme):
        _color, _use_theme = color, use_theme_icons
        _cache.clear()


def icon(name: str, size: int = 20) -> QIcon:
    """Desktop theme icon when available, else our tinted SVG."""
    dpr = _dpr()
    key = (name, _color, size, dpr, _use_theme)
    ico = _cache.get(key)
    if ico is None:
        ico = (_from_theme(name, size) if _use_theme else None) or _from_svg(name, size, dpr) \
            or QIcon.fromTheme(name)
        _cache[key] = ico
    return ico


def app_icon(size: int = 64) -> QIcon:
    """Window / task bar / idle-screen icon.

    Uses the bundled artwork (packaging/icons/source -> app_icon.png) and falls back
    to a drawn placeholder if that file is missing.
    """
    if _APP_ART.is_file():
        return QIcon(str(_APP_ART))
    return QIcon(_pixmap(APP_SVG, size, _dpr(), APP_VIEWBOX))


def _from_theme(name: str, size: int) -> QIcon | None:
    for theme_name in THEME_NAMES.get(name, ()):
        ico = QIcon.fromTheme(theme_name)
        if not ico.isNull() and not ico.pixmap(size, size).isNull():
            return ico
    return None


def _from_svg(name: str, size: int, dpr: int) -> QIcon | None:
    svg = SVG.get(name)
    return QIcon(_pixmap(svg.format(c=_color), size, dpr)) if svg else None


def _dpr() -> int:
    screen = QGuiApplication.primaryScreen()
    return max(1, round(screen.devicePixelRatio())) if screen else 1


def _pixmap(body: str, size: int, dpr: int, viewbox: str = "0 0 24 24") -> QPixmap:
    doc = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{viewbox}" '
           f'width="{size}" height="{size}">{body}</svg>')
    pm = QPixmap(QSize(size * dpr, size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(doc.encode("utf-8")))
    painter = QPainter(pm)
    renderer.render(painter)
    painter.end()
    return pm
