"""Windows display control for the virtual monitor (no admin needed).

The Virtual Display Driver always keeps one monitor (its pipe's SETDISPLAYCOUNT 0
was measured to reload with one display anyway), so "off" here means detached from
the desktop, the same as Settings > Display > "Disconnect this display".

Fully removing it (gone from Display settings) needs the device disabled, which needs
admin; install-vdd.ps1 registers two scheduled tasks for that, which vdd_on/vdd_off
trigger. Without them, vdd_off falls back to detaching.
"""

from __future__ import annotations

import ctypes
import json
import os
import struct
import subprocess
import sys
import time

VDD_PIPE = r"\\.\pipe\MTTVirtualDisplayPipe"
VDD_DEVICE_STRING = "Virtual Display Driver"  # EnumDisplayDevices DeviceString of MttVDD
# Where the log and remembered layout go. An installed (frozen) copy sits in Program Files, read-only.
DATA_DIR = (os.path.join(os.environ["LOCALAPPDATA"], "iDeviceScreenExtender") if getattr(sys, "frozen", False)
            else os.path.dirname(os.path.abspath(__file__)))
os.makedirs(DATA_DIR, exist_ok=True)
_MODE_FILE = os.path.join(DATA_DIR, "vdd_mode.json")

_user32 = ctypes.windll.user32
ENUM_CURRENT_SETTINGS = -1
DM_POSITION, DM_PELSWIDTH, DM_PELSHEIGHT, DM_DISPLAYFREQUENCY = 0x20, 0x80000, 0x100000, 0x400000
CDS_UPDATEREGISTRY, CDS_NORESET = 0x1, 0x10000000
DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x1


class DEVMODEW(ctypes.Structure):
    _fields_ = [("dmDeviceName", ctypes.c_wchar * 32), ("dmSpecVersion", ctypes.c_ushort),
                ("dmDriverVersion", ctypes.c_ushort), ("dmSize", ctypes.c_ushort),
                ("dmDriverExtra", ctypes.c_ushort), ("dmFields", ctypes.c_uint32),
                ("dmUnion", ctypes.c_byte * 16), ("dmColor", ctypes.c_short * 5),
                ("dmFormName", ctypes.c_wchar * 32), ("dmLogPixels", ctypes.c_ushort),
                ("dmBitsPerPel", ctypes.c_uint32), ("dmPelsWidth", ctypes.c_uint32),
                ("dmPelsHeight", ctypes.c_uint32), ("dmDisplayFlags", ctypes.c_uint32),
                ("dmDisplayFrequency", ctypes.c_uint32), ("dmTail", ctypes.c_uint32 * 8)]


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_uint32), ("DeviceName", ctypes.c_wchar * 32),
                ("DeviceString", ctypes.c_wchar * 128), ("StateFlags", ctypes.c_uint32),
                ("DeviceID", ctypes.c_wchar * 128), ("DeviceKey", ctypes.c_wchar * 128)]


def _new_devmode() -> DEVMODEW:
    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    return dm


def display_mode(device_name: str) -> dict | None:
    """Current {x, y, width, height, hz} of an attached display, read live from Windows."""
    dm = _new_devmode()
    if not _user32.EnumDisplaySettingsW(device_name, ENUM_CURRENT_SETTINGS, ctypes.byref(dm)):
        return None
    if dm.dmPelsWidth == 0:  # detached
        return None
    x, y = struct.unpack_from("<ii", bytes(dm.dmUnion))  # dmPosition for display devices
    hz = dm.dmDisplayFrequency if dm.dmDisplayFrequency > 1 else None  # 0/1 = hardware default
    return {"x": x, "y": y, "width": dm.dmPelsWidth, "height": dm.dmPelsHeight, "hz": hz}


def find_vdd() -> tuple[str, bool] | None:
    """(device name, attached?) of the virtual monitor; the name changes on driver reload."""
    i = 0
    while True:
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        if not _user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            return None
        if dd.DeviceString == VDD_DEVICE_STRING:
            return dd.DeviceName, bool(dd.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP)
        i += 1


def _apply(device_name: str, dm: DEVMODEW) -> None:
    rc = _user32.ChangeDisplaySettingsExW(device_name, ctypes.byref(dm), None,
                                          CDS_UPDATEREGISTRY | CDS_NORESET, None)
    if rc != 0:
        raise OSError(f"ChangeDisplaySettingsEx({device_name}) failed: {rc}")
    rc = _user32.ChangeDisplaySettingsExW(None, None, None, 0, None)  # commit
    if rc != 0:
        raise OSError(f"applying display change failed: {rc}")


