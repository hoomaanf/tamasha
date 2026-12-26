#!/bin/sh
# Tamasha installer / uninstaller for any Linux distribution.
#
#   ./packaging/install.sh                  user install   (~/.local, no root)
#   sudo ./packaging/install.sh --system    system install (/usr)
#   ./packaging/install.sh --deps           install the build + runtime dependencies
#   ./packaging/install.sh --dry-run        show what would be done, change nothing
#   ./packaging/install.sh --uninstall      remove a user install
#   ./packaging/install.sh --prefix DIR     install under DIR (packaging/tests)
#
# It compiles the application into a native executable on this machine with
# Nuitka (see packaging/build.sh), then installs that binary, the desktop entry,
# the icons, the licence and the README, and refreshes the desktop/icon caches.
# Everything comes from this source tree, so it works the same on Arch, Debian,
# Fedora, openSUSE... (Arch users can also build packaging/aur/tamasha-git/PKGBUILD.)

set -eu

MODE=user
PREFIX=""
ACTION=install
DRY=0
os_release=${TAMASHA_OS_RELEASE:-/etc/os-release}   # overridable, e.g. when packaging a chroot

usage() {
    cat <<'TXT'
Usage: packaging/install.sh [options]

  --user            install into ~/.local (default, no root needed)
  --system          install into /usr (run with sudo)
  --prefix DIR      install into DIR instead of ~/.local or /usr
  --deps            install the build and runtime dependencies (mpv, PyQt6, python-mpv, compiler, patchelf)
  --dry-run         print the plan (paths + dependency command) and exit
  --uninstall       remove an installed copy (settings are kept)
  -h, --help        this text
TXT
}

while [ $# -gt 0 ]; do
    case "$1" in
        --user)      MODE=user ;;
        --system)    MODE=system ;;
        --prefix)    shift; PREFIX=${1:-} ;;
        --prefix=*)  PREFIX=${1#--prefix=} ;;
        --deps)      ACTION=deps ;;
        --dry-run)   DRY=1 ;;
        --uninstall|--remove) ACTION=uninstall ;;
        -h|--help)   usage; exit 0 ;;
        *)           echo "install.sh: unknown option '$1'" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

SRC=$(cd "$(dirname "$0")/.." && pwd)
APP=tamasha

if [ -n "$PREFIX" ]; then
    BIN=$PREFIX/bin
    LIB=$PREFIX/lib/$APP
    APPS=$PREFIX/share/applications
    ICONS=$PREFIX/share/icons/hicolor
    LIC=$PREFIX/share/licenses/$APP
    DOCS=$PREFIX/share/doc/$APP
elif [ "$MODE" = system ]; then
    BIN=/usr/bin
    LIB=/usr/lib/$APP
    APPS=/usr/share/applications
    ICONS=/usr/share/icons/hicolor
    LIC=/usr/share/licenses/$APP
    DOCS=/usr/share/doc/$APP
else
    BIN=$HOME/.local/bin
    LIB=$HOME/.local/lib/$APP
    APPS=$HOME/.local/share/applications
    ICONS=$HOME/.local/share/icons/hicolor
    LIC=$HOME/.local/share/licenses/$APP
    DOCS=$HOME/.local/share/doc/$APP
fi
ICONTHEME=$ICONS

if [ "$MODE" = system ] && [ -z "$PREFIX" ] && [ "$(id -u)" -ne 0 ]; then
    echo "install.sh: a system install needs root:  sudo $0 --system" >&2
    exit 1
fi

