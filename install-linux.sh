#!/usr/bin/env bash
# Install CTML for the current user on Ubuntu (GNOME, Wayland): packages, tests, app-menu entry.
#   ./install-linux.sh               install (asks for sudo only if packages are missing)
#   ./install-linux.sh --autostart   also start CTML when you log in
#   ./install-linux.sh --uninstall   remove the menu entry and autostart (packages stay)
# Safe to re-run. Keep this folder where it is: the menu entry points into it.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
ICONS="${XDG_DATA_HOME:-$HOME/.local/share}/icons/hicolor/256x256/apps"
AUTOSTART="${XDG_CONFIG_HOME:-$HOME/.config}/autostart"
PACKAGES=(usbmuxd python3-pil python3-gi python3-pystray gir1.2-gtk-3.0 gir1.2-gstreamer-1.0
          gir1.2-gst-plugins-base-1.0 gstreamer1.0-pipewire gir1.2-ayatanaappindicator3-0.1)

if [[ ${1:-} == --uninstall ]]; then
  rm -f "$APPS/ctml.desktop" "$AUTOSTART/ctml.desktop" "$ICONS/ctml.png"
  echo "CTML menu entry and autostart removed. Delete this folder to finish."
  exit 0
fi

[[ $EUID -ne 0 ]] || { echo "Run as your own user, not root: it installs for you."; exit 1; }
command -v apt-get >/dev/null || { echo "This installer is for Ubuntu (apt)."; exit 1; }
[[ ${XDG_SESSION_TYPE:-} == wayland ]] || echo "Warning: this is not a Wayland session; CTML needs GNOME on Wayland."

missing=()
for p in "${PACKAGES[@]}"; do dpkg -s "$p" >/dev/null 2>&1 || missing+=("$p"); done
if (( ${#missing[@]} )); then
  echo "Installing: ${missing[*]}"
  sudo apt-get install -y "${missing[@]}"
fi

if [[ ! -f "$HERE/vendor/hashi/python/hashi_stream.py" ]]; then
  git -C "$HERE" submodule update --init --recursive
fi

echo "Running the tests..."
if ! out=$(cd "$HERE" && python3 -m unittest 2>&1); then
  echo "$out" | tail -20
  echo "The tests failed, so nothing was installed."; exit 1
fi
echo "$out" | grep -E "^(Ran|OK)"

mkdir -p "$APPS" "$ICONS"
(cd "$HERE" && python3 -c "import app_icon; app_icon.draw('connected', 256).save('$ICONS/ctml.png')")
cat > "$APPS/ctml.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=CTML
Comment=Extend this laptop onto an iPhone or iPad over USB
Exec=python3 "$HERE/xdisplay_tray.pyw"
Path=$HERE
Icon=ctml
Terminal=false
Categories=Utility;
DESKTOP
desktop-file-validate "$APPS/ctml.desktop" 2>/dev/null || true

if [[ ${1:-} == --autostart ]]; then
  mkdir -p "$AUTOSTART"
  cp "$APPS/ctml.desktop" "$AUTOSTART/ctml.desktop"
  echo "CTML will start when you log in."
fi
echo "Done. Start CTML from the app menu, then open XDisplay on the device and plug it in."
