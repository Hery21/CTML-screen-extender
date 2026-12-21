#!/usr/bin/env bash
# Build ../dist/CTML.ipa: the iPad app, unsigned, for a jailbroken iPad with AppSync Unified.
# Needs Theos ($THEOS) with the iOS 9.3 SDK. Install it with: ideviceinstaller install ../dist/CTML.ipa
set -euo pipefail
cd "$(dirname "$0")"
: "${THEOS:?THEOS is not set - install Theos first}"

python3 tests/check_proto.py

make clean >/dev/null
make stage FINALPACKAGE=1
app=.theos/_/Applications/CTMLScreen.app
file "$app/CTMLScreen" | grep -q 'arm' || { echo "FAIL: not an ARM binary" >&2; exit 1; }

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/Payload"
cp -r "$app" "$work/Payload/"
mkdir -p ../dist
rm -f ../dist/CTML.ipa
(cd "$work" && zip -qr "$OLDPWD/../dist/CTML.ipa" Payload)
ls -l ../dist/CTML.ipa
