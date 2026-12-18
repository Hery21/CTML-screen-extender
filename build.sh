#!/usr/bin/env bash
# Run the protocol tests, then build the armv7 app into packages/*.deb with Theos.
set -euo pipefail
cd "$(dirname "$0")"
: "${THEOS:?THEOS is not set - install Theos first}"

python3 tests/check_proto.py

make clean
make package FINALPACKAGE=1

bin=$(find .theos/obj -type f -name CTMLScreen | head -n1)
file "$bin" | grep -q 'arm' || { echo "FAIL: $bin is not an ARM binary" >&2; exit 1; }
ls -1 packages/*.deb
