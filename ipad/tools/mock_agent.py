#!/usr/bin/env python3
"""Mock XDisplay PC agent: speaks the iPad app's protocol (see docs/protocol.md).

Connects to the iPad's port 6789 (over USB via usbmux, or plain TCP through
e.g. `iproxy 6789 6789`), does the handshake, streams JPEG files as frames,
sends keepalives, and prints every control packet the iPad sends back.

  python mock_agent.py --jpeg frames/            # usbmux, first device
  python mock_agent.py --tcp 127.0.0.1:6789 --jpeg a.jpg --fps 30
  python mock_agent.py --big-endian ...          # use packet types 5..7
  python mock_agent.py --selftest                # fake iPad on loopback, no device

Stdlib only.
"""
import argparse
import os
import plistlib
import socket
import struct
import sys
import threading
import time

PORT = 6789
T_HS, T_FRAME, T_CTRL, T_KEEPALIVE = 1, 2, 3, 4
HS_HELLO, HS_HELLO_ACK, HS_PING, HS_PONG, HS_REJECT = 1, 2, 0xFE, 0xFF, 0xFD
EVENTS = {0x70: "resolution", 5: "left-down", 6: "left-up", 8: "right-down",
          9: "right-up", 0x0A: "move", 0x8B: "move-rel", 0x0B: "scroll"}


# ---------- framing ----------

def pack(ptype, payload, big):
    """Header = type byte + 24-bit length; types 5..7 are the big-endian twins of 1..3."""
    n = len(payload)
    if n >= 1 << 24:
        raise ValueError("payload too large for 24-bit length")
    if big and ptype != T_KEEPALIVE:
        return bytes([ptype + 4]) + n.to_bytes(3, "big") + payload
    return bytes([ptype]) + n.to_bytes(3, "little") + payload


def recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("peer closed")
        buf += chunk
    return bytes(buf)


def read_packet(sock):
    """Return (base_type, big_endian, payload)."""
    h = recv_exact(sock, 4)
    t = h[0]
    big = t >= 5
    n = int.from_bytes(h[1:], "big" if big else "little")
    return (t - 4 if big else t), big, recv_exact(sock, n)


def u32s(payload, big, count):
    return struct.unpack((">" if big else "<") + "I" * count, payload[:4 * count])


# ---------- usbmux (Apple Mobile Device Service / usbmuxd) ----------

def _mux_socket():
    if sys.platform == "win32":
        return socket.create_connection(("127.0.0.1", 27015), timeout=5)
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(5)
    s.connect("/var/run/usbmuxd")
    return s


def _mux_request(sock, msg, tag):
    body = plistlib.dumps(dict(msg, ClientVersionString="mock_agent", ProgName="mock_agent"))
    sock.sendall(struct.pack("<IIII", 16 + len(body), 1, 8, tag) + body)
    length, _ver, _type, _tag = struct.unpack("<IIII", recv_exact(sock, 16))
    return plistlib.loads(recv_exact(sock, length - 16))


def usbmux_connect(port, udid=None):
    with _mux_socket() as s:
        devices = _mux_request(s, {"MessageType": "ListDevices"}, 1).get("DeviceList", [])
    devices = [d for d in devices if d.get("Properties", {}).get("ConnectionType", "USB") == "USB"]
    if udid:
        devices = [d for d in devices if d["Properties"].get("SerialNumber") == udid]
    if not devices:
        raise SystemExit("no USB iOS device found (is iTunes / Apple Devices installed and the iPad trusted?)")
    dev = devices[0]
    s = _mux_socket()
    port_be = ((port & 0xFF) << 8) | (port >> 8)  # usbmux wants the port in network order
    r = _mux_request(s, {"MessageType": "Connect", "DeviceID": dev["DeviceID"], "PortNumber": port_be}, 2)
    if r.get("Number", -1) != 0:
        s.close()
        raise SystemExit(f"usbmux Connect failed (result {r.get('Number')}): is the XDisplay app open on the iPad?")
    s.settimeout(None)
    print(f"connected via usbmux to {dev['Properties'].get('SerialNumber', dev['DeviceID'])}:{port}")
    return s


# ---------- agent ----------

def load_frames(path):
    files = ([os.path.join(path, f) for f in sorted(os.listdir(path))
              if f.lower().endswith((".jpg", ".jpeg"))] if os.path.isdir(path) else [path])
    frames = [open(f, "rb").read() for f in files]
    for f, b in zip(files, frames):
        if not b.startswith(b"\xff\xd8"):
            raise SystemExit(f"not a JPEG: {f}")
    if not frames:
        raise SystemExit(f"no .jpg files in {path}")
    return frames


def handshake(sock, big):
    sock.sendall(pack(T_HS, struct.pack(">I" if big else "<I", HS_HELLO), big))
    while True:
        t, rbig, p = read_packet(sock)
        if t == T_HS:
            code, w, h = u32s(p, rbig, 3)
            if code != HS_HELLO_ACK:
                raise ConnectionError(f"handshake rejected: code {code:#x}")
            return w, h
        print(f"ignoring type {t} before handshake reply")


