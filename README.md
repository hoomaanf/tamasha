# Tamasha — a PotPlayer-style player for Linux (PyQt6 + libmpv)

Source: <https://github.com/hoomaanf/tamasha> · License: GPL-3.0-or-later

A desktop media player that renders through libmpv inside its own OpenGL widget (so it works on
Wayland and X11), with a PotPlayer-like hotkey set, a real playlist, a ten-band equalizer, GLSL
shaders, audio visualizations, Persian/RTL subtitle styling and per-file bookmarks.
Needs **mpv** (with libmpv), **PyQt6** and **python-mpv**.

## Install

### Arch (AUR)

    yay -S tamasha-git                          # from the AUR
    cd packaging/aur/tamasha-git && makepkg -si # or build it locally right now

### Any distribution, from this source tree

    ./packaging/install.sh --deps          # fetch mpv + PyQt6 + python-mpv + compiler + patchelf
    ./packaging/install.sh                 # compile with Nuitka, install into ~/.local, no root
    sudo ./packaging/install.sh --system   # compile and install into /usr (also registers the app id)
    ./packaging/install.sh --dry-run       # print the plan, change nothing
    ./packaging/install.sh --uninstall     # remove an installed copy

`install.sh` compiles Tamasha on the machine with Nuitka (`packaging/build.sh`, fetching Nuitka
into a build virtualenv if it is missing) and installs the resulting native executable, not a
copy of the Python sources. The binary goes to `<prefix>/bin/tamasha`, the desktop entry to
`<prefix>/share/applications` and the icons to `share/icons/hicolor/<size>/apps`. `--deps` knows
Arch/Parch/Manjaro, Debian/Ubuntu, Fedora/RHEL and openSUSE (and falls back to the package
manager it finds). `--prefix DIR` installs under another prefix (handy for testing).
Settings stay in `~/.config/tamasha` and are never touched by the installer.

### Without installing

    python run.py [file|folder|url ...]

Once installed, run `tamasha`. The installer/package put the compiled binary in
`<prefix>/bin/tamasha`, the desktop entry in `<prefix>/share/applications` and the icons in
`share/icons/hicolor/<size>/apps`.

> A user install puts the launcher in `~/.local/bin`. If that directory is not on your shell's PATH,
> `tamasha` in a terminal will not be found (the desktop entry points at the installed launcher itself);
> either call `~/.local/bin/tamasha` or add the directory to PATH.

## Update

    # AUR
    yay -Syu                                  # rebuilds tamasha-git

    # from this source tree
    git pull && ./packaging/install.sh                   # user install (recompiles with Nuitka)
    git pull && sudo ./packaging/install.sh --system     # system install

**Quit the running player first.** Tamasha is single-instance: a second launch hands its files over
to the copy that is already running (which would still be the old code). If a launch seems to do
nothing, that is what happened - look for a running `tamasha`, or start with `--new-instance`.

