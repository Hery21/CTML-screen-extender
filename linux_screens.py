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

import layouts

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor", "hashi", "python"))

DEFAULT_SIZE = (2048, 1536)  # a new screen starts here: the iPad 3's own size
_OFFERED = [(2048, 1536), (2208, 1244), (3840, 2160), (2560, 1440), (1920, 1080), (1600, 1200),
            (1600, 900), (1280, 960), (1280, 720), (1024, 768), (1024, 576), (960, 540), (854, 480),
            (1536, 2048), (1244, 2208), (1080, 1920), (900, 1600), (768, 1024), (720, 1280),
            (2160, 3840), (1440, 2560), (1200, 1600), (960, 1280), (576, 1024), (540, 960), (480, 854)]
#: Sizes offered for every virtual monitor, in the order Settings > Displays gets them: landscape first,
#: then portrait, each group largest first (by its long side, then its short side).
SIZES = sorted(_OFFERED, key=lambda s: (s[1] > s[0], -max(s), -min(s)))
REFRESH_HZ = 60.0  # the rate a new screen starts at
#: Every size is offered at each of these, so Settings > Displays lists them as refresh rates.
REFRESH_RATES = (60.0, 45.0, 30.0)


def virtual_modes() -> list[tuple[int, int, float, bool]]:
    """(width, height, hz, preferred) for every mode of a virtual monitor; only the first is preferred."""
    return [(w, h, hz, (w, h) == DEFAULT_SIZE and hz == REFRESH_HZ) for w, h in SIZES for hz in REFRESH_RATES]


