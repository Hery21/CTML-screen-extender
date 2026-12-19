"""One virtual monitor per connected device, and capture that survives a driver reload."""

from __future__ import annotations

import threading

from m0_host import HostError


class Screens:
    """Keeps the driver's monitors matched to the devices, each at that device's saved layout."""

    def __init__(self, display=None) -> None:
        if display is None:
            import display_ctl  # Windows only

            display = display_ctl
        self._display = display
        self._assigned: dict[str, str] = {}  # serial -> monitor name

    def sync(self, serials: list[str]) -> dict[str, str]:
        """Give each serial a monitor, earlier ones first. Returns serial -> monitor name."""
        display = self._display
        layouts = display.load_layouts()
        for serial, name in self._assigned.items():  # before the reload forgets where they were
            mode = display.display_mode(name)
            if mode:
                layouts[serial] = mode
        display.save_layouts(layouts)
        if not serials:
            self._assigned = {}
            display.vdd_off()
            return {}
        display.enable_vdd()
        if len(display.find_vdds()) != len(serials):
            try:
                display.set_vdd_count(len(serials))
            except OSError as exc:
                if not display.find_vdds():
                    raise
                print(f"monitor count not changed ({exc}).")
        names = display.find_vdds()
        self._assigned = dict(zip(serials, names))
        for serial, name in self._assigned.items():
            if serial not in layouts and "" in layouts:  # the layout from before multi-device
                layouts[serial] = layouts.pop("")
            display.attach(name, layouts.get(serial))
        for spare in names[len(serials):]:
            display.detach(spare)
        display.save_layouts(layouts)
        return dict(self._assigned)


class ScreenSlot:
    """A device's frame source. While paused it repeats the last frame, keeping the link alive."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._source = None
        self._last: bytes | None = None
        self.frame_size: tuple[int, int] | None = None

    def pause(self) -> None:
        with self._lock:
            source, self._source = self._source, None
            if source is not None:
                source.close()

    close = pause

    def resume(self, source) -> None:
        with self._lock:
            self._source = source

    def next_payload(self) -> bytes:
        with self._lock:
            if self._source is not None:
                self._last = self._source.next_payload()
                self.frame_size = self._source.frame_size
            if self._last is None:
                raise HostError("no screen for this device yet")
            return self._last

    def refresh_hz(self) -> int | None:
        with self._lock:
            return self._source.refresh_hz() if self._source is not None else None

    def set_target(self, width: int, height: int) -> None:
        pass  # frames are sent at native size

    def pointer(self, code: int, x: int, y: int) -> None:
        """A touch on the device: passed to the source, which knows how to inject it."""
        with self._lock:
            source = self._source
        if source is not None and hasattr(source, "pointer"):
            source.pointer(code, x, y)
