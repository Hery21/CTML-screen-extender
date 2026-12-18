"""M0: prove a Windows host can drive the stock iPad XDisplay app.

Reuses HASHI's byte-exact protocol codecs (vendor/hashi/python) untouched, and
adds the two things HASHI's host lacks on Windows:

  1. a TCP socket to Apple's usbmux service (127.0.0.1:27015) instead of the
     Linux AF_UNIX /var/run/usbmuxd, and
  2. DXGI screen capture (dxcam) with the cursor painted in, instead of GNOME/PipeWire.

Default (auto) mode extends the desktop onto the device: the Virtual Display Driver
monitor is attached only while the device is connected with the app open, and the
host reconnects after unplugs. Full JPEG frames, no diff-JPEG or input injection yet.
--output N streams one existing monitor once instead.

Prereqs (see README.md): Apple Mobile Device Service running (iTunes / Apple
Devices), the iPad plugged in with the Wired XDisplay app open, and the stock
Splashtop agent NOT running (only one host can own the device at a time).
"""

from __future__ import annotations

import argparse
import io
import os
import sys
import time

# HASHI's pure codecs — byte-exact, derived from the same SWXDAgent.exe.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "vendor", "hashi", "python"))
import hashi_startup as startup  # noqa: E402
import hashi_stream as stream  # noqa: E402
import hashi_usbmux as usbmux  # noqa: E402

from display_ctl import display_mode, vdd_off, vdd_on  # noqa: E402

#: Apple Mobile Device Service speaks the usbmux protocol here on Windows.
WINDOWS_USBMUX_HOST = "127.0.0.1"
WINDOWS_USBMUX_PORT = 27015


class HostError(RuntimeError):
    pass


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

        frame = self._cam.grab()  # non-blocking: None when the desktop is unchanged
        if frame is not None:
            h, w = frame.shape[:2]
            self._bg = Image.frombuffer("RGB", (w, h), frame.tobytes(), "raw", "BGRX")

    @property
    def frame_size(self) -> tuple[int, int] | None:
        """Size of the frames being sent, i.e. the monitor's current resolution."""
        return self._bg.size if self._bg is not None else None

    def refresh_hz(self) -> int | None:
        """The captured monitor's current refresh rate, as set in Windows display settings."""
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
        self._cam.release()


