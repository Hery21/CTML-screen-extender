"""Linux screens: one Mutter virtual monitor per device, captured over PipeWire.

GNOME on Wayland only. A virtual monitor lives as long as its ScreenCast session, so a
device that stays keeps its monitor when another arrives or leaves (no reload, no blink).
Mutter owns the layout and resolution: change them in Settings > Displays.
"""

from __future__ import annotations

import io
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "hashi", "python"))

#: Sizes offered for every virtual monitor (the first is used until you change it).
SIZES = [(2048, 1536), (2208, 1244), (3840, 2160), (2560, 1440), (1920, 1080), (1600, 1200),
         (1600, 900), (1280, 960), (1280, 720), (1024, 768), (1024, 576), (960, 540), (854, 480),
         (1536, 2048), (1244, 2208), (1080, 1920), (900, 1600), (768, 1024), (720, 1280)]
REFRESH_HZ = 60.0


class MutterScreens:
    """Matches virtual monitors to devices. Same contract as the Windows `Screens`."""

    def __init__(self, mutter, layout, flicker) -> None:
        self._flicker = flicker  # .start() / .stop(): makes Mutter repaint, so the pointer is in the frames
        self._mutter = mutter  # .open() -> monitor with .node_id and .close()
        self._layout = layout  # .save() / .restore() of the real monitors' arrangement
        self._monitors: dict[str, object] = {}  # serial -> monitor

    def sync(self, serials: list[str]) -> dict[str, str]:
        """Give each serial a monitor, keeping the ones it already has. Returns serial -> name."""
        gone = [s for s in self._monitors if s not in serials]
        for serial in gone:
            self._monitors.pop(serial).close()
        if not serials:
            if gone:
                self._flicker.stop()
                self._layout.restore()  # Mutter moves the real monitors about; put them back
            return {}
        if not self._monitors:
            self._layout.save()
            self._flicker.start()
        for serial in serials:
            if serial in self._monitors:
                continue
            try:
                self._monitors[serial] = self._mutter.open()
            except (OSError, RuntimeError) as exc:
                print(f"no virtual monitor for a device ({exc}).")
        if not self._monitors:
            self._flicker.stop()
            self._layout.restore()
            raise OSError("Mutter would not create a virtual monitor")
        return {serial: serial for serial in serials if serial in self._monitors}

    def node_id(self, name: str) -> int:
        return self._monitors[name].node_id


# -- the real thing: needs GNOME, D-Bus and GStreamer (not covered by the offline tests) --

_CONFIG = ("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
           "org.gnome.Mutter.DisplayConfig")


class VirtualMonitor:
    """A RemoteDesktop-bound ScreenCast session with one RecordVirtual monitor of several sizes.

    The binding matters: only then does Mutter draw the pointer into the frames.
    """

    def __init__(self) -> None:
        import hashi_gnome as g
        from gi.repository import Gio, GLib

        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

        def proxy(name, path, iface):
            return Gio.DBusProxy.new_sync(bus, Gio.DBusProxyFlags.NONE, None, name, path, iface, None)

        remote = proxy(g.REMOTE_DESKTOP_BUS_NAME, g.REMOTE_DESKTOP_OBJECT_PATH, g.REMOTE_DESKTOP_IFACE)
        cast = proxy(g.SCREEN_CAST_BUS_NAME, g.SCREEN_CAST_OBJECT_PATH, g.SCREEN_CAST_IFACE)
        self._remote = proxy(g.REMOTE_DESKTOP_BUS_NAME,
                             remote.call_sync("CreateSession", None, 0, -1, None).unpack()[0],
                             g.REMOTE_DESKTOP_SESSION_IFACE)
        try:
            session_id = str(self._remote.get_cached_property("SessionId").unpack())
            cast_path = cast.call_sync(
                "CreateSession",
                GLib.Variant.new_tuple(g.to_glib_variant_dict(g.screen_cast_session_properties(session_id))),
                0, -1, None).unpack()[0]
            session = proxy(g.SCREEN_CAST_BUS_NAME, cast_path, g.SCREEN_CAST_SESSION_IFACE)
            modes = [g.virtual_monitor_mode(w, h, REFRESH_HZ, is_preferred=i == 0)
                     for i, (w, h) in enumerate(SIZES)]
            props = g.record_virtual_properties(modes, cursor_mode=g.CURSOR_MODE_EMBEDDED)
            stream_path = session.call_sync(
                "RecordVirtual", GLib.Variant.new_tuple(g.to_glib_variant_dict(props)),
                0, -1, None).unpack()[0]
            self.stream_path = stream_path
            stream = proxy(g.SCREEN_CAST_BUS_NAME, stream_path, g.SCREEN_CAST_STREAM_IFACE)
            loop, found = GLib.MainLoop(), []

            def on_signal(_proxy, _sender, signal, params):
                if signal == "PipeWireStreamAdded":
                    found.append(int(params.unpack()[0]))
                    loop.quit()

            handler = stream.connect("g-signal", on_signal)
            try:  # subscribed before Start, so the node id cannot be missed
                self._remote.call_sync("Start", None, 0, -1, None)
                GLib.timeout_add_seconds(10, loop.quit)
                loop.run()
            finally:
                stream.disconnect(handler)
            if not found:
                raise OSError("Mutter sent no PipeWire stream for the virtual monitor")
            self.node_id = found[0]
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        try:
            self._remote.call_sync("Stop", None, 0, -1, None)  # stops the bound cast with it
        except Exception:  # noqa: BLE001 - already gone, or never started
            pass


