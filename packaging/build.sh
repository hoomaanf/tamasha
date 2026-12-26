#!/bin/sh
# Build Tamasha into a compiled native executable with Nuitka.
#
#   packaging/build.sh                       -> ./dist/tamasha
#   packaging/build.sh --output-dir DIR      -> DIR/tamasha
#   packaging/build.sh --python PYTHON       use a specific interpreter
#
# The result is a single self-contained executable. Build requirements:
# PyQt6, python-mpv, Nuitka, a C compiler and patchelf. If Nuitka is not
# installed, it is fetched into a build virtualenv under the user cache.

set -eu

SRC=$(cd "$(dirname "$0")/.." && pwd)
APP=tamasha
OUT="$SRC/dist"
PYTHON=${PYTHON:-python3}

usage() {
    cat <<'TXT'
Usage: packaging/build.sh [options]

  --output-dir DIR   where to write the compiled 'tamasha' binary (default: ./dist)
  --python PYTHON    Python interpreter to build with (default: python3)
  -h, --help         this text

Environment:
  TAMASHA_BUILD_VENV  virtualenv used to fetch Nuitka when it is not installed
TXT
}

while [ $# -gt 0 ]; do
    case "$1" in
        -o|--output-dir) shift; OUT=${1:-} ;;
        --output-dir=*)  OUT=${1#--output-dir=} ;;
        --python)        shift; PYTHON=${1:-} ;;
        --python=*)      PYTHON=${1#--python=} ;;
        -h|--help)       usage; exit 0 ;;
        *) echo "build.sh: unknown option '$1'" >&2; usage >&2; exit 2 ;;
    esac
    shift
done

[ -n "$OUT" ] || { echo "build.sh: --output-dir needs a value" >&2; exit 2; }
[ -n "$PYTHON" ] || { echo "build.sh: --python needs a value" >&2; exit 2; }
case "$OUT" in
    /*) ;;
    *)  OUT="$(pwd)/$OUT" ;;
esac

die() { echo "build.sh: $*" >&2; exit 1; }

# --- build dependencies -------------------------------------------------
command -v "$PYTHON" >/dev/null 2>&1 || die "Python interpreter '$PYTHON' not found"
"$PYTHON" -c 'import PyQt6, mpv' >/dev/null 2>&1 \
    || die "PyQt6 and python-mpv must be importable by $PYTHON (run: ./packaging/install.sh --deps)"
if ! command -v cc >/dev/null 2>&1 && ! command -v gcc >/dev/null 2>&1 \
   && ! command -v clang >/dev/null 2>&1; then
    die "a C compiler (gcc or clang) is required to build Tamasha"
fi
command -v patchelf >/dev/null 2>&1 \
    || die "patchelf is required to build Tamasha (install it with your package manager)"

if ! "$PYTHON" -m nuitka --version >/dev/null 2>&1; then
    VENV=${TAMASHA_BUILD_VENV:-${XDG_CACHE_HOME:-${HOME:-/tmp}/.cache}/tamasha/build-venv}
    if [ ! -x "$VENV/bin/python" ]; then
        echo "build.sh: Nuitka not found, creating build virtualenv at $VENV" >&2
        "$PYTHON" -m venv --system-site-packages "$VENV" \
            || die "could not create a virtualenv (install python3-venv / python-virtualenv)"
    fi
    if ! "$VENV/bin/python" -m nuitka --version >/dev/null 2>&1; then
        echo "build.sh: installing Nuitka into $VENV" >&2
        "$VENV/bin/python" -m pip install --quiet --disable-pip-version-check --upgrade nuitka \
            || die "could not install Nuitka - install it yourself (pip install nuitka) and retry"
    fi
    PYTHON="$VENV/bin/python"
fi

# --- version (for the onefile cache path / metadata) --------------------
VERSION=$(sed -n 's/^VERSION *= *"\([0-9][0-9.]*\)".*/\1/p' "$SRC/$APP/__init__.py" | head -n 1)
[ -n "$VERSION" ] || VERSION=0.0.0

mkdir -p "$OUT"
rm -f "$OUT/$APP"

echo "build.sh: compiling $APP $VERSION with $("$PYTHON" -m nuitka --version | head -n 1) ..."
"$PYTHON" -m nuitka \
    --onefile \
    --enable-plugin=pyqt6 \
    --include-package="$APP" \
    --include-package=mpv \
    --include-data-files="$SRC/$APP/ui/app_icon.png=$APP/ui/app_icon.png" \
    --product-name=Tamasha \
    --product-version="$VERSION" \
    --file-version="$VERSION" \
    --onefile-tempdir-spec="{CACHE_DIR}/$APP/{PRODUCT}/{VERSION}" \
    --onefile-cache-mode=cached \
    --assume-yes-for-downloads \
    --remove-output \
    --output-dir="$OUT" \
    --output-filename="$APP" \
    "$SRC/run.py"

[ -x "$OUT/$APP" ] || die "build finished but $OUT/$APP was not produced"
echo "build.sh: built $OUT/$APP"
