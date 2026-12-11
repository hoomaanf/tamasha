#!/bin/sh
# Regenerate every icon from the source artwork.
#
#   packaging/icons/source/tamasha-eye.png    original artwork (2000x2000, opaque)
#   packaging/icons/source/tamasha-master.png transparent square master (2000x2000)
#   packaging/icons/hicolor/<N>x<N>/apps/tamasha.png   what the desktop environment uses
#   tamasha/ui/app_icon.png                   what the app itself draws (window, idle screen)
#
# Needs ImageMagick. Run from anywhere:  packaging/icons/build-icons.sh
set -eu

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
src=$here/source/tamasha-eye.png
master=$here/source/tamasha-master.png

command -v magick >/dev/null 2>&1 || { echo "build-icons.sh: ImageMagick (magick) not found" >&2; exit 1; }

# drop the flat dark background, keep the artwork, centre it in a square with 14% margin
magick "$src" -alpha set -fuzz 18% -transparent "#07090f" -trim +repage \
    -resize 1720x1720 -background none -gravity center -extent 2000x2000 "$master"

for size in 16 24 32 48 64 128 256 512; do
    dir=$here/hicolor/${size}x${size}/apps
    mkdir -p "$dir"
    magick "$master" -resize "${size}x${size}" -strip "$dir/tamasha.png"
done

magick "$master" -resize 256x256 -strip "$root/tamasha/ui/app_icon.png"
echo "icons rebuilt from $src"
