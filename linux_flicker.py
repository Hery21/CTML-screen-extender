"""Helper for linux_screens.Flicker: a 2x2 patch in the corner of every Mutter virtual monitor.

Run by CTML itself; it needs the XWayland display (GDK_BACKEND=x11) to place the patches.
It follows monitors as they come, go and are moved in Settings > Displays.
"""

import os

os.environ["GDK_BACKEND"] = "x11"
import gi  # noqa: E402

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

BUS = Gio.bus_get_sync(Gio.BusType.SESSION, None)
SIZE = 2
windows: dict[str, tuple] = {}  # connector -> (window, area)
phase = [0]


def virtual_corners() -> dict[str, tuple[int, int]]:
    """connector -> (x, y) of the bottom-right patch, for each virtual monitor."""
    _, monitors, logical, _ = BUS.call_sync(
        "org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
        "org.gnome.Mutter.DisplayConfig", "GetCurrentState", None, None, 0, -1, None).unpack()
    sizes = {}
    for spec, modes, _ in monitors:
        current = next((m for m in modes if m[6].get("is-current")), None)
        if current:
            sizes[spec[0]] = (current[1], current[2])
    corners = {}
    for x, y, _scale, _t, _p, members, _ in logical:  # shortcut: scale 1 assumed, as everywhere here
        connector = members[0][0]
        if connector.startswith("Meta-") and connector in sizes:
            w, h = sizes[connector]
            corners[connector] = (x + w - SIZE, y + h - SIZE)
    return corners


def follow() -> bool:
    try:
        corners = virtual_corners()
    except GLib.Error:
        return True
    for connector in [c for c in windows if c not in corners]:
        windows.pop(connector)[0].destroy()
    for connector, (x, y) in corners.items():
        if connector not in windows:
            win = Gtk.Window(type=Gtk.WindowType.POPUP)  # override-redirect: placed where we say
            win.set_default_size(SIZE, SIZE)
            area = Gtk.DrawingArea()
            win.add(area)
            win.show_all()
            windows[connector] = (win, area)
        windows[connector][0].move(x, y)
    return True


def flip() -> bool:
    phase[0] ^= 1
    colour = Gdk.RGBA()
    colour.red = colour.green = colour.blue = phase[0] / 255
    colour.alpha = 1.0
    for _win, area in windows.values():
        area.override_background_color(Gtk.StateFlags.NORMAL, colour)
    return True


follow()
GLib.timeout_add(1000, follow)
GLib.timeout_add(16, flip)
Gtk.main()