# ----------------------------------------------------------------------
# distributions
# ----------------------------------------------------------------------
distro_family() {
    id=""
    like=""
    if [ -r "$os_release" ]; then
        id=$(sed -n 's/^ID=//p' "$os_release" | tr -d '"' | head -1)
        like=$(sed -n 's/^ID_LIKE=//p' "$os_release" | tr -d '"' | head -1)
    fi
    # shellcheck disable=SC2086  # intentional word splitting
    for word in $id $like; do
        case "$word" in
            arch|parch|manjaro|endeavouros|garuda|artix|arcolinux|cachyos) echo arch; return ;;
            debian|ubuntu|linuxmint|pop|elementary|kali|zorin)  echo debian; return ;;
            fedora|rhel|centos|rocky|almalinux|nobara)          echo fedora; return ;;
            opensuse*|suse|sles)                                echo suse;   return ;;
        esac
    done
    # derivatives often use their own ID without ID_LIKE: fall back on the package manager
    if command -v pacman >/dev/null 2>&1;   then echo arch
    elif command -v apt-get >/dev/null 2>&1; then echo debian
    elif command -v dnf >/dev/null 2>&1;    then echo fedora
    elif command -v zypper >/dev/null 2>&1; then echo suse
    else echo unknown; fi
}

deps_plan() {
    case "$(distro_family)" in
        arch)
            echo "pacman -S --needed mpv python-pyqt6 gcc patchelf"
            echo "python-mpv is AUR-only here: yay -S python-mpv   (or: python3 -m pip install --user python-mpv)"
            echo "Nuitka is fetched into a build virtualenv by packaging/build.sh"
            ;;
        debian) echo "sudo apt-get install mpv python3-pyqt6 python3-mpv gcc python3-dev patchelf python3-venv" ;;
        fedora) echo "sudo dnf install mpv python3-pyqt6 python3-mpv gcc python3-devel patchelf" ;;
        suse)   echo "sudo zypper install mpv python3-PyQt6 python3-mpv gcc python3-devel patchelf" ;;
        *)
            echo "unknown distribution: install mpv (with libmpv), a C compiler, patchelf, python3-venv"
            echo "and the Python modules:  python3 -m pip install --user PyQt6 python-mpv"
            ;;
    esac
}

run_root() {
    if [ "$(id -u)" -eq 0 ]; then "$@"; else sudo "$@"; fi
}

pip_user() {
    if python3 -m pip install --user --upgrade "$@" ; then
        return 0
    fi
    echo "install.sh: could not install $* with pip - please install it with your package manager" >&2
    return 0
}

install_deps() {
    case "$(distro_family)" in
        arch)
            run_root pacman -S --needed --noconfirm mpv python-pyqt6 gcc patchelf
            if ! python3 -c 'import mpv' >/dev/null 2>&1; then
                if command -v yay >/dev/null 2>&1; then yay -S --needed --noconfirm python-mpv
                elif command -v paru >/dev/null 2>&1; then paru -S --needed --noconfirm python-mpv
                else pip_user python-mpv; fi
            fi
            ;;
        debian)
            run_root apt-get update
            run_root apt-get install -y mpv python3-pyqt6 python3-mpv gcc python3-dev patchelf python3-venv
            ;;
        fedora) run_root dnf install -y mpv python3-pyqt6 python3-mpv gcc python3-devel patchelf ;;
        suse)   run_root zypper --non-interactive install mpv python3-PyQt6 python3-mpv gcc python3-devel patchelf ;;
        *)      echo "install.sh: unknown distribution, trying pip for the python modules" ;;
    esac
    # whatever the package manager did not provide (old distro, no python-mpv package…)
    python3 -c 'import PyQt6' >/dev/null 2>&1 || pip_user PyQt6
    python3 -c 'import mpv' >/dev/null 2>&1 || pip_user python-mpv
    echo
    if python3 -c 'import PyQt6, mpv' >/dev/null 2>&1; then
        echo "dependencies look complete (mpv, PyQt6, python-mpv, build tools)"
    else
        echo "install.sh: some python modules are still missing - see the messages above" >&2
    fi
}

missing_modules() {
    for module in PyQt6 mpv; do
        python3 -c "import $module" >/dev/null 2>&1 || printf '%s ' "$module"
    done
}

refresh_caches() {
    command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" >/dev/null 2>&1 || true
    command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t -f "$ICONTHEME" >/dev/null 2>&1 || true
    command -v kbuildsycoca6 >/dev/null 2>&1 && kbuildsycoca6 --noincremental >/dev/null 2>&1 || true
    return 0
}

