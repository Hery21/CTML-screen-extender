#!/usr/bin/env python3
"""Checks tools/iphone_plist.py: the iPad app's Info.plist becomes a valid iPhone plist."""
import copy
import os
import plistlib
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import iphone_plist  # noqa: E402

ipad = plistlib.load(open(os.path.join(ROOT, "Resources", "Info.plist"), "rb"))
before = copy.deepcopy(ipad)
phone = iphone_plist.convert(ipad)

assert ipad == before, "convert() must not change its input"
assert phone["UIDeviceFamily"] == [1, 2]  # the same build then also runs on a modern iPad
assert phone["UIRequiredDeviceCapabilities"] == ["arm64"]
assert phone["MinimumOSVersion"] == "14.0"
assert phone["UILaunchScreen"] == {}  # without a launch screen iOS runs the app letterboxed
icons = phone["CFBundleIcons"]["CFBundlePrimaryIcon"]["CFBundleIconFiles"]
assert "Icon-60" in icons, icons
assert phone["UISupportedInterfaceOrientations"] == [
    "UIInterfaceOrientationPortrait", "UIInterfaceOrientationLandscapeLeft", "UIInterfaceOrientationLandscapeRight"]
for key in ("CFBundleExecutable", "CFBundleIdentifier", "CFBundleDisplayName", "CFBundleIcons~ipad",
            "UISupportedInterfaceOrientations~ipad"):
    assert phone[key] == ipad[key], key
print("iphone plist: ok")
