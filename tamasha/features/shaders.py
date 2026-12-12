"""
GLSL shaders for the video: the ones shipped in tamasha/shaders, plus anything
the user drops into ~/.config/tamasha/shaders (Anime4K, FSRCNNX, …).

mpv applies a shader list in order (`glsl-shaders`), so the menu is multi-select:
a denoiser and a sharpener can both be on. The chosen shaders are stored as
`builtin/<file>` / `user/<file>`, so a shader the user deletes simply drops out
instead of breaking playback.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QObject, QUrl
from PyQt6.QtGui import QAction, QDesktopServices
from PyQt6.QtWidgets import QMenu

from ..core.settings import config_dir

SHADER_EXTS = (".hook", ".glsl")
BUILTIN_DIR = Path(__file__).resolve().parent.parent / "shaders"
BUILTIN_PREFIX = "builtin/"
USER_PREFIX = "user/"


def user_dir() -> Path:
    d = config_dir() / "shaders"
    try:
        d.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"[shaders] cannot create {d}: {e}")
    return d


class ShaderFeature(QObject):
    def __init__(self, ctx):
        super().__init__(ctx.app)
        self.ctx = ctx
        self.available: list[tuple[str, Path]] = []
        self._scan()
        ctx.settings.changed.connect(self._on_setting)
        ctx.player.file_loaded.connect(lambda _path: self._apply())
        self._apply()

    # ---- catalogue -----------------------------------------------------
    def _scan(self) -> None:
        self.available = []
        for prefix, folder in ((BUILTIN_PREFIX, BUILTIN_DIR), (USER_PREFIX, user_dir())):
            try:
                files = sorted(folder.iterdir()) if folder.is_dir() else []
            except OSError as e:
                print(f"[shaders] cannot read {folder}: {e}")
                continue
            for f in files:
                if f.is_file() and f.suffix.lower() in SHADER_EXTS:
                    self.available.append((prefix + f.name, f))

    def selected(self) -> list[str]:
        keys = self.ctx.settings.get("video.shaders") or []
        known = {k for k, _ in self.available}
        return [str(k) for k in keys if isinstance(k, str) and k in known]

    # ---- mpv -----------------------------------------------------------
    def _apply(self) -> None:
        paths = {k: str(p) for k, p in self.available}
        chain = ":".join(paths[k] for k in self.selected())
        current = self.ctx.player.get("glsl-shaders") or []
        if not chain and not any(current):
            return                       # already off (mpv reports empty as [] or [""])
        self.ctx.player.set("glsl-shaders", chain)

    def set_selected(self, keys) -> None:
        new = [str(k) for k in keys]
        if new != list(self.ctx.settings.get("video.shaders") or []):
            self.ctx.settings.set("video.shaders", new)     # changed -> _on_setting -> _apply
        else:
            self._apply()                                   # nothing changed: apply anyway

    def _on_setting(self, key: str) -> None:
        if key == "video.shaders":
            self._apply()

    # ---- menu ----------------------------------------------------------
    def menu(self, menu: QMenu) -> None:
        chosen = set(self.selected())
        for key, path in self.available:
            where = "Built-in" if key.startswith(BUILTIN_PREFIX) else "Yours"
            act = QAction(f"{where}: {path.stem}", menu)
            act.setCheckable(True)
            act.setChecked(key in chosen)
            act.triggered.connect(lambda checked, k=key, p=path: self._toggle(checked, k, p.stem))
            menu.addAction(act)
        if not self.available:
            act = QAction("No shaders found", menu)
            act.setEnabled(False)
            menu.addAction(act)
        menu.addSeparator()
        clear = QAction("None (clear)", menu)
        clear.setEnabled(bool(chosen))
        clear.triggered.connect(lambda: self.set_selected([]))
        menu.addAction(clear)
        reload_act = QAction("Reload list", menu)
        reload_act.triggered.connect(self.reload)
        menu.addAction(reload_act)
        open_act = QAction("Open shaders folder", menu)
        open_act.triggered.connect(self.open_folder)
        menu.addAction(open_act)

    def _toggle(self, on: bool, key: str, label: str) -> None:
        keys = self.selected()
        if on and key not in keys:
            keys.append(key)
        elif not on and key in keys:
            keys.remove(key)
        else:
            return
        self.set_selected(keys)
        self.ctx.player.osd(f"Shader {label}: " + ("on" if on else "off"))

    # ---- helpers -------------------------------------------------------
    def reload(self) -> None:
        self._scan()
        self._apply()
        n = len(self.selected())
        self.ctx.player.osd(f"Shaders: {n} active" if n else "Shaders: none")

    def open_folder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(user_dir())))


def register(ctx):
    ctx.dynamic_menus["shaders"] = ShaderFeature(ctx).menu