class MutterScreens:
    """Matches virtual monitors to devices. Same contract as the Windows `Screens`."""

    def __init__(self, mutter, layout, flicker, display) -> None:
        self._display = display  # .connectors(), .new_connector(before), .current(c), .arrange(real, wanted)
        self._flicker = flicker  # .start() / .stop(): makes Mutter repaint, so the pointer is in the frames
        self._mutter = mutter  # .open() -> monitor with .node_id and .close()
        self._layout = layout  # .save() / .restore() of the real monitors' arrangement
        self._monitors: dict[str, object] = {}  # serial -> monitor
        self._connectors: dict[str, str] = {}  # serial -> Mutter's name for its monitor (Meta-N)

    def sync(self, serials: list[str]) -> dict[str, str]:
        """Give each serial a monitor, keeping the ones it already has. Returns serial -> name."""
        self._remember()  # before anything moves: the size and place the user gave each screen
        changed = False
        for serial in [s for s in self._monitors if s not in serials]:
            self._monitors.pop(serial).close()
            self._connectors.pop(serial, None)
            changed = True
        if not serials:
            if changed:
                self._flicker.stop()
                self._layout.restore()  # Mutter moves the real monitors about; put them back
            return {}
        if not self._monitors:
            self._layout.save()
            self._flicker.start()
        for serial in serials:
            if serial in self._monitors:
                continue
            before = self._display.connectors()
            try:
                self._monitors[serial] = self._mutter.open()
                self._connectors[serial] = self._display.new_connector(before)
                changed = True
            except (OSError, RuntimeError, KeyError) as exc:
                if serial in self._monitors:
                    self._monitors.pop(serial).close()
                print(f"no virtual monitor for a device ({exc}).")
        if not self._monitors:
            self._flicker.stop()
            self._layout.restore()
            raise OSError("Mutter would not create a virtual monitor")
        if changed:
            self._arrange()
        return {serial: serial for serial in serials if serial in self._monitors}

    def _arrange(self) -> None:
        """Set every screen ourselves: Mutter's own pick for a new set of monitors can be a stale one."""
        saved = layouts.load_layouts()
        wanted = {c: saved.get(serial) for serial, c in self._connectors.items()}
        for attempt in (wanted, dict.fromkeys(wanted)):  # then without the remembered layouts
            try:
                self._display.arrange(self._layout.config(), attempt)
                return
            except (OSError, RuntimeError) as exc:
                print(f"could not set the screen layout ({exc}).")

    def _remember(self) -> None:
        saved = layouts.load_layouts()
        for serial, connector in self._connectors.items():
            current = self._display.current(connector)
            if current:
                saved[serial] = current
        if saved:
            layouts.save_layouts(saved)

    def node_id(self, name: str) -> int:
        return self._monitors[name].node_id

    def portrait(self, serial: str) -> bool | None:
        """Whether this device's monitor is taller than wide; None if it has none."""
        connector = self._connectors.get(serial)
        mode = connector and self._display.current(connector)
        return mode["height"] > mode["width"] if mode else None

    def rotate(self, serial: str, portrait: bool) -> bool:
        """Swap the monitor's width and height if it is the wrong way round, keeping place and rate."""
        if self.portrait(serial) in (None, portrait):
            return False
        self._remember()
        saved = layouts.load_layouts()
        mode = saved[serial]
        if (mode["height"], mode["width"]) not in SIZES:  # no such mode: Mutter would fall back to the default size
            return False
        saved[serial] = {**mode, "width": mode["height"], "height": mode["width"]}
        layouts.save_layouts(saved)
        self._arrange()
        return True

    def pointer(self, name: str, size) -> MutterPointer:
        monitor = self._monitors[name]
        return MutterPointer(monitor.pointer_call, monitor.stream_path, size)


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
        # A private context: the tray's Gtk loop owns the default one, in another thread.
        context = GLib.MainContext.new()
        context.push_thread_default()
        self._context = context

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
            modes = [g.virtual_monitor_mode(w, h, hz, is_preferred=preferred)
                     for w, h, hz, preferred in virtual_modes()]
            props = g.record_virtual_properties(modes, cursor_mode=g.CURSOR_MODE_EMBEDDED)
            stream_path = session.call_sync(
                "RecordVirtual", GLib.Variant.new_tuple(g.to_glib_variant_dict(props)),
                0, -1, None).unpack()[0]
            self.stream_path = stream_path
            self.pointer_call = self._pointer_call
            stream = proxy(g.SCREEN_CAST_BUS_NAME, stream_path, g.SCREEN_CAST_STREAM_IFACE)
            loop, found = GLib.MainLoop(context), []

            def on_signal(_proxy, _sender, signal, params):
                if signal == "PipeWireStreamAdded":
                    found.append(int(params.unpack()[0]))
                    loop.quit()

            handler = stream.connect("g-signal", on_signal)
            try:  # subscribed before Start, so the node id cannot be missed
                self._remote.call_sync("Start", None, 0, -1, None)
                timeout = GLib.timeout_source_new_seconds(10)
                timeout.set_callback(lambda *_: loop.quit())
                timeout.attach(context)
                loop.run()
                timeout.destroy()
            finally:
                stream.disconnect(handler)
            if not found:
                raise OSError("Mutter sent no PipeWire stream for the virtual monitor")
            self.node_id = found[0]
        except Exception:
            self.close()
            raise
        finally:
            context.pop_thread_default()

    _SIGNATURES = {"NotifyPointerMotionAbsolute": "(sdd)", "NotifyPointerButton": "(ib)"}

    def _pointer_call(self, method: str, args: tuple) -> None:
        from gi.repository import GLib

        self._remote.call_sync(method, GLib.Variant(self._SIGNATURES[method], args), 0, -1, None)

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


