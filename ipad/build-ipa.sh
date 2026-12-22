#!/usr/bin/env bash
# Build ../dist/CTML.ipa: the iPad app, unsigned, for a jailbroken iPad with AppSync Unified.
# Needs Theos ($THEOS) with the iOS 9.3 SDK. Install it with: ideviceinstaller install ../dist/CTML.ipa
#   ./build-ipa.sh --iphone   builds ../dist/CTML-iPhone.ipa instead: 64-bit, iOS 14+, iOS 16.5 SDK.
#                             Unsigned too: sign and install it with `xtool install` (free Apple ID).
set -euo pipefail
cd "$(dirname "$0")"
: "${THEOS:?THEOS is not set - install Theos first}"

python3 tests/check_proto.py

make clean >/dev/null
if [[ ${1:-} == --iphone ]]; then
  out=CTML-iPhone.ipa
  make stage FINALPACKAGE=1 IPHONE=1
  python3 tools/iphone_plist.py .theos/_/Applications/CTMLScreen.app/Info.plist
  arch=arm64
else
  out=CTML.ipa
  make stage FINALPACKAGE=1
  arch=armv7
fi
app=.theos/_/Applications/CTMLScreen.app
file "$app/CTMLScreen" | grep -q "$arch" || { echo "FAIL: not a $arch binary" >&2; exit 1; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/Payload"
cp -r "$app" "$work/Payload/"
mkdir -p ../dist
rm -f "../dist/$out"
(cd "$work" && zip -qr "$OLDPWD/../dist/$out" Payload)
ls -l "../dist/$out"