class M0Host:
    def __init__(self, source, *, fps: int = 0, keepalive_s: float = 1.0,
                 reconfig: bool = True) -> None:
        self.source = source
        #: 0 = follow the captured monitor's refresh rate (re-read every second).
        self.fps = fps
        self.reconfig = reconfig
        self.keepalive_s = keepalive_s
        self._sock = None
        self.device_id: int | None = None
        self.client_dimensions: tuple[int, int] | None = None
        self.diff_jpeg = False

    # -- transport (Windows TCP instead of HASHI's AF_UNIX) ---------------

    @staticmethod
    def _socket_factory():
        import socket

        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.connect((WINDOWS_USBMUX_HOST, WINDOWS_USBMUX_PORT))
        except OSError as exc:
            raise HostError(
                f"cannot reach usbmux at {WINDOWS_USBMUX_HOST}:{WINDOWS_USBMUX_PORT}"
                f" ({exc}). Is Apple Mobile Device Service running? Install/repair"
                " iTunes or the Apple Devices app."
            ) from exc
        return s

    @staticmethod
    def list_serials(socket_factory=None) -> list[str]:
        """Serial numbers of the USB-attached Apple devices."""
        sock = (socket_factory or M0Host._socket_factory)()
        probe = M0Host(None)
        probe._sock = sock
        try:
            probe._set_timeout(8)
            return [d["serial"] for d in probe._list_devices()
                    if d["connection_type"] == "USB" and d["serial"]]
        except (usbmux.UsbmuxError, OSError) as exc:
            raise HostError(str(exc)) from exc
        finally:
            sock.close()

    def _list_devices(self) -> list[dict]:
        self._send(usbmux.build_list_devices())
        _, listing = usbmux.decode_message(self._recv_usbmux_message())
        return usbmux.parse_device_list(listing)

    def connect(self, socket_factory=None, serial: str | None = None):
        """Open usbmux, pick the device, run the decoded handshake.

        Mirrors HASHI's HostSession.connect, with one change: it does NOT abort
        when the device enables diff_jpeg. M0 sends full frames regardless so we
        can *observe* whether the iPad still renders them — that observation is
        what tells us if the diff-format work (M2) is needed before anything shows.
        """
        factory = socket_factory or self._socket_factory
        self._sock = factory()
        self._set_timeout(8)  # fail fast instead of hanging if the app is not ready

        try:
            # usbmuxd reassigns DeviceID on every attach, so discover it.
            devices = self._list_devices()
            if serial is not None:
                devices = [d for d in devices if d["serial"] == serial]
            self.device_id = usbmux.select_device(devices, product_id=usbmux.IPAD_PRODUCT_ID)
            # Connect needs a fresh socket: a successful Connect turns this one into
            # the device byte stream.
            self._sock.close()
            self._sock = factory()
            self._set_timeout(8)

            self._send(usbmux.build_connect(self.device_id))
            _, reply = usbmux.decode_message(self._recv_usbmux_message())
            if not usbmux.result_is_success(reply):
                raise HostError(
                    f"usbmux Connect failed: {usbmux.result_name(reply)}. If CONNREFUSED,"
                    " the XDisplay app is not open/foreground on the iPad, or the stock"
                    " Splashtop agent already owns the device — quit it and retry."
                )

            probe, hello, ready, extra = startup.host_startup_sequence()
            self._send(probe)
            if not startup.probe_reply_accepted(self._recv_exactly(4)):
                raise HostError("device rejected the byte-order probe")
            self._send(hello)
            self.client_dimensions = startup.parse_hello_ack(self._recv_exactly(16))
            self._send(ready)
            startup.parse_ready_ack(self._recv_exactly(16))
            self._send(extra)
            header = self._recv_exactly(4)
            body = self._recv_exactly(startup.extra_data_length(header))
            self.diff_jpeg = startup.diff_jpeg_enabled(body)
        except (usbmux.UsbmuxError, startup.StartupError) as exc:  # e.g. unplugged: no device
            raise HostError(str(exc)) from exc
        except (TimeoutError, OSError) as exc:
            raise HostError(
                f"handshake stalled ({exc}). The app only shakes hands once per session —"
                " reopen Wired XDisplay on the device and make sure the stock agent is quit."
            ) from exc
        # After an unplug usbmux can leave the socket half-open; without a deadline a
        # send then blocks forever and the disconnect is never noticed.
        self._set_timeout(3)
        return self.client_dimensions

    def _set_timeout(self, t) -> None:
        setter = getattr(self._sock, "settimeout", None)
        if setter is not None:
            setter(t)

    # -- the M0 loop ------------------------------------------------------

    def run(self, *, frames: int | None = None, stop=None):
        """Stream until `frames` are sent, `stop` (a threading.Event) is set, or the link drops."""
        if self._sock is None:
            raise HostError("not connected")
        w, h = self.client_dimensions
        self.source.set_target(w, h)

        fps = self._current_fps()
        interval = 1.0 / fps
        next_t = time.monotonic()
        announced_size: tuple[int, int] | None = None
        last_payload: bytes | None = None
        last_send_at = 0.0
        sent = 0
        # Per-second throughput window, so we can measure the M0 baseline.
        win_start = time.monotonic()
        win_frames = win_bytes = win_iters = 0
        win_enc = 0.0
        while (frames is None or sent < frames) and not (stop and stop.is_set()):
            t0 = time.monotonic()
            payload = self.source.next_payload()  # capture + JPEG encode
            win_enc += time.monotonic() - t0
            win_iters += 1
            now = time.monotonic()
            changed = payload != last_payload
            keepalive_due = now - last_send_at >= self.keepalive_s
            if changed or keepalive_due:
                size = getattr(self.source, "frame_size", None)
                if self.reconfig and size is not None and size != announced_size:
                    # Tell the device the new frame size, as the stock agent's
                    # SendReconfigVideo does. Decoded from SWXDAgent.exe; HASHI never
                    # saw it on the wire, so --no-reconfig turns it off.
                    self._send(stream.encode_reconfig_video(*size))
                    announced_size = size
                    print(f"  frame size {size[0]}x{size[1]} announced to the device")
                record = stream.encode_image_record(payload)
                self._send(record)
                last_payload = payload
                last_send_at = now
                sent += 1
                win_frames += 1
                win_bytes += len(record)
            self._discard_inbound()  # M0: no input injection yet
            if now - win_start >= 1.0:
                dt = now - win_start
                print(
                    f"  {sent} sent | {win_frames / dt:.1f} fps | "
                    f"{win_bytes / dt / 1e6:.1f} MB/s | "
                    f"capture+encode {1000 * win_enc / max(win_iters, 1):.1f} ms"
                )
                win_start, win_frames, win_bytes, win_iters, win_enc = now, 0, 0, 0, 0.0
                new_fps = self._current_fps()
                if new_fps != fps:
                    print(f"  rate {fps} -> {new_fps} fps")
                    fps, interval = new_fps, 1.0 / new_fps
            next_t += interval
            delay = next_t - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            else:
                next_t = time.monotonic()
        return sent

    def _current_fps(self) -> int:
        if self.fps > 0:
            return self.fps
        hz = getattr(self.source, "refresh_hz", lambda: None)()
        return hz or 60

    # -- socket helpers (same contract as HASHI) --------------------------

    def _send(self, data: bytes) -> None:
        self._sock.sendall(data)

    def _recv_exactly(self, count: int) -> bytes:
        chunks, remaining = [], count
        while remaining > 0:
            chunk = self._sock.recv(remaining)
            if not chunk:
                raise HostError(f"connection closed after {count - remaining}/{count} bytes")
            chunks.append(chunk)
            remaining -= len(chunk)
        return b"".join(chunks)

    def _recv_usbmux_message(self) -> bytes:
        header = self._recv_exactly(usbmux.USBMUX_HEADER_LEN)
        length, _, _, _ = usbmux.decode_header(header)
        return header + self._recv_exactly(length - usbmux.USBMUX_HEADER_LEN)

    def _discard_inbound(self) -> None:
        """Read and drop any buffered input (type-7 touch). M0 ignores it."""
        sock = self._sock
        settimeout = getattr(sock, "settimeout", None)
        if settimeout is None:
            return
        previous = sock.gettimeout()
        settimeout(0)
        try:
            sock.recv(65536)
        except (BlockingIOError, TimeoutError):
            pass
        finally:
            settimeout(previous)

    def close(self) -> None:
        try:
            if self.source is not None:
                self.source.close()
        finally:
            if self._sock is not None:
                self._sock.close()
                self._sock = None


