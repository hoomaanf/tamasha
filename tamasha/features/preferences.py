from __future__ import annotations


def register(ctx):
    def open_prefs():
        from ..ui.preferences import PreferencesDialog   # imported lazily: keeps startup fast
        PreferencesDialog(ctx, ctx.window).exec()

    ctx.actions.add("app.preferences", "Preferences…", open_prefs, "F5")
