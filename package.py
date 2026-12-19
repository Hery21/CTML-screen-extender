"""Build dist/CTML.zip to copy to another PC. Only listed files go in."""

import glob
import os
import zipfile

os.chdir(os.path.dirname(os.path.abspath(__file__)))
PATTERNS = [
    "README.md", "requirements.txt", "setup.ps1", "make-shortcuts.ps1",
    "m0_host.py", "pointer_input.py", "windows_input.py", "windows_capture.py", "layouts.py", "linux_screens.py", "linux_flicker.py", "sessions.py", "screens.py", "display_ctl.py", "xdisplay_tray.pyw", "app_icon.py", "CTML-icon.webp", "tests/*.py",
    "drivers/install-vdd.ps1", "drivers/uninstall-vdd.ps1", "drivers/vdd_settings.xml",
    "drivers/vdd-26.12.3/extracted/*", "vendor/hashi/python/*.py", "vendor/hashi/LICENSE*",
]
os.makedirs("dist", exist_ok=True)
with zipfile.ZipFile("dist/CTML.zip", "w", zipfile.ZIP_DEFLATED) as z:
    for pattern in PATTERNS:
        found = glob.glob(pattern)
        assert found, f"nothing matches {pattern}"
        for path in found:
            z.write(path, "CTML/" + path.replace(os.sep, "/"))
    print(f"{len(z.namelist())} files -> dist/CTML.zip")
