"""
Look and colour scheme.

Two ways to look:

* **native** (default, `ui.follow_system` on): whatever the desktop gives us -
  the Qt widget style (Breeze on KDE), the desktop palette (so dark/light comes
  from KDE/GNOME itself) and the desktop icon theme. We apply no stylesheet here,
  so the app looks like every other Qt app on the machine. `ui.style` may still
  name a specific style (Breeze, Oxygen, ...) instead of the desktop default.
* **Tamasha skins**: when the system colour scheme is not followed, the skin from
  `ui.skin` is used - Fusion plus our own palette and QSS (`dark`, `light`, or a
  custom ~/.config/tamasha/skins/<name>.qss).

Dark/light detection order: Qt (XDG portal / platform theme) -> kdeglobals on a
KDE session -> GTK 3/4 settings (or $GTK_THEME) -> palette luminance.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from PyQt6.QtCore import QObject, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QIcon, QPalette
from PyQt6.QtWidgets import QStyleFactory

from ..core.settings import config_dir
from . import icons

DARK = """
* { font-size: 13px; }
QMainWindow, QWidget#Central { background: #000000; }
#ControlBar { background: #1b1b1f; border-top: 1px solid #2c2c33; }
QLabel { color: #cfcfd6; }
QToolButton { background: transparent; border: none; border-radius: 4px; padding: 4px; color: #e2e2e8; }
QToolButton:hover { background: #33333b; }
QToolButton:pressed { background: #42424c; }
QSlider::groove:horizontal { height: 4px; background: #3a3a43; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #3d8bfd; border-radius: 2px; }
QSlider::handle:horizontal { width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; background: #ececf2; }
QSlider::groove:vertical { width: 4px; background: #3a3a43; border-radius: 2px; }
QSlider::handle:vertical { width: 12px; height: 12px; margin: 0 -4px; border-radius: 6px; background: #ececf2; }
QSlider#SeekBar::groove:horizontal { height: 6px; border-radius: 3px; }
QSlider#SeekBar::sub-page:horizontal { border-radius: 3px; }
QSlider#SeekBar::handle:horizontal { width: 10px; height: 10px; margin: -2px 0; }
QMenu { background: #25252b; color: #e2e2e8; border: 1px solid #3a3a43; padding: 4px; }
QMenu::item { padding: 5px 28px 5px 24px; border-radius: 3px; }
QMenu::item:selected { background: #3d8bfd; color: white; }
QMenu::item:disabled { color: #70707a; }
QMenu::separator { height: 1px; background: #3a3a43; margin: 4px 6px; }
QDockWidget { color: #cfcfd6; }
QDockWidget::title { background: #1b1b1f; padding: 6px; }
QListWidget { background: #17171b; color: #dcdce2; border: none; outline: 0; }
QListWidget::item { padding: 4px 6px; }
QListWidget::item:selected { background: #2f4f86; color: white; }
QToolTip { background: #25252b; color: #e2e2e8; border: 1px solid #3a3a43; padding: 3px; }
QScrollBar:vertical { background: #17171b; width: 10px; }
QScrollBar::handle:vertical { background: #3a3a43; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
#PlaylistTotal { color: #a9a9b3; border-top: 1px solid #2c2c33; }
"""

LIGHT = """
* { font-size: 13px; }
QMainWindow, QWidget#Central { background: #ffffff; }
#ControlBar { background: #f1f1f3; border-top: 1px solid #d7d7dd; }
QLabel { color: #2a2a30; }
QToolButton { background: transparent; border: none; border-radius: 4px; padding: 4px; color: #2a2a30; }
QToolButton:hover { background: #e1e1e6; }
QToolButton:pressed { background: #d2d2d9; }
QSlider::groove:horizontal { height: 4px; background: #c9c9d1; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #2f74d0; border-radius: 2px; }
QSlider::handle:horizontal { width: 12px; height: 12px; margin: -4px 0; border-radius: 6px; background: #3a3a42; }
QSlider::groove:vertical { width: 4px; background: #c9c9d1; border-radius: 2px; }
QSlider::handle:vertical { width: 12px; height: 12px; margin: 0 -4px; border-radius: 6px; background: #3a3a42; }
QSlider#SeekBar::groove:horizontal { height: 6px; border-radius: 3px; }
QSlider#SeekBar::sub-page:horizontal { border-radius: 3px; }
QSlider#SeekBar::handle:horizontal { width: 10px; height: 10px; margin: -2px 0; }
QMenu { background: #ffffff; color: #2a2a30; border: 1px solid #cfcfd6; padding: 4px; }
QMenu::item { padding: 5px 28px 5px 24px; border-radius: 3px; }
QMenu::item:selected { background: #2f74d0; color: white; }
QMenu::item:disabled { color: #9a9aa5; }
QMenu::separator { height: 1px; background: #dcdce2; margin: 4px 6px; }
QDockWidget { color: #2a2a30; }
QDockWidget::title { background: #f1f1f3; padding: 6px; }
QListWidget { background: #ffffff; color: #232329; border: none; outline: 0; }
QListWidget::item { padding: 4px 6px; }
QListWidget::item:selected { background: #cfe0f8; color: #101014; }
QToolTip { background: #ffffff; color: #2a2a30; border: 1px solid #cfcfd6; padding: 3px; }
QScrollBar:vertical { background: #f0f0f2; width: 10px; }
QScrollBar::handle:vertical { background: #c4c4cc; border-radius: 4px; min-height: 24px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
#PlaylistTotal { color: #5f5f6b; border-top: 1px solid #dcdce2; }
"""

BUILTIN = {"dark": DARK, "light": LIGHT}
NATIVE = "native"                     # label of the "follow the desktop" look


class _Signals(QObject):
    """Emitted after a look was applied; widgets re-tint their icons on it."""
    changed = pyqtSignal(str)


signals = _Signals()


# ----------------------------------------------------------------------
# what the desktop says
# ----------------------------------------------------------------------
def _qt_scheme() -> str | None:
    try:
        scheme = QGuiApplication.styleHints().colorScheme()
    except Exception:
        return None
    if scheme == Qt.ColorScheme.Dark:
        return "dark"
    if scheme == Qt.ColorScheme.Light:
        return "light"
    return None


def _ini(path: Path) -> dict[str, str]:
    """Flat "key = value" reader for KDE/GTK config files."""
    out: dict[str, str] = {}
    try:
        text = path.read_text("utf-8", "replace")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if "=" in line and not line.startswith(("#", "[")):
            key, value = line.split("=", 1)
            out.setdefault(key.strip(), value.strip())
    return out


def _config_home() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))


def _kde_scheme() -> str | None:
    """kdeglobals [Colors:Window] BackgroundNormal."""
    cfg = _ini(_config_home() / "kdeglobals")
    try:
        r, g, b = (int(v) for v in cfg["BackgroundNormal"].split(",")[:3])
    except (KeyError, ValueError):
        return None
    return "dark" if (0.299 * r + 0.587 * g + 0.114 * b) < 128 else "light"


def _gtk_scheme() -> str | None:
    """GTK 3/4 settings.ini, or the GTK_THEME environment variable."""
    override = os.environ.get("GTK_THEME", "")
    if override:
        return "dark" if override.lower().endswith(":dark") or "dark" in override.lower() else "light"
    cfg: dict[str, str] = {}
    for path in (_config_home() / "gtk-4.0" / "settings.ini",
                 _config_home() / "gtk-3.0" / "settings.ini",
                 Path("/etc/gtk-3.0/settings.ini")):
        for key, value in _ini(path).items():
            cfg.setdefault(key, value)
    if cfg.get("gtk-application-prefer-dark-theme", "").lower() in ("1", "true", "yes"):
        return "dark"
    name = cfg.get("gtk-theme-name", "")
    if name:
        return "dark" if "dark" in name.lower() else "light"
    return None


def _kde_session() -> bool:
    return "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "") or "KDE_FULL_SESSION" in os.environ


def system_scheme() -> str:
    """"dark" or "light" as the desktop reports it."""
    for probe in ((_kde_scheme, _gtk_scheme) if _kde_session() else (_gtk_scheme, _kde_scheme)):
        scheme = _qt_scheme() or probe()
        if scheme:
            return scheme
    try:
        window = QGuiApplication.palette().color(QPalette.ColorRole.Window)
        return "dark" if window.lightness() < 128 else "light"
    except Exception:
        return "dark"


def _installed_icon_theme(name: str) -> bool:
    for base in (Path("/usr/share/icons"), Path.home() / ".local/share/icons", Path.home() / ".icons"):
        if (base / name).is_dir():
            return True
    return False


def _icon_theme_name() -> str | None:
    """Icon theme to use when Qt itself did not get one from the platform theme."""
    current = QIcon.themeName()
    if current and current.lower() != "hicolor":      # hicolor is the "nothing found" theme
        return None
    cfg = _ini(_config_home() / "kdeglobals")
    candidates = [cfg.get("Theme", ""), _gtk_icon_theme()]
    for name in candidates:
        if name and _installed_icon_theme(name):
            return name
    return None


def _gtk_icon_theme() -> str:
    for path in (_config_home() / "gtk-4.0" / "settings.ini", _config_home() / "gtk-3.0" / "settings.ini"):
        name = _ini(path).get("gtk-icon-theme-name", "")
        if name:
            return name
    return ""


# ----------------------------------------------------------------------
# the widget style in use
# ----------------------------------------------------------------------
# Qt wraps the style in a QStyleSheetStyle as soon as a stylesheet is set, and that
# wrapper hides the real style's name, so we track what we applied ourselves.
_platform_style = ""        # what the desktop gave us at startup, e.g. "breeze"
_applied_style = ""         # base style currently applied by us


def _remember_platform(app) -> None:
    global _platform_style
    if _platform_style:
        return
    style = app.style()
    _platform_style = (style.objectName() or _class_style(style) or "fusion").lower()


def _class_style(style) -> str:
    """Base style for styles that do not set an object name (Fusion among them)."""
    cls = style.metaObject().className().lower()
    for name in ("fusion", "breeze", "oxygen", "windows", "union"):
        if name in cls:
            return name
    return ""


def current_style(app) -> str:
    """Name of the base widget style in use (bookkeeping, see above)."""
    return _applied_style or _platform_style or _class_style(app.style()) or "unknown"


# ----------------------------------------------------------------------
# resolving the requested look
# ----------------------------------------------------------------------
def available_styles() -> list[str]:
    """Widget styles we can offer; Fusion is left out (that one means a Tamasha skin)."""
    try:
        return [s for s in QStyleFactory.keys() if s.lower() != "fusion"]
    except Exception:
        return []


def resolve_style(settings) -> str:
    """Style to apply: "" = keep what the desktop gave us, else a QStyleFactory key."""
    if settings is None or isinstance(settings, str):
        return ""
    if not settings.get("ui.follow_system", True):
        return "Fusion"                              # Tamasha skins are built on Fusion
    name = str(settings.get("ui.style", "auto") or "auto").strip()
    if name.lower() in ("", "auto", "desktop"):
        return ""
    if name.lower() == "fusion":
        return "Fusion"
    return name if name in available_styles() else ""


def resolve(settings) -> tuple[str, str]:
    """(label of the look that is applied, scheme)."""
    if isinstance(settings, str):
        name = settings or "dark"
        return name, (name if name in BUILTIN else _custom_scheme(name))
    if settings is None or settings.get("ui.follow_system", True):
        return NATIVE, system_scheme()
    name = str(settings.get("ui.skin", "dark") or "dark")
    return name, (name if name in BUILTIN else _custom_scheme(name))


def _custom_scheme(name: str) -> str:
    """Custom skins announce their scheme in the file name, else the system decides."""
    low = name.lower()
    if "light" in low:
        return "light"
    if "dark" in low or "amoled" in low:
        return "dark"
    return system_scheme()


def use_desktop_icons(settings, scheme: str) -> bool:
    """Desktop icon sets belong to the desktop scheme; if a skin is forced for the other
    scheme those icons would be invisible, so our own tinted icons are used instead."""
    if settings is None or isinstance(settings, str):
        return True
    return bool(settings.get("ui.system_icons", True)) and scheme == system_scheme()


def user_qss(label: str) -> str | None:
    """Contents of ~/.config/tamasha/skins/<label>.qss, if the user made one."""
    if label == NATIVE:
        return None
    path = config_dir() / "skins" / f"{label}.qss"
    if not path.is_file():
        return None
    try:
        return path.read_text("utf-8")
    except OSError as e:
        print(f"[theme] cannot read {path}: {e}", file=sys.stderr)
        return None


# ----------------------------------------------------------------------
# applying
# ----------------------------------------------------------------------
def _dark_palette() -> QPalette:
    text, dim = QColor("#e4e4ea"), QColor("#9a9aa5")
    window, base, alt = QColor("#1d1d21"), QColor("#151519"), QColor("#26262c")
    accent, highlight_text = QColor("#3d8bfd"), QColor("#ffffff")
    p = QPalette()
    for group in (QPalette.ColorGroup.Active, QPalette.ColorGroup.Inactive):
        p.setColor(group, QPalette.ColorRole.Window, window)
        p.setColor(group, QPalette.ColorRole.WindowText, text)
        p.setColor(group, QPalette.ColorRole.Base, base)
        p.setColor(group, QPalette.ColorRole.AlternateBase, alt)
        p.setColor(group, QPalette.ColorRole.Text, text)
        p.setColor(group, QPalette.ColorRole.Button, window)
        p.setColor(group, QPalette.ColorRole.ButtonText, text)
        p.setColor(group, QPalette.ColorRole.BrightText, QColor("#ffffff"))
        p.setColor(group, QPalette.ColorRole.ToolTipBase, base)
        p.setColor(group, QPalette.ColorRole.ToolTipText, text)
        p.setColor(group, QPalette.ColorRole.Highlight, accent)
        p.setColor(group, QPalette.ColorRole.HighlightedText, highlight_text)
        p.setColor(group, QPalette.ColorRole.Link, accent)
        p.setColor(group, QPalette.ColorRole.PlaceholderText, dim)
    for role in (QPalette.ColorRole.WindowText, QPalette.ColorRole.Text, QPalette.ColorRole.ButtonText):
        p.setColor(QPalette.ColorGroup.Disabled, role, dim)
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.Highlight, QColor("#3a3a43"))
    p.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, dim)
    return p


def _palette_is_dark(palette: QPalette) -> bool:
    return palette.color(QPalette.ColorRole.Window).lightness() < 128


def _light_palette() -> QPalette:
    """Fusion's own light palette: deterministic, and what the light skin was written for."""
    style = QStyleFactory.create("Fusion")
    return style.standardPalette() if style is not None else QPalette()


def _apply_style(app, requested: str) -> None:
    """Set the base widget style; "" means 'whatever the desktop gave us'."""
    global _applied_style
    target = requested.lower() if requested else _platform_style
    if not target or target == _applied_style:
        return
    app.setStyle(requested or _platform_style)
    _applied_style = target


def apply_theme(app, settings=None) -> str:
    """Apply style + palette + stylesheet + icon tint. Returns the label that was applied."""
    _remember_platform(app)
    label, scheme = resolve(settings)
    style = resolve_style(settings)
    if label != NATIVE and not style:
        style = "Fusion"          # Tamasha skins are built on Fusion (also for apply_theme(app, "dark"))
    _apply_style(app, style)
    qss = user_qss(label)

    if qss is not None:                                     # explicit custom skin
        app.setStyleSheet(qss)
        app.setPalette(_dark_palette() if scheme == "dark" else _light_palette())
    elif label == NATIVE:                                   # desktop look: style + palette do it all
        app.setStyleSheet("")
        app.setPalette(QPalette())                          # back to the palette of the platform theme
        if _palette_is_dark(app.palette()) != (scheme == "dark"):
            # e.g. plain Fusion on a dark desktop: that style brings no dark palette of its own
            app.setPalette(_dark_palette() if scheme == "dark" else _light_palette())
    else:                                                   # built-in Tamasha skin
        app.setStyleSheet(BUILTIN.get(label) or BUILTIN[scheme])
        app.setPalette(_dark_palette() if scheme == "dark" else _light_palette())

    icons.configure(scheme, use_desktop_icons(settings, scheme))
    name = _icon_theme_name()
    if name:
        QIcon.setThemeName(name)              # desktop gave Qt nothing: take the KDE/GTK theme
    signals.changed.emit(label)
    return label
