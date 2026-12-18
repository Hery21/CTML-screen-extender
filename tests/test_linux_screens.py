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

    def __init__(self):
        self.monitors = {}
        self.applied = []

    def connectors(self):
        return set(self.monitors)

    def new_connector(self, before):
        return (set(self.monitors) - before).pop()

    def current(self, connector):
        return self.monitors.get(connector)

    def apply(self, connector, layout):
        self.applied.append((connector, layout))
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

    def test_a_new_device_gets_mutters_defaults(self):
        s, mutter, _ = screens()
        s.sync(["a"])
        self.assertEqual(mutter.display.applied, [])

    def test_a_returning_device_gets_its_size_and_place_back(self):
        s, mutter, _ = screens()
        s.sync(["a"])
        mutter.display.monitors["Meta-0"].update(x=10, y=20, width=1280, height=720)
        s.sync([])  # unplugged: what the user set is saved
        s.sync(["a"])
        self.assertEqual(mutter.display.applied,
                         [("Meta-1", {"x": 10, "y": 20, "width": 1280, "height": 720, "hz": 60})])

    def test_each_device_gets_back_its_own_layout(self):
        s, mutter, _ = screens()
        s.sync(["a", "b"])
        mutter.display.monitors["Meta-1"].update(width=1024, height=768)
        s.sync(["b"])  # a leaves, b is saved too
        s.sync(["b", "a"])
        mutter.display.applied.clear()
        s.sync([])
        s.sync(["b"])
        self.assertEqual([c for c, _ in mutter.display.applied], ["Meta-3"])
        self.assertEqual(mutter.display.applied[0][1]["width"], 1024)

    def test_names_identify_the_monitor_to_capture(self):
        s, mutter, _ = screens()
        names = s.sync(["a", "b"])
        self.assertEqual(s.node_id(names["b"]), mutter.opened[1].node_id)


if __name__ == "__main__":
    unittest.main()
