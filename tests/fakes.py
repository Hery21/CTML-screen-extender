"""Scripted stand-ins for the device side of usbmux and the screen source."""

import hashi_startup as startup
import hashi_usbmux as usbmux

FAKE_JPEG = b"\xff\xd8FAKEFRAME\xff\xd9"  # framing only needs non-empty bytes


class FakeSource:
    frame_size = (2208, 1244)

    def set_target(self, w, h):
        pass

    def __init__(self):
        self.pointer_events = []

    def next_payload(self):
        return FAKE_JPEG

    def pointer(self, code, x, y):
        self.pointer_events.append((code, x, y))

    def close(self):
        pass


class FakeSocket:
    """recv() replays a scripted byte queue; sends are captured."""

    def __init__(self, recv_bytes: bytes):
        self._recv = recv_bytes
        self.sent = bytearray()

    def sendall(self, data):
        self.sent.extend(data)

    def recv(self, n):
        chunk, self._recv = self._recv[:n], self._recv[n:]
        return chunk  # b"" once exhausted

    def settimeout(self, t):
        pass

    def gettimeout(self):
        return None

    def close(self):
        pass


def device_list(*device_ids: int) -> bytes:
    devices = [{"DeviceID": i, "Properties": {"ProductID": usbmux.IPAD_PRODUCT_ID,
                                              "ConnectionType": "USB", "SerialNumber": f"serial-{i}"}}
               for i in device_ids]
    return usbmux.encode_message({"MessageType": "DeviceList", "DeviceList": devices}, tag=1)


def connect_ok() -> bytes:
    return usbmux.encode_message({"MessageType": "Result", "Number": 0}, tag=14)


def handshake_replies(width: int, height: int, diff_jpeg: bool) -> bytes:
    body = b'{"diff_jpeg": true}' if diff_jpeg else b'{"diff_jpeg": false}'
    return (
        b"\x04\x00\x00\x00"                                             # byte-order probe reply
        + startup.encode_control(startup.MSG_HELLO_ACK, width, height)  # hello ack
        + startup.encode_control(startup.MSG_READY_ACK)                 # ready ack
        + startup.encode_header(startup.TYPE_CONTROL, len(body)) + body  # extra data
    )
