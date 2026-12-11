# Tamasha — a PotPlayer-style player for Linux (PyQt6 + libmpv)

Source: <https://github.com/hoomaanf/tamasha>

## Install

Any Linux distribution, from this source tree:

    ./packaging/install.sh --deps          # fetch mpv + PyQt6 + python-mpv, then install
    ./packaging/install.sh                 # install into ~/.local, no root
    sudo ./packaging/install.sh --system   # install into /usr (also registers the app id)

`--deps` knows Arch/Parch/Manjaro, Debian/Ubuntu, Fedora/RHEL and openSUSE (and falls back
to the package manager it finds); `--dry-run` prints the plan; `--uninstall` removes it.
Settings stay in `~/.config/tamasha`.

On Arch there is also an AUR package that clones the repository:

    yay -S tamasha-git                     # after the package is uploaded to the AUR
    cd packaging/aur/tamasha-git && makepkg -si    # or build it locally right now

Then run `tamasha` (or, without installing, `python run.py [file|folder|url ...]`).
The installer and the package put the launcher in `<prefix>/bin/tamasha`, the modules in
`<prefix>/lib/tamasha`, the desktop entry in `<prefix>/share/applications` and the icons
in `share/icons/hicolor/<size>/apps`.

## Architecture (the pillars)
    tamasha/core/actions.py    ActionRegistry: every feature = an action id ("playback.toggle_pause").
                              Menus, buttons, hotkeys and mouse gestures all refer to ids only.
    tamasha/core/player.py     The ONLY place that talks to libmpv. Exposes Qt signals + helper methods.
    tamasha/core/session.py    open / next / prev / resume / autoplay-next (player + playlist + history).
    tamasha/core/settings.py   ~/.config/tamasha/settings.json (hotkeys, mouse bindings, raw mpv_options...)
    tamasha/ui/gl_video.py     libmpv render API inside QOpenGLWidget  -> works on Wayland and X11.
    tamasha/ui/menus.py        Context-menu layout is DATA (DEFAULT_LAYOUT); dynamic submenus via ctx.dynamic_menus.
    tamasha/ui/theme.py        Skins = QSS files; put yours in ~/.config/tamasha/skins/<name>.qss
    tamasha/features/*.py      One file per feature group. Each defines register(ctx).

## Adding a feature (this is how you "grow wings")
Create `tamasha/features/myfeature.py` (or `~/.config/tamasha/plugins/myfeature.py`):

    def register(ctx):
        P = ctx.player
        ctx.actions.add("view.my_thing", "My thing", lambda: P.osd("hello"), "Ctrl+M")
        ctx.menu_layout.append("view.my_thing")      # show it in the right-click menu

Hotkeys can be overridden in settings.json: `"hotkeys": {"playback.stop": "Ctrl+S"}`.
Mouse gestures: `"mouse": {"double_click": "view.fullscreen", ...}`.
Raw mpv options: `"mpv_options": {"sub-codepage": "cp1256", "scale": "ewa_lanczossharp"}`.

## Included now
Open file/folder/URL, drag&drop (Shift = append, .srt/.ass drops load as subtitle), playlist dock
(drag reorder, repeat/shuffle), resume position, speed, frame step, A-B repeat, go-to-time, chapters,
audio/subtitle track menus + delay, preferences dialog (F5) with hotkey/mouse editors, aspect/rotate/flip/zoom/color, screenshot (Ctrl+E), volume/mute
(up to 200%), fullscreen with auto-hide, PotPlayer-style default hotkeys, single instance,
dark/light skin that follows the desktop colour scheme (built-in SVG icons, custom skins in
`~/.config/tamasha/skins/<name>.qss`).

Seek bar: hover thumbnails (second hidden mpv instance, cached in 5 s steps), chapter marks, A-B region
highlight, chapter title in the hover tooltip. Configure on Preferences → Seek bar.

Start it with no arguments and it is an empty player: an idle screen with the logo, a drop hint and
Open buttons, ready for a file, folder, URL or a drag & drop.

Look: by default Tamasha follows the desktop - the Qt widget style it gives us (Breeze on KDE), the
desktop palette (so dark/light comes from KDE/GNOME itself) and the desktop icon theme (Breeze,
Papirus, ...). A specific widget style can be picked in Preferences; turning "follow the desktop"
off switches to Tamasha's own Fusion-based skins (`dark`, `light`, or a custom
`~/.config/tamasha/skins/<name>.qss`), whose buttons use Tamasha's tinted icons.
Dark/light detection order: Qt (XDG portal / platform theme) → `kdeglobals` (KDE sessions) →
GTK 3/4 `settings.ini` or `$GTK_THEME` → palette luminance.

## Roadmap (next stages)
equalizer · shaders · bookmarks · clip cutting · subtitle styling (RTL/Persian) ·
skins & translations (Persian RTL) · MPRIS · tray · mini mode · PKGBUILD.

## Notes
- Needs mpv >= 0.38 for resume-at-open (falls back to the older loadfile syntax automatically).
- "Always on top" is ignored by KWin on Wayland (compositor limitation).
- Hardware decoding: `auto-safe`; zero-copy VAAPI on Wayland may need extra init params later.

## Notes on packaging and the desktop id

`tamasha` is the app id (Wayland `app_id`, `~/.config/tamasha`, `tamasha.desktop`). Desktop
portals resolve `<app id>.desktop` and only accept it when the `Exec=` binary exists on
the desktop's PATH, so a *source* run prints one harmless warning from Qt
(`App info not found for 'tamasha'`) until Tamasha is installed. Nothing in the app breaks:
Tamasha's own features do not use portal services.

Details, the AUR publishing steps and the dependency list: [packaging/README.md](packaging/README.md).

## License

GPL-3.0-or-later — see [LICENSE](LICENSE).