class MutterDisplay:
    """Reads and sets one virtual monitor's size and place through Mutter's DisplayConfig."""

    def __init__(self) -> None:
        from gi.repository import Gio

        self._bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)

    def _state(self):
        return self._bus.call_sync(*_CONFIG, "GetCurrentState", None, None, 0, -1, None).unpack()

    def connectors(self) -> set[str]:
        return {m[0][0] for m in self._state()[1] if m[0][0].startswith("Meta-")}

    def new_connector(self, before: set[str], timeout_s: float = 5.0) -> str:
        deadline = time.monotonic() + timeout_s
        while True:
            new = self.connectors() - before
            if new:
                return new.pop()
            if time.monotonic() > deadline:
                raise OSError("the new virtual monitor did not appear in the display layout")
            time.sleep(0.1)

    def current(self, connector: str) -> dict | None:
        _, monitors, logical, _ = self._state()
        for x, y, _scale, _t, _p, members, _ in logical:
            if members[0][0] == connector:
                modes = next(m[1] for m in monitors if m[0][0] == connector)
                mode = next(m for m in modes if m[6].get("is-current"))
                return {"x": x, "y": y, "width": mode[1], "height": mode[2], "hz": round(mode[3])}
        return None

    def arrange(self, real: list, wanted: dict) -> None:
        """The real monitors as `real`, then each virtual one at its wanted layout (None: the next free
        place to the right, at the first size). Retried: Mutter may change under us while it settles."""
        for attempt in range(4):
            try:
                return self._arrange_once(real, wanted)
            except OSError as exc:
                if "stale" not in str(exc) or attempt == 3:
                    raise
                time.sleep(0.5)

    def _arrange_once(self, real: list, wanted: dict) -> None:
        from gi.repository import GLib

        serial, monitors, logical, _ = self._state()
        modes = {m[0][0]: m[1] for m in monitors}
        config, right = [], 0
        for x, y, scale, transform, primary, members in real:
            if all(c in modes for c, _, _ in members):
                config.append((x, y, scale, transform, primary, members))
                size = next(m for m in modes[members[0][0]] if m[0] == members[0][1])
                right = max(right, x + size[1])
        for connector in sorted(wanted):
            if connector not in modes:
                continue
            layout = wanted[connector]
            size = (layout["width"], layout["height"]) if layout else DEFAULT_SIZE
            offered = [m for m in modes[connector] if (m[1], m[2]) == size]
            if not offered:  # a size that is no longer on the list
                layout, size = None, DEFAULT_SIZE
                offered = [m for m in modes[connector] if (m[1], m[2]) == size]
            hz = (layout or {}).get("hz") or REFRESH_HZ
            mode = min(offered, key=lambda m: abs(m[3] - hz))[0]
            x, y = (layout["x"], layout["y"]) if layout else (right, 0)
            right = max(right, x + size[0])
            config.append((x, y, 1.0, 0, False, [(connector, mode, {})]))
        try:
            self._bus.call_sync(*_CONFIG, "ApplyMonitorsConfig", GLib.Variant(
                "(uua(iiduba(ssa{sv}))a{sv})", (serial, 1, config, {})), None, 0, -1, None)
        except GLib.Error as exc:
            raise OSError(exc.message) from exc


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

    def config(self) -> list:
        return self._saved or []

    def restore(self) -> None:
        from gi.repository import GLib

        if self._saved is None:
            return
        time.sleep(1.5)  # Mutter re-arranges the monitors a moment after one goes
        args = GLib.Variant("(uua(iiduba(ssa{sv}))a{sv})", (self._state()[0], 1, self._saved, {}))
        self._bus.call_sync(*_CONFIG, "ApplyMonitorsConfig", args, None, 0, -1, None)
        self._saved = None


class MutterPointer:
    """Injects the device's touches into one virtual monitor through the RemoteDesktop session.

    call(method, args) makes the D-Bus call; size() is the monitor's size in pixels, or None
    before its first frame.
    """

    def __init__(self, call, stream_path: str, size) -> None:
        self._call, self._stream, self._size = call, stream_path, size

    def handle(self, code: int, x: int, y: int) -> None:
        import hashi_gnome as g

        size = self._size()
        if size is None:
            return
        width, height = size
        x, y = min(max(x, 0), width), min(max(y, 0), height)  # a drag may stray past the edge
        try:
            for step in g.plan_injection(code, x, y, stream_path=self._stream, width=width, height=height):
                self._call(step.method, step.args)
        except Exception as exc:  # noqa: BLE001 - e.g. the session is gone while the monitor closes
            print(f"touch not delivered ({str(exc)[:80]}).")


class PipeWireSource:
    """Frames of one virtual monitor as JPEG, at whatever size the monitor currently has."""

    def __init__(self, node_id: int, quality: int = 70) -> None:
        self._node_id = node_id
        self.quality = quality
        self._last: bytes | None = None
        self.frame_size: tuple[int, int] | None = None
        self._hz: int | None = None
        self.input = None  # a MutterPointer, once the owner has one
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

    def pointer(self, code: int, x: int, y: int) -> None:
        if self.input is not None:
            self.input.handle(code, x, y)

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
    sources = {name: PipeWireSource(screens.node_id(name), quality) for name in names}
    for name, source in sources.items():
        source.input = screens.pointer(name, lambda source=source: source.frame_size)
    return sources
