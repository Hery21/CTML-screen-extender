"""run_auto: the extra screen exists only while a device session is live."""

import argparse
import threading
import unittest
from unittest import mock

import m0_host
from m0_host import HostError

ARGS = argparse.Namespace(fps=0, no_reconfig=False, quality=70, no_cursor=False)


class AutoModeTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.stop = threading.Event()
        for name in ("vdd_on", "vdd_off"):
            patcher = mock.patch.object(m0_host, name, side_effect=self.record(name))
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(m0_host, "WindowsScreenSource")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.stop.wait = lambda timeout=None: None  # no real 2 s retry sleeps

    def record(self, name):
        def call(*_):
            self.calls.append(name)
            return name == "vdd_on" and "\\\\.\\DISPLAY9" or False
        return call

    def run_sessions(self, connects, run):
        """connects: per-attempt results (exception or dims); run: what a session's run() does."""
        attempts = iter(connects)

        def connect(_self):
            self.calls.append("connect")
            result = next(attempts, None)
            if result is None:
                self.stop.set()
                raise HostError("test over")
            if isinstance(result, Exception):
                raise result
            return result

        with mock.patch.object(m0_host.M0Host, "connect", connect), \
             mock.patch.object(m0_host.M0Host, "run", lambda _self, stop=None: run()):
            m0_host.run_auto(ARGS, stop=self.stop)

    def test_screen_turns_on_after_connect_and_off_after_disconnect(self):
        def drop():
            self.calls.append("streaming")
            raise ConnectionAbortedError("unplugged")

        self.run_sessions([(2208, 1244)], drop)
        self.assertEqual(self.calls, ["vdd_off", "connect", "vdd_on", "streaming", "vdd_off",
                                      "connect", "vdd_off"])

    def test_waiting_for_a_device_never_turns_the_screen_on(self):
        self.run_sessions([HostError("no devices"), HostError("CONNREFUSED")], lambda: None)
        self.assertNotIn("vdd_on", self.calls)

    def test_screen_failing_to_appear_ends_the_session_not_the_app(self):
        m0_host.vdd_on.side_effect = OSError("on-task failed")
        self.run_sessions([(2208, 1244), (2208, 1244)], lambda: None)
        self.assertEqual(self.calls.count("connect"), 3)  # kept retrying


if __name__ == "__main__":
    unittest.main()
