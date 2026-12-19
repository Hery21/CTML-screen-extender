"""Reads the device's records off the byte stream and picks out its pointer events."""

import struct

CONTROL_TYPES = (3, 7)  # 3 little-endian, 7 big-endian: [type][length:3][event][x][y]
KEEPALIVE = 4  # the device echoes a bare 4-byte header
MAX_TYPE = 7


class InputReader:
    """feed() takes whatever bytes arrived and returns the (event, x, y) of each complete record.

    The device also answers the host's handshakes and keepalives; those are skipped by length.
    """

    def __init__(self) -> None:
        self._buf = bytearray()

    def feed(self, data: bytes) -> list[tuple[int, int, int]]:
        buf, events = self._buf, []
        buf += data
        while len(buf) >= 4:
            kind = buf[0]
            if kind == KEEPALIVE:
                del buf[:4]
                continue
            if not 1 <= kind <= MAX_TYPE:  # not a record: the stream is out of step, start over
                buf.clear()
                break
            big = kind > KEEPALIVE
            length = int.from_bytes(buf[1:4], "big" if big else "little")
            if len(buf) < 4 + length:
                break
            payload = bytes(buf[4:4 + length])
            del buf[:4 + length]
            if kind in CONTROL_TYPES and length >= 12:
                events.append(struct.unpack(">III" if big else "<III", payload[:12]))
        return events