class Flicker:
    """Runs linux_flicker.py: a 2x2 patch on each virtual monitor that changes every frame.

    Mutter only sends a frame when something on the monitor changes, so a moving pointer
    alone is never sent. The patch forces a repaint, and every repaint includes the pointer.
    """

    def __init__(self) -> None:
        self._proc = None

    def start(self) -> None:
        import subprocess

        here = os.path.dirname(os.path.abspath(__file__))
        self._proc = subprocess.Popen([sys.executable, os.path.join(here, "linux_flicker.py")])

    def stop(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            self._proc.wait(timeout=5)
            self._proc = None


class MutterMonitors:
    def open(self) -> VirtualMonitor:
        return VirtualMonitor()


class RealLayout:
    """Remembers how the real monitors were arranged, and puts them back (temporary change)."""

    def __init__(self) -> None:
        from gi.repository import Gio

        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        self._saved = None

    def _state(self):
        return self._bus.call_sync(*_CONFIG, "GetCurrentState", None, None, 0, -1, None).unpack()

    def save(self) -> None:
        _, monitors, logical, _ = self._state()
        self._saved = []
        for x, y, scale, transform, primary, members, _ in logical:
            parts = []
            for spec in members:
                modes = next(m[1] for m in monitors if m[0][0] == spec[0])
                parts.append((spec[0], next(m[0] for m in modes if m[6].get("is-current")), {}))
            self._saved.append((x, y, scale, transform, primary, parts))

    def restore(self) -> None:
        from gi.repository import GLib

        if self._saved is None:
            return
        time.sleep(1.5)  # Mutter re-arranges the monitors a moment after one goes
        args = GLib.Variant("(uua(iiduba(ssa{sv}))a{sv})", (self._state()[0], 1, self._saved, {}))
        self._bus.call_sync(*_CONFIG, "ApplyMonitorsConfig", args, None, 0, -1, None)
        self._saved = None


class PipeWireSource:
    """Frames of one virtual monitor as JPEG, at whatever size the monitor currently has."""

    def __init__(self, node_id: int, quality: int = 70) -> None:
        self._node_id = node_id
        self.quality = quality
        self._last: bytes | None = None
        self.frame_size: tuple[int, int] | None = None
        self._hz: int | None = None
        self._pipeline = None
        self._start()

    def _start(self) -> None:
        import gi

        gi.require_version("Gst", "1.0")
        gi.require_version("GstApp", "1.0")
        from gi.repository import Gst, GstApp  # noqa: F401

        if not Gst.is_initialized():
            Gst.init(None)
        self._pipeline = Gst.parse_launch(
            f"pipewiresrc path={self._node_id} always-copy=true ! videoconvert ! video/x-raw,format=RGB ! "
            "appsink name=sink emit-signals=false max-buffers=1 drop=true sync=false")
        self._sink = self._pipeline.get_by_name("sink")
        self._pipeline.set_state(Gst.State.PLAYING)
        self._quiet_since = time.monotonic()

    def set_target(self, width: int, height: int) -> None:
        pass  # frames are sent at the monitor's own size

    def refresh_hz(self) -> int | None:
        return self._hz

    def next_payload(self) -> bytes:
        from gi.repository import Gst
        from PIL import Image

        from m0_host import HostError

        # Mutter only makes a buffer when the screen changes: a timeout means "unchanged".
        sample = self._sink.try_pull_sample(int((5.0 if self._last is None else 0.02) * Gst.SECOND))
        if sample is None:
            if self._last is None:
                raise HostError("the virtual monitor produced no frame in 5 s")
            if time.monotonic() - self._quiet_since > 1.5:
                # After a resize the old pipeline stalls for good; a new one on the same node works.
                # The repaint patch makes frames arrive constantly, so a pause this long is a stall.
                self.close()
                self._start()
            return self._last
        self._quiet_since = time.monotonic()
        caps = sample.get_caps().get_structure(0)
        width, height = caps.get_value("width"), caps.get_value("height")
        ok, num, den = caps.get_fraction("max-framerate")
        self._hz = round(num / den) if ok and num and den else 60
        buffer = sample.get_buffer()
        ok, info = buffer.map(Gst.MapFlags.READ)
        if not ok:
            raise HostError("could not read the captured frame")
        try:  # rows may be padded to 4 bytes
            image = Image.frombuffer("RGB", (width, height), bytes(info.data), "raw", "RGB",
                                     info.size // height, 1)
        finally:
            buffer.unmap(info)
        out = io.BytesIO()
        image.save(out, "JPEG", quality=self.quality)
        self.frame_size = (width, height)
        self._last = out.getvalue()
        return self._last

    def close(self) -> None:
        from gi.repository import Gst

        self._pipeline.set_state(Gst.State.NULL)


def open_sources(screens: MutterScreens, names: list[str], quality: int) -> dict[str, PipeWireSource]:
    return {name: PipeWireSource(screens.node_id(name), quality) for name in names}