def run_auto(args, stop=None, status=None) -> int:
    """Wait for the device, show the virtual monitor only while it is connected, repeat.

    The device app accepts one handshake per session; after an unplug or app restart it
    waits for a fresh one, so each loop is a brand-new session.
    `stop` (threading.Event) ends it cleanly; `status(state, text)` reports
    "waiting" / "connected" for a UI.
    """
    import threading

    stop = stop or threading.Event()
    status = status or (lambda state, text: None)
    status("waiting", "Waiting for the device with XDisplay open")
    if vdd_off():
        print("virtual display off until the device connects.")
    waiting_shown = False
    try:
        while not stop.is_set():
            host = M0Host(None, fps=args.fps, reconfig=not args.no_reconfig)
            try:
                w, h = host.connect()
            except HostError as exc:
                host.close()
                if not waiting_shown:
                    print(f"waiting for the device with XDisplay open... ({str(exc).split('.')[0]})")
                    waiting_shown = True
                stop.wait(2)
                continue
            waiting_shown = False
            try:
                name = vdd_on()
                host.source = WindowsScreenSource(quality=args.quality, cursor=not args.no_cursor,
                                                  output=name)
                print(f"connected ({w}x{h}); virtual display {name} on. streaming.")
                status("connected", f"Extending to the device ({name})")
                host.run(stop=stop)
            except (ConnectionError, OSError, HostError) as exc:
                print(f"device disconnected ({exc}).")
            finally:
                host.close()
                if vdd_off():
                    print("virtual display off.")
                status("waiting", "Waiting for the device with XDisplay open")
    except KeyboardInterrupt:
        print("\nstopped.")
    finally:
        vdd_off()
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="CTML host: extend this PC onto a Splashtop Wired XDisplay device")
    p.add_argument("--fps", type=int, default=0,
                   help="send rate; 0 (default) follows the monitor's refresh rate set in Windows")
    p.add_argument("--no-reconfig", action="store_true",
                   help="don't send the video-config message when the resolution changes")
    p.add_argument("--quality", type=int, default=75)
    p.add_argument("--no-cursor", action="store_true", help="do not composite the pointer")
    p.add_argument("--output", type=int, default=None,
                   help="stream this DXGI output once (0=primary; see --list-outputs). Default: auto mode, "
                        "the virtual display shown only while the device is connected, reconnecting forever")
    p.add_argument("--list-outputs", action="store_true", help="list capturable monitors and exit")
    p.add_argument("--frames", type=int, default=None, help="stop after N frames (default: run forever)")
    args = p.parse_args(argv)
    sys.stdout.reconfigure(line_buffering=True)  # don't lose status lines if killed
    if args.list_outputs:
        import dxcam

        print(dxcam.output_info())
        return 0
    if args.output is None:
        return run_auto(args)

    source = WindowsScreenSource(quality=args.quality, cursor=not args.no_cursor, output=args.output)
    host = M0Host(source, fps=args.fps, reconfig=not args.no_reconfig)
    try:
        w, h = host.connect()
        print(f"connected. iPad client resolution: {w}x{h}")
        if host.diff_jpeg:
            print(
                "WARNING: the iPad enabled diff_jpeg. M0 sends FULL frames anyway.\n"
                "         If the iPad shows nothing or garbage, that is the signal we\n"
                "         must reverse-engineer the diff-frame format (DESIGN.md M2)."
            )
        else:
            print("diff_jpeg not enabled — full JPEG frames should render.")
        rate = f"{args.fps} fps" if args.fps else f"monitor refresh ({host._current_fps()} Hz now)"
        print(f"streaming at {rate}, quality {args.quality}. Ctrl+C to stop.")
        host.run(frames=args.frames)
    except KeyboardInterrupt:
        print("\nstopped.")
    except HostError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    except ConnectionError as exc:
        print(f"device disconnected ({exc}). The app was closed, the device locked,"
              " or the cable dropped; reopen XDisplay and run again.", file=sys.stderr)
        return 1
    finally:
        host.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
