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
import os
import signal
import sys
import time

# HASHI's pure codecs — byte-exact, derived from the same SWXDAgent.exe.
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "vendor", "hashi", "python"))
import hashi_startup as startup  # noqa: E402
import hashi_stream as stream  # noqa: E402
import hashi_usbmux as usbmux  # noqa: E402
from pointer_input import InputReader  # noqa: E402

RESOLUTION = 0x70  # the device's event for "my screen is now this size"

#: Apple Mobile Device Service speaks the usbmux protocol here on Windows.
WINDOWS_USBMUX_HOST = "127.0.0.1"
WINDOWS_USBMUX_PORT = 27015
LINUX_USBMUX_PATH = "/var/run/usbmuxd"


class HostError(RuntimeError):
    pass


class M0Host:
    def __init__(self, source, *, fps: int = 0, keepalive_s: float = 1.0,
                 reconfig: bool = True) -> None:
        self.source = source
        #: 0 = follow the captured monitor's refresh rate (re-read every second).
        self.fps = fps
        self.reconfig = reconfig
        self.keepalive_s = keepalive_s
        self._sock = None
        self._input = InputReader()
        self.on_resolution = None  # (width, height): the device was turned
        self.device_id: int | None = None
        self.client_dimensions: tuple[int, int] | None = None
        self.diff_jpeg = False
        self.label = ""  # prefixes the rate lines when several devices stream

    # -- transport: Apple's usbmux is TCP on Windows, a Unix socket on Linux --

    @staticmethod
    def _socket_factory():
        import socket

        windows = sys.platform == "win32"
        where = (WINDOWS_USBMUX_HOST, WINDOWS_USBMUX_PORT) if windows else LINUX_USBMUX_PATH
        s = socket.socket(socket.AF_INET if windows else socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            s.connect(where)
        except OSError as exc:
            s.close()
            hint = ("Is Apple Mobile Device Service running? Install/repair iTunes or the Apple"
                    " Devices app." if windows else
                    "usbmuxd starts when an Apple device is plugged in.")
            raise HostError(f"cannot reach usbmux at {where} ({exc}). {hint}") from exc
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
            self._read_input()
            if now - win_start >= 1.0:
                dt = now - win_start
                print(
                    f"  {self.label}{sent} sent | {win_frames / dt:.1f} fps | "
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

    def _read_input(self) -> None:
        """Pass the device's pointer events, if any have arrived, to the screen. Never blocks."""
        sock = self._sock
        settimeout = getattr(sock, "settimeout", None)
        if settimeout is None:
            return
        previous = sock.gettimeout()
        settimeout(0)
        try:
            data = sock.recv(65536)
        except (BlockingIOError, TimeoutError):
            data = b""
        finally:
            settimeout(previous)
        pointer = getattr(self.source, "pointer", None)
        for code, x, y in self._input.feed(data):
            if code == RESOLUTION:
                if self.on_resolution is not None:
                    self.on_resolution(x, y)
            elif pointer is not None:
                pointer(code, x, y)

    def close(self) -> None:
        try:
            if self.source is not None:
                self.source.close()
        finally:
            if self._sock is not None:
                self._sock.close()
                self._sock = None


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
        from sessions import run_auto  # sessions builds on this module

        # Stop cleanly (monitors removed, layout restored) on Ctrl-C, kill, or when started in the
        # background, where SIGINT would otherwise be ignored.
        for sig in (signal.SIGINT, signal.SIGTERM):
            signal.signal(sig, signal.default_int_handler)

        return run_auto(args)

    from windows_capture import WindowsScreenSource

    source = WindowsScreenSource(quality=args.quality, cursor=not args.no_cursor, output=args.output)
    host = M0Host(source, fps=args.fps, reconfig=not args.no_reconfig)
    try:
        w, h = host.connect()
        print(f"connected. iPad client resolution: {w}x{h}")
        if host.diff_jpeg:
            print(
                "WARNING: the iPad enabled diff_jpeg. M0 sends FULL frames anyway.\n"
                "         If the iPad shows nothing or garbage, that is the signal we\n"
                "         must reverse-engineer the diff-frame format."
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
