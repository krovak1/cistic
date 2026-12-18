#!/bin/bash
# Nainstaluje soubory Čističe do DESTDIR (používají ho DEB, RPM i install.sh)
set -e
SRC="$(cd "$(dirname "$0")/.." && pwd)"
D="${1:-}"
install -d "$D/usr/share/cistic" "$D/usr/bin"
cp -r "$SRC/cistic_app" "$D/usr/share/cistic/"
find "$D/usr/share/cistic" -name "__pycache__" -type d -prune -exec rm -rf {} +
install -m 0755 "$SRC/cistic.py" "$D/usr/share/cistic/cistic.py"
install -m 0755 "$SRC/data/cistic.sh" "$D/usr/bin/cistic"
install -Dm 0644 "$SRC/data/cistic.desktop" "$D/usr/share/applications/cistic.desktop"
install -Dm 0644 "$SRC/data/cistic.svg" "$D/usr/share/icons/hicolor/scalable/apps/cistic.svg"
install -Dm 0644 "$SRC/data/cistic.svg" "$D/usr/share/pixmaps/cistic.svg"
