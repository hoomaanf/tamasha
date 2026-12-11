"""
Follows the desktop's dark/light preference.

Qt reports the setting (KDE/GNOME, XDG desktop portal) or ui.theme falls back to
kdeglobals; when it flips we re-apply palette + skin + icon tint, and the control
bar re-tints its icons on theme.signals.
"""
from __future__ import annotations

import traceback

from PyQt6.QtCore import QObject
from PyQt6.QtGui import QGuiApplication

from ..ui.theme import apply_theme


def register(ctx):
    _Follower(ctx)


class _Follower(QObject):
    def __init__(self, ctx):
        super().__init__(ctx.app)
        self.ctx = ctx
        QGuiApplication.styleHints().colorSchemeChanged.connect(self._reapply)
        ctx.settings.changed.connect(self._on_setting)

    def _on_setting(self, key: str) -> None:
        if key in ("ui.skin", "ui.follow_system"):
            self._reapply()

    def _reapply(self, *_args) -> None:
        try:
            apply_theme(self.ctx.app, self.ctx.settings)
        except Exception:
            traceback.print_exc()
