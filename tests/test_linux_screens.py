"""MutterScreens: one virtual monitor per device, kept while its device stays."""

import os
import tempfile
import unittest
from unittest import mock

import layouts
from linux_screens import MutterScreens


class FakeMonitor:
    def __init__(self, node_id):
        self.node_id = node_id
        self.closed = False

    def close(self):
        self.closed = True


class FakeDisplay:
    """Mutter's monitors: connector -> {x, y, width, height, hz}, and what was applied."""

    def __init__(self, refuse=None):
        self.monitors = {}
        self.arranged = []  # (real layout, {connector: wanted layout or None}) per call
        self.refuse = refuse  # a layout the display will not take

    def connectors(self):
        return set(self.monitors)

    def new_connector(self, before):
        return (set(self.monitors) - before).pop()

    def current(self, connector):
        return self.monitors.get(connector)

    def arrange(self, real, wanted):
        self.arranged.append((real, dict(wanted)))
        if self.refuse is not None and self.refuse in wanted.values():
            raise OSError("would overlap")
        for connector, layout in wanted.items():
            if layout:
                self.monitors[connector] = dict(layout)


class FakeMutter:
    """Opens numbered monitors; `fail_from` makes the n-th and later opens fail."""

    def __init__(self, display=None, fail_from=None):
        self.opened = []
        self.fail_from = fail_from
        self.display = display or FakeDisplay()

    def open(self):
        if self.fail_from is not None and len(self.opened) >= self.fail_from:
            raise OSError("no more virtual monitors")
        monitor = FakeMonitor(len(self.opened) + 1)
        self.opened.append(monitor)
        self.display.monitors[f"Meta-{monitor.node_id - 1}"] = {
            "x": 3000 + 100 * monitor.node_id, "y": 0, "width": 2048, "height": 1536, "hz": 60}
        return monitor


class FakeLayout:
    def __init__(self):
        self.saved = 0
        self.restored = 0

    def config(self):
        return "REAL"

    def save(self):
        self.saved += 1

    def restore(self):
        self.restored += 1


class FakeFlicker:
    def __init__(self):
        self.running = False
        self.starts = 0

    def start(self):
        self.running = True
        self.starts += 1

    def stop(self):
        self.running = False


def screens(**kw):
    mutter, layout = FakeMutter(**kw), FakeLayout()
    s = MutterScreens(mutter, layout, FakeFlicker(), mutter.display)
    return s, mutter, layout


class MutterScreensTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(layouts, "_MODE_FILE", os.path.join(folder.name, "vdd_mode.json"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_nothing_connected_touches_nothing(self):
        s, mutter, layout = screens()
        self.assertEqual(s.sync([]), {})
        self.assertEqual((mutter.opened, layout.saved, layout.restored), ([], 0, 0))

    def test_one_monitor_per_device_and_the_layout_is_saved_once(self):
        s, mutter, layout = screens()
        names = s.sync(["a", "b"])
        self.assertEqual(set(names), {"a", "b"})
        self.assertEqual(len(mutter.opened), 2)
        self.assertEqual(layout.saved, 1)

    def test_a_staying_device_keeps_its_monitor(self):
        s, mutter, _ = screens()
        s.sync(["a"])
        first = mutter.opened[0]
        s.sync(["a", "b"])
        self.assertFalse(first.closed)
        self.assertEqual(len(mutter.opened), 2)

    def test_a_leaving_device_loses_only_its_monitor(self):
        s, mutter, layout = screens()
        s.sync(["a", "b"])
        s.sync(["b"])
        self.assertEqual([m.closed for m in mutter.opened], [True, False])
        self.assertEqual(layout.restored, 0)

    def test_the_layout_comes_back_when_the_last_one_goes(self):
        s, mutter, layout = screens()
        s.sync(["a"])
        s.sync([])
        self.assertTrue(mutter.opened[0].closed)
        self.assertEqual(layout.restored, 1)
        s.sync(["a"])  # and a later device saves it afresh
        self.assertEqual(layout.saved, 2)

    def test_a_device_that_cannot_get_a_monitor_is_left_out(self):
        s, _, _ = screens(fail_from=1)
        self.assertEqual(list(s.sync(["a", "b"])), ["a"])

    def test_no_monitor_at_all_is_an_error(self):
        s, _, layout = screens(fail_from=0)
        with self.assertRaises(OSError):
            s.sync(["a"])
        self.assertEqual(layout.restored, 1)  # nothing was left half done

    def test_the_repaint_helper_runs_only_while_a_monitor_exists(self):
        s, _, _ = screens()
        flicker = s._flicker
        s.sync(["a"])
        s.sync(["a", "b"])
        self.assertEqual((flicker.running, flicker.starts), (True, 1))
        s.sync(["b"])
        self.assertTrue(flicker.running)
        s.sync([])
        self.assertFalse(flicker.running)

    def test_every_change_sets_the_whole_arrangement_ourselves(self):
        s, mutter, _ = screens()
        s.sync(["a"])
        s.sync(["a", "b"])
        self.assertEqual([(r, sorted(w)) for r, w in mutter.display.arranged],
                         [("REAL", ["Meta-0"]), ("REAL", ["Meta-0", "Meta-1"])])
        self.assertIsNone(mutter.display.arranged[1][1]["Meta-1"])  # nothing remembered for b yet

    def test_a_returning_device_gets_its_size_and_place_back(self):
        s, mutter, _ = screens()
        s.sync(["a"])
        mutter.display.monitors["Meta-0"].update(x=10, y=20, width=1280, height=720)
        s.sync([])  # unplugged: what the user set is saved
        s.sync(["a"])
        self.assertEqual(mutter.display.arranged[-1],
                         ("REAL", {"Meta-1": {"x": 10, "y": 20, "width": 1280, "height": 720, "hz": 60}}))

    def test_each_device_gets_back_its_own_layout(self):
        s, mutter, _ = screens()
        s.sync(["a", "b"])
        mutter.display.monitors["Meta-1"].update(width=1024, height=768)
        s.sync([])
        s.sync(["b"])
        wanted = mutter.display.arranged[-1][1]
        self.assertEqual(wanted["Meta-2"]["width"], 1024)

    def test_a_layout_the_display_refuses_falls_back_to_defaults(self):
        s, mutter, _ = screens()
        s.sync(["a"])
        bad = dict(mutter.display.monitors["Meta-0"], x=-5000)
        mutter.display.monitors["Meta-0"].update(x=-5000)
        s.sync([])
        mutter.display.refuse = mutter.display.monitors["Meta-0"]
        s.sync(["a"])  # must not raise
        self.assertEqual(mutter.display.arranged[-1][1], {"Meta-1": None})

    def test_names_identify_the_monitor_to_capture(self):
        s, mutter, _ = screens()
        names = s.sync(["a", "b"])
        self.assertEqual(s.node_id(names["b"]), mutter.opened[1].node_id)


if __name__ == "__main__":
    unittest.main()
