#!/usr/bin/env bash
# Build dist/CTML-Ubuntu.deb: the CTML host for Ubuntu (GNOME on Wayland).
# Needs dpkg-deb and python3-pil. Run from anywhere; the tests run first.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
VERSION=0.1.0
PKG=build/deb
DEPENDS="python3, usbmuxd, python3-pil, python3-gi, python3-pystray, gir1.2-gtk-3.0, gir1.2-gstreamer-1.0, gir1.2-gst-plugins-base-1.0, gstreamer1.0-pipewire, gir1.2-ayatanaappindicator3-0.1"

python3 -m unittest >/dev/null 2>&1 || { echo "tests failed, no package built" >&2; exit 1; }

rm -rf "$PKG"
lib="$PKG/usr/lib/ctml"
install -d "$lib/vendor/hashi/python" "$PKG/usr/bin" "$PKG/usr/share/applications" \
  "$PKG/usr/share/icons/hicolor/256x256/apps" "$PKG/DEBIAN"
install -m 644 m0_host.py linux_screens.py linux_flicker.py sessions.py screens.py layouts.py \
  pointer_input.py app_icon.py xdisplay_tray.pyw CTML-icon.webp "$lib/"
install -m 644 vendor/hashi/python/*.py "$lib/vendor/hashi/python/"
install -m 644 vendor/hashi/LICENSE* "$lib/vendor/hashi/"
python3 -c "import app_icon; app_icon.draw('connected', 256).save('$PKG/usr/share/icons/hicolor/256x256/apps/ctml.png')"
printf '#!/bin/sh\nexec python3 /usr/lib/ctml/xdisplay_tray.pyw "$@"\n' > "$PKG/usr/bin/ctml"
chmod 755 "$PKG/usr/bin/ctml"
cat > "$PKG/usr/share/applications/ctml.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=CTML
Comment=Extend this laptop onto an iPad over USB
Exec=ctml
Icon=ctml
Terminal=false
Categories=Utility;
DESKTOP
cat > "$PKG/DEBIAN/control" <<CONTROL
Package: ctml
Version: $VERSION
Architecture: all
Maintainer: Hery Ciaputra <22.hery86@gmail.com>
Depends: $DEPENDS
Section: utils
Priority: optional
Description: Use an iPad as an extra screen over USB
 CTML adds a virtual monitor to GNOME (Wayland) and streams it to the CTML app on an iPad.
CONTROL

mkdir -p dist
dpkg-deb --build --root-owner-group "$PKG" dist/CTML-Ubuntu.deb >/dev/null
ls -l dist/CTML-Ubuntu.deb
