"""Screens: one monitor per device. ScreenSlot: capture that can pause under a live stream."""

import unittest

from m0_host import HostError
from screens import ScreenSlot, Screens
from tests.fakes import FakeSource


class FakeDisplay:
    """Holds what the driver and Windows would: monitors, where each sits, saved layouts."""

    def __init__(self, count=0, limit=8):
        self.limit = limit
        self.layouts = {}
        self.positions = {}
        self.off_calls = 0
        self._make(count)

    def _make(self, count):
        self.names = [f"M{i + 1}" for i in range(count)]
        self.positions = {}

    def find_vdds(self):
        return list(self.names)

    def enable_vdd(self):
        if not self.names:
            self._make(1)

    def set_vdd_count(self, n):
        self._make(min(n, self.limit))
        if n > self.limit:
            raise OSError("driver gave fewer monitors")

    def attach(self, name, layout):
        self.positions[name] = layout or {"x": 100 * int(name[1:]), "y": 0}

    def detach(self, name):
        self.positions.pop(name, None)

    def display_mode(self, name):
        return self.positions.get(name)

    def load_layouts(self):
        return dict(self.layouts)

    def save_layouts(self, layouts):
        self.layouts = dict(layouts)

    def vdd_off(self):
        self.off_calls += 1
        self._make(0)


class ScreensTest(unittest.TestCase):
    def test_one_monitor_per_device_in_order(self):
        display = FakeDisplay()
        self.assertEqual(Screens(display).sync(["a", "b"]), {"a": "M1", "b": "M2"})
        self.assertEqual(display.find_vdds(), ["M1", "M2"])

    def test_no_devices_switches_display_off(self):
        display = FakeDisplay(count=1)
        self.assertEqual(Screens(display).sync([]), {})
        self.assertEqual(display.off_calls, 1)

    def test_leftover_monitor_count_is_corrected(self):
        display = FakeDisplay(count=2)  # a crash left the driver at two
        Screens(display).sync(["a"])
        self.assertEqual(display.find_vdds(), ["M1"])

    def test_layout_follows_the_device_not_the_monitor(self):
        display = FakeDisplay()
        screens = Screens(display)
        screens.sync(["a", "b"])
        display.positions["M2"] = {"x": -1280, "y": 40}  # user drags b's screen
        screens.sync(["b"])
        self.assertEqual(display.positions["M1"], {"x": -1280, "y": 40})

    def test_layout_is_remembered_after_every_device_left(self):
        display = FakeDisplay()
        screens = Screens(display)
        screens.sync(["a"])
        display.positions["M1"] = {"x": 7, "y": 8}
        screens.sync([])
        screens.sync(["a"])
        self.assertEqual(display.positions["M1"], {"x": 7, "y": 8})

    def test_old_single_layout_goes_to_one_device_only(self):
        display = FakeDisplay()
        display.layouts = {"": {"x": 5, "y": 5}}
        Screens(display).sync(["a", "b"])
        self.assertEqual(display.positions["M1"], {"x": 5, "y": 5})
        self.assertNotEqual(display.positions["M2"], {"x": 5, "y": 5})
        self.assertNotIn("", display.layouts)

    def test_fewer_monitors_than_devices_serves_the_earlier(self):
        self.assertEqual(Screens(FakeDisplay(limit=1)).sync(["a", "b"]), {"a": "M1"})


class ScreenSlotTest(unittest.TestCase):
    def test_paused_slot_resends_last_frame(self):
        closed = []
        source = FakeSource()
        source.close = lambda: closed.append(True)
        slot = ScreenSlot()
        slot.resume(source)
        first = slot.next_payload()
        slot.pause()
        self.assertEqual(closed, [True])
        self.assertEqual(slot.next_payload(), first)
        self.assertEqual(slot.frame_size, FakeSource.frame_size)

    def test_slot_without_a_frame_raises(self):
        with self.assertRaises(HostError):
            ScreenSlot().next_payload()


if __name__ == "__main__":
    unittest.main()
