# Packaging

Everything needed to install Tamasha, with or without Arch.

| path | what it is |
|---|---|
| `install.sh` | distro-independent installer/uninstaller that compiles the app and installs the compiled binary |
| `build.sh` | Nuitka build script: compiles Tamasha into a single native executable (`dist/tamasha`) |
| `tamasha.desktop` | desktop entry: name, icon, mimetypes, "Open with", keywords |
| `icons/` | icon pipeline: source artwork → transparent master → hicolor sizes (see below) |
| `aur/tamasha-git/` | the **only** AUR package: clones the git repository, compiles it and packages the binary |

`aur/tamasha-git/` holds two files and nothing else, which is exactly what the AUR
wants: `PKGBUILD` (the recipe) and `.SRCINFO` (the metadata the AUR website reads;
regenerate it with `makepkg --printsrcinfo` after any PKGBUILD change — never edit it
by hand). A stable `tamasha` package can be added later the same way once there are
tagged releases; until then `-git` is the honest choice.

## Install without a package manager (any distribution)

    ./packaging/install.sh                  # compile and install into ~/.local, no root
    sudo ./packaging/install.sh --system    # compile and install into /usr
    ./packaging/install.sh --deps           # install mpv + PyQt6 + python-mpv + compiler + patchelf
    ./packaging/install.sh --dry-run        # print the plan, change nothing
    ./packaging/install.sh --uninstall      # remove an installed copy

`install.sh` runs `packaging/build.sh`, which compiles the application on the user's
machine with Nuitka into a single native executable (no `.py` files are copied to the
installed system). If Nuitka is missing it is fetched into a build virtualenv under
`~/.cache/tamasha/build-venv`; the executable is cached under
`~/.cache/tamasha/Tamasha/<version>` for fast subsequent starts. The binary is installed
as `<prefix>/bin/tamasha` together with the desktop entry and icons. It dynamically
links the system Qt6 and libmpv libraries, so those runtime packages stay installed.

`--deps` detects the distribution from `/etc/os-release` (Arch/Parch/Manjaro, Debian/Ubuntu,
Fedora/RHEL, openSUSE…) and falls back to whichever package manager exists, so derivatives
with their own ID still work. Anything the distribution does not ship (`python-mpv` on Arch,
`python3-pyqt6` on older releases) is installed with `pip --user` afterwards, and the script
finishes by verifying that `PyQt6` and `mpv` import.

`--prefix DIR` installs under DIR instead of `~/.local`/`/usr`. Settings and playback
history live in `~/.config/tamasha` and are never touched by the installer.

A user install is enough for the app menu entry, the icon and "Open with". Only a
**system install** (or `~/.local/bin` being on the *desktop's* PATH) makes desktop
portals accept the app id; otherwise Qt prints one warning at startup (see below).

## Build the AUR package

    cd packaging/aur/tamasha-git && makepkg -si

`build()` creates a temporary virtualenv, installs Nuitka there and runs `packaging/build.sh`,
so the package installs a compiled binary. `url=` and `source=` already point at
<https://github.com/hoomaanf/tamasha>. `pkgver()` derives the version from the commit count
and hash, so there is no `pkgver` to bump by hand.

## Publish to the AUR

1. One git repository per package, containing only `PKGBUILD` and `.SRCINFO`:

       git clone ssh://aur@aur.archlinux.org/tamasha-git.git
       cp packaging/aur/tamasha-git/PKGBUILD tamasha-git/
       cd tamasha-git && makepkg --printsrcinfo > .SRCINFO
       git add PKGBUILD .SRCINFO && git commit -m "initial" && git push

2. Users then install it with `yay -S tamasha-git` (it `provides=('tamasha')`, so other
   packages can depend on `tamasha`).

## Icon

    packaging/icons/source/tamasha-eye.png        original artwork (2000x2000, opaque)
    packaging/icons/source/tamasha-master.png     transparent square master
    packaging/icons/hicolor/NxN/apps/tamasha.png  sizes installed for the desktop
    tamasha/ui/app_icon.png                       what the app draws (window, idle screen)

`packaging/icons/build-icons.sh` rebuilds all of it from the source artwork (needs
ImageMagick): it keys out the flat dark background, centres the artwork in a square with
a 14% margin and exports 16…512 px. The installer and the package install the hicolor
set, so panels, the app menu and "Open with" pick the right size; the app itself always
loads `tamasha/ui/app_icon.png` and falls back to a drawn placeholder when it is absent.

## Dependencies

    mpv              (ships libmpv; every distribution)
    PyQt6            (python-pyqt6 / python3-pyqt6 / python3-PyQt6)
    python-mpv       (AUR on Arch; python3-mpv on Debian/Fedora; pip everywhere else)

Optional: `breeze`/`breeze-icons` (native look on Plasma), `papirus-icon-theme`,
`yt-dlp` (URLs), `ffmpeg`, `uchardet` (automatic legacy subtitle encoding detection when mpv
is built with it). Subtitles are rendered by libass with HarfBuzz/FriBidi, so Persian/Arabic
shaping and RTL ordering work with any Persian-capable font; pick one in Preferences → Subtitles.

## Portal warning

Running from the source tree prints

    qt.qpa.services: Failed to register with host portal ... "App info not found for 'tamasha'"

Qt asks `org.freedesktop.portal.Registry` to associate the window with the app id
`tamasha`; the portal resolves `<app id>.desktop` through GLib, which only accepts the
entry when the `Exec` binary exists on the desktop's PATH. `tamasha` is not installed
yet, so the lookup fails. It is harmless (Tamasha's own features do not use portal
services) and disappears as soon as `tamasha` is on PATH with `tamasha.desktop`
installed - i.e. after the system install or the AUR package.