## Architecture (the pillars)

    tamasha/core/actions.py      ActionRegistry: every feature = an action id ("playback.toggle_pause").
                                 Menus, buttons, hotkeys and mouse gestures all refer to ids only.
    tamasha/core/player.py       The ONLY place that talks to libmpv. Exposes Qt signals + helpers.
    tamasha/core/session.py      open / next / prev / resume / autoplay-next (player + playlist + history).
    tamasha/core/playlist_io.py  M3U/M3U8 and XSPF playlist reader/writer.
    tamasha/core/settings.py     ~/.config/tamasha/settings.json (hotkeys, mouse bindings, raw mpv_options)
    tamasha/core/inhibit.py      keeps the screen on / the machine awake while playing (D-Bus)
    tamasha/core/eq.py           the equalizer's state and the mpv audio filter chain it produces
    tamasha/core/visualizer.py   the FFmpeg filter graphs shown for audio-only files
    tamasha/core/bookmarks.py    named positions per file (~/.config/tamasha/bookmarks.json)
    tamasha/core/durations.py    reads media lengths in the background, cached on disk (playlist)
    tamasha/ui/gl_video.py       libmpv render API inside QOpenGLWidget -> works on Wayland and X11
    tamasha/ui/menus.py          Context-menu layout is DATA (DEFAULT_LAYOUT); dynamic submenus via ctx.dynamic_menus
    tamasha/ui/theme.py          Skins = QSS files; put yours in ~/.config/tamasha/skins/<name>.qss
    tamasha/shaders/*.hook       the bundled GLSL shaders
    tamasha/features/*.py        One file per feature group. Each defines register(ctx).

## Adding a feature (this is how you "grow wings")

Create `tamasha/features/myfeature.py` (or `~/.config/tamasha/plugins/myfeature.py`) and add its
module name to `BUILTIN` in `tamasha/features/__init__.py` for built-in features so compiled
builds include it (user plugins need no registration):

    def register(ctx):
        P = ctx.player
        ctx.actions.add("view.my_thing", "My thing", lambda: P.osd("hello"), "Ctrl+M")
        ctx.menu_layout.append("view.my_thing")      # show it in the right-click menu

Hotkeys can be overridden in settings.json: `"hotkeys": {"playback.stop": "Ctrl+S"}`.
Mouse gestures: `"mouse": {"double_click": "view.fullscreen", ...}`.
Raw mpv options: `"mpv_options": {"sub-codepage": "cp1256", "scale": "ewa_lanczossharp"}`.

## Features

### Playback
Open file/folder/URL, drag & drop (Shift = append; .srt/.ass drops load as subtitles), resume where
you stopped, speed control, frame stepping, A-B repeat, go-to-time, chapters, audio/subtitle track
menus with delays, a second simultaneous subtitle track, single instance, fullscreen with
auto-hide, always-on-top (X11), screenshot.

### Playlist
Each row shows its length on the right; long names are elided (the full name is the tooltip) and the
list never scrolls sideways. The line under the list is the playlist's total - or the selection's
total when several rows are picked. Durations are read by a hidden mpv in the background and cached
in `~/.config/tamasha/durations.json`; double-click that line (or Playlist menu → "Recalculate the
total time") to read them again. Files dragged onto the list are added (appended, or inserted where
they were dropped; playback starts if nothing was playing), rows can be dragged, moved with
Ctrl+Up / Ctrl+Down, or via the right-click menu.

The filter box above the list narrows it by name or path (`Ctrl+F`). Playlists can be opened and
saved as **M3U**, **M3U8** or **XSPF**; files, folders and URLs can be added without clearing the
current list. The right-click menu has Play, Play next, Remove, Move up/down, Reveal in folder,
Copy path, Add files/folder/URL, Open/Save playlist, Sort by name/path, Recalculate the total time,
Undo and Clear. The playlist is remembered between sessions in `~/.config/tamasha/playlist.m3u8`
(disable in Preferences → General). Repeat / shuffle live on Ctrl+R / Ctrl+H.

### Subtitles
Preferences → Subtitles has the full style page: font (any system font), size, bold/italic, text /
outline / background colours, outline size, shadow, blur, border style, vertical position,
horizontal and vertical alignment, margins, auto-load mode, text encoding (`auto`, `cp1256`,
`utf-8`, …) and ASS/SSA override. It includes a live preview, a **Persian / RTL preset** and a
reset-to-defaults button. Subtitles are rendered by libass with HarfBuzz/FriBidi, so Persian/Arabic
letter shaping and RTL ordering work with a Persian-capable font. Subtitles menu handles track
selection, delay, scaling, position and loading external subtitle files.

### Seek bar
Hover thumbnails (a second hidden mpv, cached in 5 s steps), chapter marks, bookmark marks, the A-B
region highlighted, chapter title in the tooltip. Configure in Preferences → Seek bar.

### Audio
Volume up to 200%, mute, audio delay, track selection, and a **ten-band equalizer** (31 Hz … 16 kHz,
±12 dB) with a preamp and the classic presets (Rock, Jazz, Dance, Full Bass, …). Audio → "Equalizer"
toggles it, "Equalizer…" (Ctrl+Shift+E) opens the sliders. It is applied through mpv's `af`, on top
of any `af` set in Preferences → Advanced, and stored in `"audio": {"eq": {...}}`.

### Audio visualization / cover art
An audio file never leaves a black rectangle. If it has embedded cover art (or a same-named image
next to it, mpv's `cover-art-auto`) that is shown; otherwise the audio is fed through an FFmpeg
visualizer: Video → Visualization → **Bars / Waves / Scope / Off**. The filter graph splits the
audio (one branch to the sound card, one to the screen) and mpv applies `--af` after the split, so
the equalizer keeps working. Stored in `"video": {"visualizer": "bars"}`.

### Video
GLSL **shaders**: Video → Shaders is a multi-select list of the bundled `sharpen` and `denoise` plus
every `.hook`/`.glsl` file in `~/.config/tamasha/shaders` (Anime4K, FSRCNNX, …; "Reload list" picks
new files up). Aspect ratio, rotate, flip, zoom and colour controls are in the same menu; hardware
decoding is set in Preferences → Video.

### Power
While something is playing, Tamasha asks the session not to blank or lock the screen and not to act
on being idle (`org.freedesktop.ScreenSaver` / `org.gnome.SessionManager` plus logind `idle`, over
D-Bus). Pausing hands the screen back, and a suspend or shutdown you ask for still works. mpv's own
`--stop-screensaver` cannot do this here: it needs a video output that owns a window, and Tamasha
renders through libmpv inside its own GL widget. Toggle it in Preferences → Playback, from the
Playback menu, or with `"playback": {"keep_awake": false}`.

### Bookmarks
Ctrl+B marks the current position (named after its time; rename it later), Ctrl+Alt+←/→ jump between
bookmarks, Ctrl+Shift+B opens the manager (jump, rename, delete, add). Playback → Bookmarks lists
them, each one is a golden tick under the seek bar, and they live per file in
`~/.config/tamasha/bookmarks.json`.

### Window & look
Start it with no arguments and it is an empty player: an idle screen with the logo, a drop hint and
Open buttons. By default Tamasha follows the desktop - the Qt widget style it gives us (Breeze on
KDE), the desktop palette (dark/light comes from KDE/GNOME itself) and the desktop icon theme. A
specific widget style can be picked in Preferences; turning "follow the desktop" off switches to
Tamasha's own Fusion-based skins (`dark`, `light`, or a custom
`~/.config/tamasha/skins/<name>.qss`). Dark/light detection order: Qt (XDG portal / platform theme)
→ `kdeglobals` (KDE) → GTK 3/4 `settings.ini` or `$GTK_THEME` → palette luminance.

## Hotkeys (defaults)

Every action above can be rebound in Preferences → Hotkeys (F5) or in `"hotkeys"` in settings.json.

| Action | Keys | Action | Keys |
|---|---|---|---|
| Play / pause | Space | Fullscreen | Enter |
| Stop | S | Exit fullscreen | Esc |
| Previous / next | PgUp / PgDown | Always on top | Ctrl+T |
| Seek 5 s | ← / → | Screenshot | Ctrl+E |
| Seek 30 s | Ctrl+← / Ctrl+→ | Preferences | F5 |
| Seek 60 s | Shift+← / Shift+→ | Exit | Ctrl+Q |
| Go to time | Ctrl+G | Open file / folder / URL | Ctrl+O / Ctrl+Shift+O / Ctrl+U |
| Next / previous frame | F / D | Volume up / down / mute | ↑ / ↓ / M |
| Faster / slower / normal | C / X / Z | Audio delay -/+ | Ctrl+Shift+← / → |
| A-B repeat | Ctrl+L | Subtitle delay -/+ | Alt+← / Alt+→ |
| Show playlist | F6 | Show subtitles / load | V / Alt+O |
| Repeat / shuffle | Ctrl+R / Ctrl+H | Equalizer window | Ctrl+Shift+E |
| Add bookmark | Ctrl+B | Next / previous bookmark | Ctrl+Alt+→ / ← |
| Bookmark manager | Ctrl+Shift+B | Move playlist row | Ctrl+↑ / Ctrl+↓ |
| Filter playlist | Ctrl+F | Undo playlist change | Ctrl+Z (playlist focused) |

## Settings

Everything lives in `~/.config/tamasha/`:

    settings.json    every preference (the defaults below), hotkey/mouse overrides, raw mpv options
    history.json     resume positions and "Continue watching"
    bookmarks.json   per-file bookmarks
    durations.json   cached media lengths for the playlist
    playlist.m3u8    the playlist remembered between sessions
    shaders/         your .hook / .glsl files (Video → Shaders)
    skins/           <name>.qss skins
    plugins/         <name>.py feature modules (same API as tamasha/features/)

`settings.json` is merged over these defaults, so a hand-written file only needs the keys you change:

    general    single_instance, last_dir
    ui         skin ("dark"/"light"), follow_system, style ("auto"), system_icons, playlist_visible
    window     width, height, maximized, always_on_top
    playback   resume, autoplay_next, keep_awake, repeat ("off"/"all"/"one"), shuffle,
               seek_small, seek_medium, seek_large, speed_step
    video      hwdec ("auto-safe"), shaders ([]), visualizer ("bars"/"waves"/"scope"/"off")
    playlist   auto_duration, autosave
    subtitles  font, font_size, bold, italic, color, outline_color, back_color, outline_size,
               shadow_offset, blur, border_style, line_spacing, position, align_x, align_y,
               margin_x, margin_y, auto, codepage, ass_override
    audio      volume, volume_max, volume_step, mute, eq {enabled, preset, preamp, bands[10]}
    seekbar    preview, preview_width, preview_delay_ms, chapter_marks, bookmark_marks, ab_region
    hotkeys    {"action.id": "Ctrl+X"} (or a list of keys)
    mouse      click, double_click, middle_click, wheel_up, wheel_down -> action ids
    mpv_options  raw mpv options, e.g. {"sub-codepage": "cp1256"}

## Roadmap (next stages)

clip cutting · online subtitle search · skins & translations (Persian RTL) · MPRIS · tray ·
mini mode · ready-made packages (Flatpak/AppImage/deb/rpm) · stable tagged releases.

## Notes

- Needs mpv >= 0.38 for resume-at-open (falls back to the older loadfile syntax automatically).
- "Always on top" is ignored by KWin on Wayland (compositor limitation).
- Hardware decoding: `auto-safe`; zero-copy VAAPI on Wayland may need extra init params later.
- Cover art is enabled explicitly: python-mpv switches mpv's `audio-display` off on every instance.
- The playlist's durations are read by a hidden mpv instance; on a very large folder the first pass
  over it takes a while (one file at a time), after that the cache makes it instant.

## Notes on packaging and the desktop id

`tamasha` is the app id (Wayland `app_id`, `~/.config/tamasha`, `tamasha.desktop`). Desktop portals
resolve `<app id>.desktop` and only accept it when the `Exec=` binary exists on the desktop's PATH,
so a *source* run prints one harmless warning from Qt (`App info not found for 'tamasha'`) until
Tamasha is installed. Nothing in the app breaks: Tamasha's own features do not use portal services.

Details, the AUR publishing steps and the dependency list: [packaging/README.md](packaging/README.md).

## License

GPL-3.0-or-later — see [LICENSE](LICENSE).