if [ "$DRY" = 1 ]; then
    echo "dry run (nothing will be changed)"
    echo "  distribution family: $(distro_family)"
    echo "  action:              $ACTION"$([ -n "$PREFIX" ] && echo " into $PREFIX")
    echo "  build:               Nuitka compiles a native binary (packaging/build.sh)"
    echo "  binary:              $BIN/$APP"
    echo "  desktop entry:       $APPS/$APP.desktop"
    echo "  icons:               $ICONS/<size>/apps/$APP.png"
    echo "  dependencies:"
    deps_plan | sed 's/^/    /'
    exit 0
fi

case "$ACTION" in
    deps)
        install_deps
        ;;
    install)
        missing=$(missing_modules)
        if [ -n "$missing" ] && [ -z "$PREFIX" ]; then
            echo "install.sh: warning - missing python modules: $missing" >&2
            echo "            run:  $0 --deps" >&2
            deps_plan | sed 's/^/            /' >&2
        fi

        BUILD_DIR=$(mktemp -d "${TMPDIR:-/tmp}/tamasha-build.XXXXXX")
        trap 'rm -rf "$BUILD_DIR"' EXIT HUP INT TERM
        echo "Compiling Tamasha (this may take a few minutes) ..."
        "$SRC/packaging/build.sh" --output-dir "$BUILD_DIR"
        BUILT=$BUILD_DIR/$APP
        [ -x "$BUILT" ] || { echo "install.sh: build did not produce $BUILT" >&2; exit 1; }

        install -d "$BIN" "$APPS" "$ICONS" "$LIC" "$DOCS"
        rm -rf "$LIB"          # remove a pre-compile (pure Python) install
        install -m 755 "$BUILT" "$BIN/$APP"
        install -m 644 "$SRC/packaging/$APP.desktop" "$APPS/$APP.desktop"
        if [ -n "$PREFIX" ] || [ "$MODE" = user ]; then
            # "Exec=tamasha" resolves through PATH, which can easily be a *different* copy
            # (e.g. an older /usr install): point the entry at the launcher we just wrote.
            sed -i -e "s|^Exec=$APP |Exec=$BIN/$APP |" -e "s|^TryExec=$APP$|TryExec=$BIN/$APP|" \
                "$APPS/$APP.desktop"
        fi
        for icon in "$SRC/packaging/icons/hicolor"/*/apps/"$APP".png; do
            size=$(basename "$(dirname "$(dirname "$icon")")")   # e.g. 256x256
            install -Dm 644 "$icon" "$ICONS/$size/apps/$APP.png"
        done
        install -m 644 "$SRC/LICENSE" "$LIC/LICENSE"
        install -m 644 "$SRC/README.md" "$DOCS/README.md"
        refresh_caches

        echo "Tamasha installed (compiled binary):"
        echo "  binary     $BIN/$APP"
        echo "  desktop    $APPS/$APP.desktop"
        echo "  icons      $ICONS/{16x16,...,512x512}/apps/$APP.png"
        echo
        echo "Run it with:  $APP"
        if [ -z "$PREFIX" ] && [ "$MODE" = user ]; then
            case ":$PATH:" in
                *":$BIN:"*) ;;
                *) echo "note: $BIN is not in your PATH - add it, or call the launcher by full path." ;;
            esac
            echo "note: desktop portals only accept the app id when 'tamasha' is on the"
            echo "      desktop's PATH; a '--system' install handles that automatically."
        fi
        echo "note: the binary links against the system Qt6/libmpv libraries installed by --deps."
        ;;
    uninstall)
        rm -f "$BIN/$APP" "$APPS/$APP.desktop" "$LIC/LICENSE" "$DOCS/README.md"
        rm -f "$ICONS"/*/apps/"$APP".png
        rm -rf "$LIB"
        rm -rf "${XDG_CACHE_HOME:-$HOME/.cache}/$APP"
        rmdir "$LIC" "$DOCS" "$ICONS" "$ICONTHEME" 2>/dev/null || true
        refresh_caches
        echo "Tamasha removed from $BIN, $APPS, $ICONS."
        echo "Your settings and playback history are kept in \$HOME/.config/$APP."
        ;;
esac