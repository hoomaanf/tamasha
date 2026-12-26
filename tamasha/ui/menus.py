"""
Context-menu builder.

The layout is data: strings are action ids, "-" is a separator,
("Title", [children]) is a submenu, ("@key", "Title") is a *dynamic* submenu
filled at open-time by ctx.dynamic_menus[key](menu).
"""
from __future__ import annotations

from PyQt6.QtGui import QAction, QActionGroup
from PyQt6.QtWidgets import QMenu

DEFAULT_LAYOUT: list = [
    "playback.open_file",
    "playback.open_folder",
    "playback.open_url",
    ("@recent", "Continue watching"),
    "-",
    ("Playback", [
        "playback.toggle_pause", "playback.stop", "-",
        "playback.prev", "playback.next", "-",
        "playback.seek_back_small", "playback.seek_forward_small",
        "playback.seek_back_medium", "playback.seek_forward_medium",
        "playback.seek_back_large", "playback.seek_forward_large",
        "playback.goto_time", "-",
        "playback.frame_step", "playback.frame_back", "-",
        "playback.speed_up", "playback.speed_down", "playback.speed_reset", "-",
        "playback.ab_loop",
        ("@chapters", "Chapters"),
        ("@bookmarks", "Bookmarks"), "-",
        "bookmarks.add", "bookmarks.next", "bookmarks.prev", "-",
        "power.keep_awake",
    ]),
    ("Video", [
        ("@aspect", "Aspect ratio"),
        ("@rotate", "Rotate"),
        "view.flip_h", "view.flip_v", "-",
        "view.zoom_in", "view.zoom_out", "view.zoom_reset", "-",
        ("Color", [
            "view.brightness_up", "view.brightness_down",
            "view.contrast_up", "view.contrast_down",
            "view.saturation_up", "view.saturation_down",
            "view.gamma_up", "view.gamma_down",
            "view.hue_up", "view.hue_down", "-",
            "view.color_reset",
        ]),
        "-",
        ("@shaders", "Shaders"),
        ("@visualizer", "Visualization"),
        "view.screenshot",
    ]),
    ("Audio", [
        ("@audio_tracks", "Audio track"), "-",
        "audio.volume_up", "audio.volume_down", "audio.toggle_mute", "-",
        "audio.delay_minus", "audio.delay_plus", "audio.delay_reset", "-",
        "audio.equalizer", "audio.equalizer_settings",
    ]),
    ("Subtitles", [
        "subtitles.toggle",
        ("@sub_tracks", "Subtitle track"),
        ("@sub_tracks_second", "Second subtitle track"),
        "subtitles.load", "-",
        "subtitles.delay_minus", "subtitles.delay_plus", "subtitles.delay_reset", "-",
        "subtitles.scale_up", "subtitles.scale_down", "subtitles.pos_up", "subtitles.pos_down",
    ]),
    ("Playlist", [
        "playlist.open", "playlist.save", "-",
        "playlist.add_files", "playlist.add_folder", "playlist.add_url", "-",
        "playlist.undo", "playlist.sort_name", "playlist.sort_path", "-",
        "playlist.toggle", "playlist.cycle_repeat", "playlist.toggle_shuffle", "-", "playlist.clear",
    ]),
    "-",
    "view.fullscreen",
    "view.always_on_top",
    "-",
    "app.preferences",
    "playback.quit",
]


def add_radio_items(menu: QMenu, items, is_current, on_pick) -> None:
    """items: [(label, value)]; is_current(value)->bool; on_pick(value)."""
    group = QActionGroup(menu)
    group.setExclusive(True)
    for label, value in items:
        a = QAction(label, menu)
        a.setCheckable(True)
        a.setChecked(bool(is_current(value)))
        a.triggered.connect(lambda _=False, v=value: on_pick(v))
        group.addAction(a)
        menu.addAction(a)


def _fill(ctx, menu: QMenu, items) -> None:
    for it in items:
        if it == "-":
            menu.addSeparator()
        elif isinstance(it, str):
            act = ctx.actions.qaction(it)
            if act is not None:
                menu.addAction(act)
            else:
                print(f"[menu] unknown action id in layout: {it}")
        elif it[0].startswith("@"):
            sub = menu.addMenu(it[1])
            fn = ctx.dynamic_menus.get(it[0][1:])
            if fn:
                fn(sub)
            if sub.isEmpty():
                sub.setEnabled(False)
        else:
            sub = menu.addMenu(it[0])
            _fill(ctx, sub, it[1])


def build_context_menu(ctx, parent) -> QMenu:
    menu = QMenu(parent)
    _fill(ctx, menu, ctx.menu_layout)
    return menu
