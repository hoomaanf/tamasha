"""
Feature loader. Every module in this package (and every *.py in
~/.config/tamasha/plugins/) that defines `register(ctx)` is loaded at startup.
That is the extension point: new feature = new file, nothing else to edit.
"""
from __future__ import annotations

import importlib
import importlib.util
import pkgutil
import traceback

from ..core.settings import config_dir


def _register(mod, ctx) -> None:
    fn = getattr(mod, "register", None)
    if callable(fn):
        try:
            fn(ctx)
        except Exception:
            print(f"[features] {mod.__name__} failed to register:")
            traceback.print_exc()


def load_all(ctx) -> None:
    for info in pkgutil.iter_modules(__path__):
        if info.name.startswith("_"):
            continue
        _register(importlib.import_module(f"{__name__}.{info.name}"), ctx)

    plugins = config_dir() / "plugins"
    if plugins.is_dir():
        for f in sorted(plugins.glob("*.py")):
            try:
                spec = importlib.util.spec_from_file_location(f"tamasha_plugin_{f.stem}", f)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                _register(mod, ctx)
            except Exception:
                print(f"[plugins] could not load {f}:")
                traceback.print_exc()
