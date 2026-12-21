"""Windows capture: DXGI (dxcam) frames of one monitor, with the pointer painted in."""

from __future__ import annotations

import io
import threading
import time

from m0_host import HostError


#: dxcam shares one D3D11 immediate context per GPU across all cameras, and that
#: context is not thread safe: every call that touches it holds this.
_CAPTURE_LOCK = threading.Lock()


def _cursor_state():
    """(x, y, showing) of the Windows cursor in virtual-screen coords.

    The hardware cursor is never in a screen capture, so we read it separately
    and paint it in. ctypes only — no extra dependency.
    """
    import ctypes

    class POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class CURSORINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_uint32), ("flags", ctypes.c_uint32),
                    ("hCursor", ctypes.c_void_p), ("ptScreenPos", POINT)]

    ci = CURSORINFO()
    ci.cbSize = ctypes.sizeof(CURSORINFO)
    ctypes.windll.user32.GetCursorInfo(ctypes.byref(ci))
    return ci.ptScreenPos.x, ci.ptScreenPos.y, bool(ci.flags & 0x1)  # CURSOR_SHOWING


def _draw_pointer(img, x: int, y: int) -> None:
    """Draw a simple arrow pointer with its tip at (x, y).

    shortcut: a stand-in arrow, not the real system cursor bitmap. Enough to
    test pointer responsiveness; swap for the real GetIconInfo bitmap once the
    latency approach is proven.
    """
    from PIL import ImageDraw

    pts = [(x, y), (x, y + 17), (x + 4, y + 13), (x + 7, y + 19),
           (x + 10, y + 18), (x + 7, y + 12), (x + 12, y + 12)]
    ImageDraw.Draw(img).polygon(pts, fill=(255, 255, 255), outline=(0, 0, 0))


def _dxgi_outputs(device_names: list[str], wait_s: float = 5.0) -> dict[str, tuple[int, int]]:
    """DXGI (adapter, output) index of each display such as \\\\.\\DISPLAY42, re-enumerating monitors.

    dxcam lists outputs once at import; a monitor attached later is invisible until
    its factory is rebuilt, which invalidates every open capture: close them first.
    shortcut: pokes dxcam internals (0.3.0); recheck on upgrade.
    """
    import dxcam

    deadline = time.monotonic() + wait_s
    while True:
        old = dxcam.__dict__["__factory"]
        old.clean_up()
        type(old)._instances.pop(type(old), None)  # Singleton cache
        factory = dxcam.__dict__["__factory"] = type(old)()
        found = {out.desc.DeviceName: (adapter, idx)
                 for adapter, outputs in enumerate(factory.outputs)  # laptops often have two GPUs
                 for idx, out in enumerate(outputs)}
        missing = [name for name in device_names if name not in found]
        if not missing:
            return {name: found[name] for name in device_names}
        if time.monotonic() > deadline:
            raise HostError(f"{', '.join(missing)} did not appear as a capturable monitor")
        time.sleep(0.25)


class WindowsScreenSource:
    """DXGI capture -> composite cursor -> JPEG.

    DXGI only yields a new desktop frame when screen *content* changes; the
    hardware cursor is not part of it. So we poll without blocking, cache the
    last desktop image, and paint the cursor onto a copy every tick. A pointer-
    only move then costs copy + draw + encode (~10 ms) instead of waiting for a
    desktop frame that never comes (measured: a blocking wait stalled 78 ms).
    Frames go out at native monitor size; the device scales them.
    """

    def __init__(self, quality: int = 75, cursor: bool = True,
                 output: int | str | tuple[int, int] = 0) -> None:
        import dxcam

        # output: DXGI index (0 = primary), a device name such as \\.\DISPLAY42, or (adapter, index).
        adapter = 0
        if isinstance(output, str):
            output = _dxgi_outputs([output])[output]
        if isinstance(output, tuple):
            adapter, output = output
        self._cam = dxcam.create(device_idx=adapter, output_idx=output, output_color="BGRA")  # native: no OpenCV
        self._device = self._cam._output.desc.DeviceName  # e.g. \\.\DISPLAY38
        self._bg = None  # last desktop image (PIL RGB), cursor-free
        self.quality = quality
        self.cursor = cursor

    @classmethod
    def open_all(cls, names: list[str], quality: int, cursor: bool) -> dict[str, "WindowsScreenSource"]:
        """Capture several monitors at once; one enumeration, so none invalidates another."""
        where = _dxgi_outputs(names)
        return {name: cls(quality, cursor, where[name]) for name in names}

    def set_target(self, width: int, height: int) -> None:
        pass  # frames are sent at native size; kept for the host's interface

    def _refresh_background(self) -> None:
        from PIL import Image

        with _CAPTURE_LOCK:
            frame = self._cam.grab()  # non-blocking: None when the desktop is unchanged
        if frame is not None:
            h, w = frame.shape[:2]
            self._bg = Image.frombuffer("RGB", (w, h), frame.tobytes(), "raw", "BGRX")

    @property
    def frame_size(self) -> tuple[int, int] | None:
        """Size of the frames being sent, i.e. the monitor's current resolution."""
        return self._bg.size if self._bg is not None else None

    def pointer(self, code: int, x: int, y: int) -> None:
        from display_ctl import display_mode
        from windows_input import WindowsPointer, desktop_metrics, send_input

        WindowsPointer(lambda: display_mode(self._device), desktop_metrics, send_input).handle(code, x, y)

    def refresh_hz(self) -> int | None:
        """The captured monitor's current refresh rate, as set in Windows display settings."""
        from display_ctl import display_mode

        mode = display_mode(self._device)
        return mode["hz"] if mode else None

    def next_payload(self) -> bytes:
        self._refresh_background()
        deadline = time.monotonic() + 2.0
        while self._bg is None:  # need one desktop frame to start
            if time.monotonic() > deadline:
                raise HostError("DXGI capture produced no frame in 2 s")
            time.sleep(0.005)
            self._refresh_background()
        img = self._bg
        if self.cursor:
            cx, cy, showing = _cursor_state()
            from display_ctl import display_mode

            mode = display_mode(self._device)  # live: the monitor may have been moved
            if mode is None:
                showing = False
            else:
                cx, cy = cx - mode["x"], cy - mode["y"]
            lx, ly = cx, cy
            if showing and 0 <= lx < img.width and 0 <= ly < img.height:
                img = img.copy()  # keep the cached background cursor-free
                _draw_pointer(img, lx, ly)
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=self.quality)
        return buf.getvalue()

    def close(self) -> None:
        with _CAPTURE_LOCK:
            self._cam.release()