def load_layouts() -> dict[str, dict]:
    """Device serial -> {x, y, width, height, hz}. A pre-multi-device file is one layout under ""."""
    try:
        with open(_MODE_FILE, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    if "x" in data:
        return {"": data}
    return {serial: layout for serial, layout in data.items() if isinstance(layout, dict)}


def save_layouts(layouts: dict[str, dict]) -> None:
    with open(_MODE_FILE, "w", encoding="utf-8") as f:
        json.dump(layouts, f)


def find_vdds() -> list[str]:
    """Names of the virtual outputs that have a monitor under them; names change on driver reload."""
    names, i = [], 0
    while True:
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(DISPLAY_DEVICEW)
        if not _user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            return names
        if dd.DeviceString == VDD_DEVICE_STRING:
            monitor = DISPLAY_DEVICEW()
            monitor.cb = ctypes.sizeof(DISPLAY_DEVICEW)
            if _user32.EnumDisplayDevicesW(dd.DeviceName, 0, ctypes.byref(monitor), 0):
                names.append(dd.DeviceName)
        i += 1


def set_vdd_count(n: int, timeout_s: float = 15) -> None:
    """Ask the driver for n monitors (it reloads, so all of them blink) and wait for them."""
    deadline = time.monotonic() + timeout_s
    while True:
        try:
            with open(VDD_PIPE, "r+b", buffering=0) as pipe:
                pipe.write(f"SETDISPLAYCOUNT {n}".encode("utf-16-le"))
                try:
                    while pipe.read(4096):
                        pass
                except OSError:
                    pass  # the driver closes the pipe as it reloads
            break
        except OSError as exc:  # the pipe appears a moment after the device is enabled
            if time.monotonic() > deadline:
                raise OSError(f"virtual display control pipe unavailable: {exc}") from exc
            time.sleep(0.25)
    if not _wait(lambda: len(find_vdds()) == n, max(deadline - time.monotonic(), 1)):
        raise OSError(f"virtual display driver gave {len(find_vdds())} monitors, wanted {n}")


def enable_vdd() -> None:
    """Make the virtual display device exist (via the elevated on-task)."""
    if not find_vdds():
        if not _run_task(TASK_ON) or not _wait(lambda: bool(find_vdds())):
            raise OSError("virtual display device is off and the on-task failed; rerun install-vdd.ps1")


def attach(name: str, layout: dict | None, default_size: tuple[int, int] = (2208, 1244)) -> None:
    """Put a monitor on the desktop at its layout, or right of the desktop if it has none."""
    if not layout:
        SM_XVIRTUALSCREEN, SM_CXVIRTUALSCREEN = 76, 78
        right = _user32.GetSystemMetrics(SM_XVIRTUALSCREEN) + _user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
        layout = {"x": right, "y": 0, "width": default_size[0], "height": default_size[1], "hz": 60}
    dm = _new_devmode()
    dm.dmFields = DM_POSITION | DM_PELSWIDTH | DM_PELSHEIGHT
    struct.pack_into("<ii", dm.dmUnion, 0, int(layout["x"]), int(layout["y"]))
    dm.dmPelsWidth, dm.dmPelsHeight = int(layout["width"]), int(layout["height"])
    if layout.get("hz"):
        dm.dmFields |= DM_DISPLAYFREQUENCY
        dm.dmDisplayFrequency = int(layout["hz"])
    _apply(name, dm)


def detach(name: str) -> None:
    dm = _new_devmode()
    dm.dmFields = DM_POSITION | DM_PELSWIDTH | DM_PELSHEIGHT  # 0x0 size at 0,0 = detach
    _apply(name, dm)


def detach_vdd() -> bool:
    """Remove the virtual monitor from the desktop, remembering its layout. True if it was on."""
    found = find_vdd()
    if not found or not found[1]:
        return False
    name = found[0]
    mode = display_mode(name)
    if mode:
        with open(_MODE_FILE, "w", encoding="utf-8") as f:
            json.dump(mode, f)
    dm = _new_devmode()
    dm.dmFields = DM_POSITION | DM_PELSWIDTH | DM_PELSHEIGHT  # 0x0 size at 0,0 = detach
    _apply(name, dm)
    return True


def attach_vdd(default_size: tuple[int, int] = (2208, 1244)) -> str:
    """Put the virtual monitor back where it last was (or right of the desktop). Returns its name."""
    found = find_vdd()
    if not found:
        raise OSError("Virtual Display Driver monitor not found; is the driver installed?")
    name, attached = found
    if attached:
        return name
    try:
        with open(_MODE_FILE, encoding="utf-8") as f:
            mode = json.load(f)
    except (OSError, ValueError):
        SM_XVIRTUALSCREEN, SM_CXVIRTUALSCREEN = 76, 78
        right = _user32.GetSystemMetrics(SM_XVIRTUALSCREEN) + _user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
        mode = {"x": right, "y": 0, "width": default_size[0], "height": default_size[1], "hz": 60}
    dm = _new_devmode()
    dm.dmFields = DM_POSITION | DM_PELSWIDTH | DM_PELSHEIGHT
    struct.pack_into("<ii", dm.dmUnion, 0, int(mode["x"]), int(mode["y"]))
    dm.dmPelsWidth, dm.dmPelsHeight = int(mode["width"]), int(mode["height"])
    if mode.get("hz"):
        dm.dmFields |= DM_DISPLAYFREQUENCY
        dm.dmDisplayFrequency = int(mode["hz"])
    _apply(name, dm)
    return name


TASK_ON, TASK_OFF = "XDisplayFastHost-VddOn", "XDisplayFastHost-VddOff"


def _run_task(name: str) -> bool:
    r = subprocess.run(["schtasks", "/run", "/tn", name], capture_output=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)
    return r.returncode == 0


def _wait(cond, timeout_s: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout_s
    while not cond():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.2)
    return True


def vdd_on() -> str:
    """Make the virtual monitor exist (enable the device if needed) and attach it."""
    if find_vdd() is None:
        if not _run_task(TASK_ON) or not _wait(lambda: find_vdd() is not None):
            raise OSError("virtual display device is off and the on-task failed; rerun install-vdd.ps1")
    return attach_vdd()


def vdd_off() -> bool:
    """Remove the virtual monitor: detach (remembering layout), then disable the device. True if it was on."""
    was_on = detach_vdd()
    if find_vdd() is not None and _run_task(TASK_OFF):
        _wait(lambda: find_vdd() is None)
        was_on = True
    return was_on


if __name__ == "__main__":
    import sys

    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "off":
        print("off" if vdd_off() else "already off")
    elif cmd == "on":
        print("on", vdd_on())
    found = find_vdd()
    print("vdd:", found, display_mode(found[0]) if found else None)
