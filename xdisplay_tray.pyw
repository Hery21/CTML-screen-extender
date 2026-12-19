"""CTML: the fast XDisplay host as a tray program.

While it runs, the device gets an extended screen whenever it is plugged in with the
XDisplay app open; the virtual monitor exists only during that time. Quit from the
tray icon to stop and remove the virtual monitor. Log: xdisplay.log in display_ctl.DATA_DIR
(next to this file, or %LOCALAPPDATA%\\iDeviceScreenExtender when installed).
Start with pythonw (no console): use the shortcut make-shortcuts.ps1 creates.
"""

import argparse
import ctypes
import os
import sys
import threading
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from layouts import DATA_DIR  # noqa: E402

# pythonw has no console; keep the host's status lines in a log for troubleshooting.
CHECK = "--check" in sys.argv  # separate file: a running copy owns xdisplay.log
_log = open(os.path.join(DATA_DIR, "check.log" if CHECK else "xdisplay.log"), "w",
            encoding="utf-8", buffering=1)
sys.stdout = sys.stderr = _log

if sys.platform != "win32":
    os.environ.setdefault("PYSTRAY_BACKEND", "appindicator")  # the only one GNOME shows
import pystray  # noqa: E402

from app_icon import draw as _icon_image  # noqa: E402
from sessions import run_auto  # noqa: E402

APP = "CTML"


def check() -> int:
    """Capture one frame of the primary monitor and exit; proves a packaged build is complete."""
    try:
        if sys.platform == "win32":
            import ctypes.wintypes

            import display_ctl
            from windows_capture import WindowsScreenSource, _dxgi_outputs

            dd = display_ctl.DISPLAY_DEVICEW()
            dd.cb = ctypes.sizeof(dd)
            ctypes.windll.user32.EnumDisplayDevicesW(None, 0, ctypes.byref(dd), 0)
            print("primary", dd.DeviceName, _dxgi_outputs([dd.DeviceName]))
            source = WindowsScreenSource(output=dd.DeviceName)
            print("CHECK OK", len(source.next_payload()), "bytes", source.frame_size)
            source.close()
        else:
            import linux_screens  # noqa: F401  (imports the Mutter and GStreamer side)
        import io

        import hashi_usbmux

        hashi_usbmux.decode_message(hashi_usbmux.build_list_devices())
        _icon_image("waiting").save(io.BytesIO(), "ICO")
        pystray.Icon("check", _icon_image("waiting"))
        return 0
    except Exception:
        traceback.print_exc()
        return 1


def main() -> int:
    if CHECK:
        return check()
    # One copy only: two hosts would fight over the device and the virtual monitor.
    if sys.platform == "win32":
        ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\iDeviceScreenExtender")
        if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            ctypes.windll.user32.MessageBoxW(None, f"{APP} is already running (see the tray).", APP, 0x40)
            return 0
    else:
        import fcntl

        global _lock  # kept open for the life of the process
        _lock = open(os.path.join(os.environ.get("XDG_RUNTIME_DIR", "/tmp"), "ctml.lock"), "w")
        try:
            fcntl.flock(_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print(f"{APP} is already running (see the top bar).")
            return 0

    stop = threading.Event()
    state = {"text": "Starting"}

    def set_status(kind: str, text: str) -> None:
        state["text"] = text
        if kind != state.get("kind"):  # each icon change writes a file the shell reads: not for no reason
            state["kind"] = kind
            icon.icon = _icon_image(kind)
        icon.title = f"{APP}: {text}"[:127]  # tooltip length limit
        icon.update_menu()

    def worker() -> None:
        args = argparse.Namespace(fps=0, no_reconfig=False, quality=70, no_cursor=False)
        try:
            run_auto(args, stop=stop, status=set_status)
        except Exception as exc:  # keep the icon alive and say why it stopped
            traceback.print_exc()
            set_status("error", f"Stopped: {exc}"[:100])

    def on_quit(_icon, _item) -> None:
        set_status("waiting", "Quitting")
        stop.set()
        thread.join(timeout=20)  # run_auto's cleanup removes the virtual monitor
        icon.stop()

    icon = pystray.Icon(
        "ctml", _icon_image("waiting"), APP,
        menu=pystray.Menu(
            pystray.MenuItem(lambda _item: state["text"], None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", on_quit),
        ),
    )
    thread = threading.Thread(target=worker, name="host")
    thread.start()
    icon.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
