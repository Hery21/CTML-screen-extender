"""M0Host against a scripted device: handshake, framing, and failure handling.

The protocol codecs are tested in vendor/hashi; these cover our glue.
"""

import unittest

import hashi_framing as framing
import hashi_startup as startup
import hashi_stream as stream
import hashi_usbmux as usbmux

from m0_host import HostError, M0Host
from tests.fakes import FAKE_JPEG, FakeSocket, FakeSource, connect_ok, device_list, handshake_replies

RAW_W, RAW_H = 1366, 1026  # connect() aligns these to a multiple of 4


def connected_host(diff_jpeg=False, reconfig=True):
    sockets = iter([FakeSocket(device_list(3)),
                    FakeSocket(connect_ok() + handshake_replies(RAW_W, RAW_H, diff_jpeg))])
    stream_socket = []
    host = M0Host(FakeSource(), fps=1000, reconfig=reconfig)  # high fps: run() never sleeps

    def factory():
        sock = next(sockets)
        stream_socket.append(sock)
        return sock

    dims = host.connect(socket_factory=factory)
    return host, dims, stream_socket[-1]


class HandshakeTest(unittest.TestCase):
    def test_returns_aligned_client_dimensions(self):
        _, dims, _ = connected_host()
        self.assertEqual(dims, (startup.align_client_dimension(RAW_W),
                                startup.align_client_dimension(RAW_H)))

    def test_records_whether_device_enabled_diff_jpeg(self):
        for enabled in (False, True):
            with self.subTest(diff_jpeg=enabled):
                host, _, _ = connected_host(diff_jpeg=enabled)
                self.assertIs(host.diff_jpeg, enabled)

    def test_no_device_attached_is_a_host_error(self):
        # auto mode treats HostError as "keep waiting"; anything else would crash it
        host = M0Host(None, fps=1000)
        with self.assertRaises(HostError):
            host.connect(socket_factory=lambda: FakeSocket(device_list()))


class ChosenDeviceTest(unittest.TestCase):
    def test_connects_to_the_device_with_the_given_serial(self):
        sockets = iter([FakeSocket(device_list(3, 7)),
                        FakeSocket(connect_ok() + handshake_replies(RAW_W, RAW_H, False))])
        host = M0Host(FakeSource(), fps=1000)
        host.connect(socket_factory=lambda: next(sockets), serial="serial-7")
        self.assertEqual(host.device_id, 7)

    def test_unknown_serial_is_a_host_error(self):
        host = M0Host(None, fps=1000)
        with self.assertRaises(HostError):
            host.connect(socket_factory=lambda: FakeSocket(device_list(3)), serial="gone")

    def test_lists_usb_serials_only(self):
        wifi = {"DeviceID": 9, "Properties": {"SerialNumber": "wifi", "ConnectionType": "Network"}}
        usb = {"DeviceID": 3, "Properties": {"SerialNumber": "serial-3", "ConnectionType": "USB"}}
        reply = usbmux.encode_message({"MessageType": "DeviceList", "DeviceList": [usb, wifi]}, tag=1)
        self.assertEqual(M0Host.list_serials(lambda: FakeSocket(reply)), ["serial-3"])


class StreamTest(unittest.TestCase):
    def sent_records(self, reconfig):
        host, _, sock = connected_host(reconfig=reconfig)
        before = len(sock.sent)  # handshake bytes are not TLV image framing
        self.assertEqual(host.run(frames=1), 1)
        return framing.parse_records(bytes(sock.sent[before:]))

    def test_announces_frame_size_once_before_first_image(self):
        records = self.sent_records(reconfig=True)
        self.assertEqual([r.tag for r in records], [startup.TYPE_CONTROL, startup.TYPE_IMAGE])
        self.assertEqual(records[0].payload, stream.encode_reconfig_video(*FakeSource.frame_size)[4:])
        self.assertEqual(records[1].payload, FAKE_JPEG)

    def test_no_reconfig_sends_only_the_image(self):
        records = self.sent_records(reconfig=False)
        self.assertEqual([r.tag for r in records], [startup.TYPE_IMAGE])
        self.assertEqual(records[0].payload, FAKE_JPEG)


if __name__ == "__main__":
    unittest.main()
