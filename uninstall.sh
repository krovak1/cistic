#!/bin/bash
[ "$(id -u)" -eq 0 ] || { echo "Spusťte jako root"; exit 1; }
rm -rf /usr/share/cistic /usr/bin/cistic /usr/share/applications/cistic.desktop \
       /usr/share/icons/hicolor/scalable/apps/cistic.svg
echo "Odinstalováno."
