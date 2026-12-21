"""One session per device; the screens follow whichever sessions are live."""

import threading
import unittest

from m0_host import HostError
from screens import ScreenSlot
from sessions import Session, Supervisor
from tests.fakes import FakeSource


class FakeScreens:
    def __init__(self):
        self.synced = []
        self.fail = 0
        self.limit = 8

    def sync(self, serials):
        if self.fail:
            self.fail -= 1
            raise OSError("driver pipe unavailable")
        self.synced.append(list(serials))
        return {serial: f"M-{serial}" for serial in serials[:self.limit]}


class FakeSession:
    def __init__(self, serial):
        self.serial = serial
        self.live = True
        self.connections = 1
        self.portrait = None
        self.ready = threading.Event()
        self.stop = threading.Event()
        self.slot = ScreenSlot()

    def start(self):
        pass

    def is_alive(self):
        return True

    def join(self, timeout=None):
        pass


class SupervisorTest(unittest.TestCase):
    def setUp(self):
        self.devices = []
        self.made = {}
        self.statuses = []
        self.live = True
        self.screens = FakeScreens()
        self.now = 0.0
        self.supervisor = Supervisor(
            self.screens,
            lambda names: {name: FakeSource() for name in names},
            self.list_serials,
            self.make_session,
            lambda kind, text: self.statuses.append((kind, text)),
            clock=lambda: self.now)

    def list_serials(self):
        if isinstance(self.devices, Exception):
            raise self.devices
        return list(self.devices)

    def make_session(self, serial):
        session = self.made[serial] = FakeSession(serial)
        session.live = self.live
        return session

    def plug(self, *serials):
        self.devices = list(serials)
        self.supervisor.tick()

    def test_two_live_devices_get_two_screens(self):
        self.plug("a", "b")
        self.assertEqual(self.screens.synced, [["a", "b"]])
        self.assertTrue(self.made["a"].ready.is_set() and self.made["b"].ready.is_set())
        self.assertEqual(self.statuses[-1], ("connected", "Extending to 2 devices"))

    def test_unplugging_one_keeps_the_other_streaming(self):
        self.plug("a", "b")
        self.plug("a")
        self.assertFalse(self.made["a"].stop.is_set())
        self.assertTrue(self.made["b"].stop.is_set())
        self.assertEqual(self.screens.synced[-1], ["a"])
        self.assertEqual(self.made["a"].slot.next_payload(), FakeSource().next_payload())
        self.assertEqual(self.statuses[-1], ("connected", "Extending to 1 device"))

    def test_device_without_the_app_gets_no_screen(self):
        self.plug("a")
        self.live = False
        self.plug("a", "b")
        self.assertEqual(self.screens.synced, [["a"]])

    def test_no_change_touches_no_display(self):
        self.plug("a")
        self.plug("a")
        self.assertEqual(len(self.screens.synced), 1)

    def test_reconnect_between_two_passes_gets_a_screen_again(self):
        self.plug("a")
        self.made["a"].connections = 2
        self.made["a"].ready.clear()
        self.plug("a")
        self.assertTrue(self.made["a"].ready.is_set())

    def test_screen_error_is_reported_and_retried(self):
        self.screens.fail = 1
        self.plug("a")
        self.assertEqual(self.statuses[-1][0], "error")
        self.assertFalse(self.made["a"].ready.is_set())
        self.now = 2
        self.plug("a")
        self.assertTrue(self.made["a"].ready.is_set())

    def test_too_few_monitors_serves_the_earlier_and_reports(self):
        self.screens.limit = 1
        self.plug("a", "b")
        self.assertTrue(self.made["a"].ready.is_set())
        self.assertFalse(self.made["b"].ready.is_set())
        self.assertEqual(self.statuses[-1][0], "error")

    def test_missing_screen_is_retried_with_growing_pauses(self):
        self.screens.limit = 1
        self.plug("a", "b")
        attempts = []
        for self.now in range(1, 121):
            before = len(self.screens.synced)
            self.plug("a", "b")
            if len(self.screens.synced) > before:
                attempts.append(int(self.now))
        self.assertEqual(attempts, [2, 6, 14, 30, 60, 90, 120])
        self.screens.limit = 8
        self.now = 150
        self.plug("a", "b")
        self.assertTrue(self.made["b"].ready.is_set())

    def test_usbmux_failure_removes_screens(self):
        self.plug("a")
        self.devices = HostError("cannot reach usbmux")
        self.supervisor.tick()
        self.assertEqual(self.screens.synced[-1], [])
        self.assertEqual(self.statuses[-1][0], "waiting")

    def test_shutdown_removes_every_screen(self):
        self.plug("a", "b")
        self.supervisor.shutdown()
        self.assertEqual(self.screens.synced[-1], [])
        self.assertTrue(self.made["a"].stop.is_set() and self.made["b"].stop.is_set())


class SessionTest(unittest.TestCase):
    def test_a_dropped_session_connects_again(self):
        connects, closed = [], []

        class Host:
            def __init__(self, slot):
                pass

            def connect(self, serial=None):
                connects.append(serial)
                if len(connects) == 2:
                    session.stop.set()
                    raise HostError("test over")
                return (1024, 768)

            def run(self, stop=None):
                raise ConnectionError("app closed")

            def close(self):
                closed.append(True)

        class Changed:
            def set(self):
                if session.live:
                    session.ready.set()

        session = Session("a", Host, Changed())
        session.run()
        self.assertEqual(connects, ["a", "a"])
        self.assertEqual(len(closed), 2)
        self.assertFalse(session.live)


if __name__ == "__main__":
    unittest.main()
