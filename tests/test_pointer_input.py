"""Touch input from the device: parsing its records, and injecting them on Linux and Windows."""

import struct
import unittest

from linux_screens import MutterPointer
from m0_host import M0Host
from pointer_input import InputReader
from tests.fakes import FakeSocket, FakeSource, connect_ok, device_list, handshake_replies
from windows_input import WindowsPointer

DOWN, UP, MOVE = 5, 6, 10


def be_event(code, x, y):  # type 7: big-endian, as the app sends after a type-5 hello
    return bytes([7, 0, 0, 12]) + struct.pack(">III", code, x, y)


def le_event(code, x, y):  # type 3: little-endian
    return bytes([3, 12, 0, 0]) + struct.pack("<III", code, x, y)


class InputReaderTest(unittest.TestCase):
    def test_reads_both_byte_orders(self):
        reader = InputReader()
        self.assertEqual(reader.feed(be_event(DOWN, 1000, 700) + le_event(UP, 3, 2)),
                         [(DOWN, 1000, 700), (UP, 3, 2)])

    def test_a_record_split_across_reads(self):
        reader, data = InputReader(), be_event(MOVE, 10, 20)
        self.assertEqual(reader.feed(data[:6]), [])
        self.assertEqual(reader.feed(data[6:]), [(MOVE, 10, 20)])

    def test_skips_keepalive_echoes_and_handshake_answers(self):
        echo = b"\x04\x00\x00\x00"
        hello_answer = bytes([5, 0, 0, 12]) + struct.pack(">III", 2, 1024, 768)
        data = echo + hello_answer + be_event(DOWN, 1, 2) + echo
        self.assertEqual(InputReader().feed(data), [(DOWN, 1, 2)])


class HostInputTest(unittest.TestCase):
    def test_events_from_the_device_reach_the_screen(self):
        source = FakeSource()
        sockets = iter([FakeSocket(device_list(3)),
                        FakeSocket(connect_ok() + handshake_replies(1024, 768, False)
                                   + be_event(DOWN, 100, 200))])
        host = M0Host(source, fps=1000)
        host.connect(socket_factory=lambda: next(sockets))
        host.run(frames=1)
        self.assertEqual(source.pointer_events, [(DOWN, 100, 200)])


class MutterPointerTest(unittest.TestCase):
    def make(self, size=(1024, 768)):
        calls = []
        return MutterPointer(lambda method, args: calls.append((method, args)), "/stream/1",
                             lambda: size), calls

    def test_press_moves_first_then_clicks(self):
        pointer, calls = self.make()
        pointer.handle(DOWN, 100, 200)
        self.assertEqual(calls, [("NotifyPointerMotionAbsolute", ("/stream/1", 100.0, 200.0)),
                                 ("NotifyPointerButton", (0x110, True))])

    def test_release_and_move(self):
        pointer, calls = self.make()
        pointer.handle(UP, 5, 6)
        pointer.handle(MOVE, 7, 8)
        self.assertEqual([c[0] for c in calls],
                         ["NotifyPointerMotionAbsolute", "NotifyPointerButton", "NotifyPointerMotionAbsolute"])
        self.assertEqual(calls[1][1], (0x110, False))

    def test_right_button_press_and_release(self):
        pointer, calls = self.make()
        pointer.handle(8, 5, 6)
        pointer.handle(9, 5, 6)
        self.assertEqual([c[1] for c in calls if c[0] == "NotifyPointerButton"],
                         [(0x111, True), (0x111, False)])

    def test_a_drag_past_the_edge_is_clamped(self):
        pointer, calls = self.make()
        pointer.handle(MOVE, 5000, -3)
        self.assertEqual(calls, [("NotifyPointerMotionAbsolute", ("/stream/1", 1024.0, 0.0))])

    def test_a_session_that_has_gone_does_not_kill_the_stream(self):
        def gone(method, args):
            raise RuntimeError("Object does not exist at path")

        pointer = MutterPointer(gone, "/stream/1", lambda: (1024, 768))
        pointer.handle(DOWN, 1, 1)  # must not raise: the monitor may be closing while a touch arrives

    def test_nothing_before_the_first_frame(self):
        pointer, calls = self.make(size=None)
        pointer.handle(DOWN, 1, 1)
        self.assertEqual(calls, [])


class WindowsPointerTest(unittest.TestCase):
    def make(self):
        sent = []
        pointer = WindowsPointer(lambda: {"x": 1536, "y": 1440, "width": 1024, "height": 768},
                                 lambda: (0, 0, 2560, 2208), sent.append)
        return pointer, sent

    MOVE_FLAGS = 0x0001 | 0x4000 | 0x8000  # MOVE | VIRTUALDESK | ABSOLUTE

    def test_press_is_a_positioned_move_then_the_button(self):
        pointer, sent = self.make()
        pointer.handle(DOWN, 100, 200)
        self.assertEqual(sent, [[(41880, 48676, self.MOVE_FLAGS), (0, 0, 0x0002)]])

    def test_release_and_move(self):
        pointer, sent = self.make()
        pointer.handle(UP, 100, 200)
        pointer.handle(MOVE, 100, 200)
        self.assertEqual(sent, [[(41880, 48676, self.MOVE_FLAGS), (0, 0, 0x0004)],
                                [(41880, 48676, self.MOVE_FLAGS)]])

    def test_a_hold_is_a_right_click(self):
        pointer, sent = self.make()
        pointer.handle(8, 100, 200)
        pointer.handle(9, 100, 200)
        self.assertEqual(sent, [[(41880, 48676, self.MOVE_FLAGS), (0, 0, 0x0008)],
                                [(41880, 48676, self.MOVE_FLAGS), (0, 0, 0x0010)]])

    def test_a_monitor_that_is_gone_is_ignored(self):
        sent = []
        WindowsPointer(lambda: None, lambda: (0, 0, 2560, 2208), sent.append).handle(DOWN, 1, 1)
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
