#!/usr/bin/env python3
"""Turn the iPad app's Info.plist into one for an arm64 iPhone build: python3 iphone_plist.py <Info.plist>."""
import copy
import plistlib
import sys


def convert(ipad: dict) -> dict:
    plist = copy.deepcopy(ipad)
    plist["UIDeviceFamily"] = [1, 2]
    plist["UIRequiredDeviceCapabilities"] = ["arm64"]
    plist["MinimumOSVersion"] = "14.0"  # the oldest that has UILaunchScreen
    plist["UILaunchScreen"] = {}  # no launch screen means iOS letterboxes the app
    plist["UISupportedInterfaceOrientations"] = [
        "UIInterfaceOrientationPortrait", "UIInterfaceOrientationLandscapeLeft",
        "UIInterfaceOrientationLandscapeRight"]
    plist["CFBundleIcons"] = {"CFBundlePrimaryIcon": {"CFBundleIconFiles": ["Icon-60"]}}
    return plist


if __name__ == "__main__":
    path = sys.argv[1]
    with open(path, "rb") as f:
        converted = convert(plistlib.load(f))
    with open(path, "wb") as f:
        plistlib.dump(converted, f)
