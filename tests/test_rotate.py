"""Turning the device turns its screen: the host reads the new size and swaps the monitor's orientation."""

import os
import tempfile
import threading
import unittest
from unittest import mock

import hashi_usbmux  # noqa: F401  (puts HASHI on the path)
import layouts
import linux_screens
from m0_host import M0Host
from pointer_input import InputReader
from screens import ScreenSlot
from sessions import Supervisor
from tests.fakes import FakeSocket, FakeSource, connect_ok, device_list, handshake_replies
from tests.test_linux_screens import screens
from tests.test_pointer_input import be_event

RESOLUTION = 0x70


class SizesTest(unittest.TestCase):
    def test_every_landscape_size_has_its_portrait_twin(self):
        for w, h in linux_screens.SIZES:
            if w > h:
                self.assertIn((h, w), linux_screens.SIZES, f"{w}x{h} has no portrait twin")


class MutterRotateTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(layouts, "_MODE_FILE", os.path.join(folder.name, "vdd_mode.json"))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.s, self.mutter, _ = screens()
        self.s.sync(["a"])
        self.display = self.mutter.display

    def test_a_landscape_monitor_turns_portrait_where_it_is(self):
        before = self.display.monitors["Meta-0"]
        self.assertFalse(self.s.portrait("a"))
        self.assertTrue(self.s.rotate("a", True))
        now = self.display.monitors["Meta-0"]
        self.assertEqual((now["width"], now["height"]), (before["height"], before["width"]))
        self.assertEqual((now["x"], now["y"], now["hz"]), (before["x"], before["y"], before["hz"]))
        self.assertTrue(self.s.portrait("a"))

    def test_already_the_right_way_round_changes_nothing(self):
        calls = len(self.display.arranged)
        self.assertFalse(self.s.rotate("a", False))
        self.assertEqual(len(self.display.arranged), calls)

    def test_turning_back(self):
        self.s.rotate("a", True)
        self.assertTrue(self.s.rotate("a", False))
        self.assertFalse(self.s.portrait("a"))

    def test_a_size_with_no_twin_is_left_as_it_is(self):
        # turning it would fall back to the default size and lose the place the user gave the screen
        self.display.monitors["Meta-0"].update(width=1080, height=720)
        calls = len(self.display.arranged)
        self.assertFalse(self.s.rotate("a", True))
        self.assertEqual(len(self.display.arranged), calls)

    def test_an_unknown_device_is_left_alone(self):
        self.assertIsNone(self.s.portrait("nobody"))
        self.assertFalse(self.s.rotate("nobody", True))


class ReadsResolutionTest(unittest.TestCase):
    def test_the_reader_passes_the_event_on(self):
        self.assertEqual(InputReader().feed(be_event(RESOLUTION, 1536, 2048)), [(RESOLUTION, 1536, 2048)])

    def test_the_host_reports_a_turn_and_does_not_treat_it_as_a_touch(self):
        source = FakeSource()
        sockets = iter([FakeSocket(device_list(3)),
                        FakeSocket(connect_ok() + handshake_replies(1024, 768, False)
                                   + be_event(RESOLUTION, 768, 1024))])
        host, turns = M0Host(source, fps=1000), []
        host.on_resolution = lambda w, h: turns.append((w, h))
        host.connect(socket_factory=lambda: next(sockets))
        host.run(frames=1)
        self.assertEqual(turns, [(768, 1024)])
        self.assertEqual(source.pointer_events, [])


class FakeScreens:
    def __init__(self, rebuild=False):
        self.rebuild_after_rotate = rebuild
        self.portrait_now = {}
        self.rotated = []
        self.synced = 0

    def sync(self, serials):
        self.synced += 1
        return {s: f"M-{s}" for s in serials}

    def portrait(self, serial):
        return self.portrait_now.get(serial, False)

    def rotate(self, serial, portrait):
        if self.portrait(serial) == portrait:  # like the real ones: already that way round
            return False
        self.rotated.append((serial, portrait))
        self.portrait_now[serial] = portrait
        return True


class FakeSession:
    def __init__(self, serial):
        self.serial, self.live, self.connections = serial, True, 1
        self.portrait = None
        self.ready, self.stop, self.slot = threading.Event(), threading.Event(), ScreenSlot()

    def start(self):
        pass

    def is_alive(self):
        return True

    def join(self, timeout=None):
        pass


class SupervisorRotateTest(unittest.TestCase):
    def make(self, rebuild=False):
        self.screens = FakeScreens(rebuild)
        self.sessions = {}

        def new(serial):
            self.sessions[serial] = FakeSession(serial)
            return self.sessions[serial]

        self.supervisor = Supervisor(self.screens, lambda names: {n: FakeSource() for n in names},
                                     lambda: ["a"], new, lambda kind, text: None)
        self.supervisor.tick()  # the device appears and gets a screen

    def test_a_device_held_upright_gets_a_portrait_screen_once(self):
        self.make()
        self.sessions["a"].portrait = True
        self.supervisor.tick()
        self.supervisor.tick()
        self.assertEqual(self.screens.rotated, [("a", True)])

    def test_a_device_with_no_opinion_keeps_its_screen(self):
        self.make()
        self.supervisor.tick()
        self.assertEqual(self.screens.rotated, [])

    def test_turning_back_again_follows(self):
        self.make()
        self.sessions["a"].portrait = True
        self.supervisor.tick()
        self.sessions["a"].portrait = False
        self.supervisor.tick()
        self.assertEqual(self.screens.rotated, [("a", True), ("a", False)])

    def test_windows_has_to_reopen_its_captures_after_a_turn(self):
        self.make(rebuild=True)
        synced = self.screens.synced
        self.sessions["a"].portrait = True
        self.supervisor.tick()
        self.assertEqual(self.screens.synced, synced + 1)

    def test_linux_keeps_its_captures(self):
        self.make(rebuild=False)
        synced = self.screens.synced
        self.sessions["a"].portrait = True
        self.supervisor.tick()
        self.assertEqual(self.screens.synced, synced)


if __name__ == "__main__":
    unittest.main()