def control_reader(sock, log, stop):
    try:
        while not stop.is_set():
            t, big, p = read_packet(sock)
            if t == T_CTRL:
                ev, x, y = struct.unpack((">" if big else "<") + "Iii", p[:12])
                log(EVENTS.get(ev, f"event-{ev:#x}"), x, y)
            elif t == T_KEEPALIVE:
                pass  # iPad's 4-byte keepalive echo
            else:
                log(f"type-{t}", len(p), 0)
    except (ConnectionError, OSError) as e:
        if not stop.is_set():
            print(f"connection ended: {e}")
        stop.set()


def run_agent(sock, frames, fps, big, seconds=None, log=None):
    log = log or (lambda name, x, y: print(f"  <- {name:11s} {x:6d} {y:6d}"))
    w, h = handshake(sock, big)
    print(f"handshake ok: iPad wants {w}x{h}")
    stop = threading.Event()
    threading.Thread(target=control_reader, args=(sock, log, stop), daemon=True).start()
    start = last_sent = time.monotonic()
    i = 0
    try:
        while not stop.is_set() and (seconds is None or time.monotonic() - start < seconds):
            if frames:
                sock.sendall(pack(T_FRAME, frames[i % len(frames)], big))
                i += 1
                time.sleep(1 / fps)
            else:
                time.sleep(0.2)
            if time.monotonic() - last_sent > 5 and not frames:
                sock.sendall(pack(T_KEEPALIVE, b"", big))  # iPad drops us after 10 s of silence
                last_sent = time.monotonic()
    finally:
        stop.set()
        sock.close()
    print(f"sent {i} frames")
    return w, h, i


# ---------- self-test: fake iPad written from the spec ----------

def fake_ipad(server, width, height, received, done):
    conn, _ = server.accept()
    with conn:
        try:
            while True:
                t, big, p = read_packet(conn)
                fmt = ">" if big else "<"
                if t == T_HS:
                    code = struct.unpack(fmt + "I", p[:4])[0]
                    reply = {HS_HELLO: (HS_HELLO_ACK, width, height), HS_PING: (HS_PONG, 0, 0)}
                    conn.sendall(pack(T_HS, struct.pack(fmt + "III", *reply.get(code, (HS_REJECT, 0, 0))), big))
                    conn.sendall(pack(T_CTRL, struct.pack(fmt + "Iii", 5, 10, 20), big))
                    conn.sendall(pack(T_CTRL, struct.pack(fmt + "Iii", 0x0B, 3, -4), big))
                elif t == T_FRAME:
                    received.append(p)
                elif t == T_KEEPALIVE:
                    conn.sendall(b"\x04\x00\x00\x00")
        except ConnectionError:
            pass
    done.set()


def selftest():
    jpeg = b"\xff\xd8" + bytes(range(256)) * 300 + b"\xff\xd9"  # 76 KB: length needs all 3 bytes
    for big in (False, True):
        server = socket.create_server(("127.0.0.1", 0))
        received, events, done = [], [], threading.Event()
        threading.Thread(target=fake_ipad, args=(server, 2048, 1536, received, done), daemon=True).start()
        sock = socket.create_connection(server.getsockname())
        w, h, sent = run_agent(sock, [jpeg], fps=200, big=big, seconds=0.3,
                               log=lambda n, x, y: events.append((n, x, y)))
        done.wait(2)
        server.close()
        assert (w, h) == (2048, 1536), (w, h)
        assert sent > 0 and len(received) == sent and all(r == jpeg for r in received), (sent, len(received))
        assert ("left-down", 10, 20) in events and ("scroll", 3, -4) in events, events
        assert pack(T_FRAME, b"ab", big)[:4] == (b"\x06\x00\x00\x02" if big else b"\x02\x02\x00\x00")
        print(f"selftest {'big' if big else 'little'}-endian: ok")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--jpeg", help="JPEG file or folder of .jpg frames (looped)")
    ap.add_argument("--fps", type=float, default=15)
    ap.add_argument("--tcp", metavar="HOST:PORT", help="plain TCP instead of usbmux (e.g. through iproxy)")
    ap.add_argument("--udid", help="pick a device by serial/UDID when several are attached")
    ap.add_argument("--big-endian", action="store_true", help="send packet types 5..7 (host2net)")
    ap.add_argument("--seconds", type=float, help="stop after this long")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    frames = load_frames(a.jpeg) if a.jpeg else []
    if a.tcp:
        host, port = a.tcp.rsplit(":", 1)
        sock = socket.create_connection((host, int(port)))
    else:
        sock = usbmux_connect(PORT, a.udid)
    run_agent(sock, frames, a.fps, a.big_endian, a.seconds)


if __name__ == "__main__":
    main()
