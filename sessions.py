"""Auto mode: one session per connected device, and one owner of the screens."""

from __future__ import annotations

import sys
import threading
import time

from m0_host import HostError, M0Host
from screens import ScreenSlot

WAITING = "Waiting for the device with XDisplay open"


class Session(threading.Thread):
    """Keeps one device connected: handshake, wait for a screen, stream, repeat.

    The device app accepts one handshake per session; after an app restart it waits for a
    fresh one, so each pass is a brand-new connection.
    """

    def __init__(self, serial: str, make_host, changed: threading.Event) -> None:
        super().__init__(daemon=True, name=f"device-{serial[-4:]}")
        self.serial = serial
        self.make_host = make_host  # (slot) -> M0Host
        self.changed = changed
        self.live = False  # handshaken, so it needs a screen
        self.connections = 0  # tells a reconnect apart from the connection that has a screen
        self.ready = threading.Event()  # set by the supervisor once the slot has a source
        self.stop = threading.Event()
        self.slot = ScreenSlot()
        self.portrait: bool | None = None  # how the device is held, once it has said

    def _turned(self, width: int, height: int) -> None:
        self.portrait = height > width
        self.changed.set()

    def run(self) -> None:
        waiting_shown = False
        while not self.stop.is_set():
            host = self.make_host(self.slot)
            host.label = f"[{self.name}] "
            host.on_resolution = self._turned
            try:
                width, height = host.connect(serial=self.serial)
                self.portrait = height > width
            except HostError as exc:
                host.close()
                if not waiting_shown:
                    print(f"[{self.name}] waiting for XDisplay to open... ({str(exc).split('.')[0]})")
                    waiting_shown = True
                self.stop.wait(2)
                continue
            waiting_shown = False
            self.ready.clear()
            self.connections += 1
            self.live = True
            self.changed.set()
            try:
                while not self.ready.wait(0.2):
                    if self.stop.is_set():
                        return
                print(f"[{self.name}] connected; streaming.")
                host.run(stop=self.stop)
            except (ConnectionError, OSError, HostError) as exc:
                print(f"[{self.name}] disconnected ({exc}).")
            finally:
                self.live = False
                self.ready.clear()
                host.close()
                self.changed.set()


class Supervisor:
    """Starts a session per device and keeps one monitor per live session.

    Only this class changes displays or opens captures: rebuilding either invalidates
    every open capture, so it pauses all of them first.
    """

    def __init__(self, screens, open_sources, list_serials, make_session, status,
                 clock=time.monotonic) -> None:
        self._screens = screens
        self._open_sources = open_sources  # (monitor names) -> {name: source}
        self._list_serials = list_serials
        self._make_session = make_session  # (serial) -> Session
        self._status = status
        self._sessions: dict[str, Session] = {}
        self._shown: list = []  # (serial, connection) pairs screens were last set up for
        self._clock = clock
        self._retry_at: float | None = None  # when to redo a setup that came up short
        self._retry_delay = 0.0

    def tick(self) -> None:
        try:
            serials = self._list_serials()
        except HostError:
            serials = []
        for serial, session in list(self._sessions.items()):
            if serial not in serials or not session.is_alive():
                session.stop.set()
                session.slot.pause()  # its thread may linger; its capture must not
                del self._sessions[serial]
        for serial in serials:
            if serial not in self._sessions:
                self._sessions[serial] = self._make_session(serial)
                self._sessions[serial].start()

        earlier = [serial for serial, _ in self._shown]
        live = [serial for serial, session in self._sessions.items() if session.live]
        live.sort(key=lambda s: earlier.index(s) if s in earlier else len(earlier))
        wanted = [(serial, self._sessions[serial].connections) for serial in live]
        if wanted != self._shown:
            self._retry_delay = 0.0  # a new situation: start the pauses over
            self._show(wanted)
        elif self._retry_at is not None and self._clock() >= self._retry_at:
            self._show(wanted)
        self._turn_screens()

    def _turn_screens(self) -> None:
        """Give each device a screen shaped the way it is held."""
        turned = False
        for serial, session in self._sessions.items():
            if session.live and session.ready.is_set() and session.portrait is not None:
                if self._screens.rotate(serial, session.portrait):
                    print(f"[device-{serial[-4:]}] screen turned to {'portrait' if session.portrait else 'landscape'}.")
                    turned = True
        if turned and getattr(self._screens, "rebuild_after_rotate", False):
            self._show(self._shown)

    def _retry_later(self) -> None:
        # growing pauses: each attempt blinks the screens that do work
        self._retry_delay = min(max(self._retry_delay * 2, 2.0), 30.0)
        self._retry_at = self._clock() + self._retry_delay

    def _show(self, wanted: list) -> None:
        self._shown, self._retry_at = wanted, None
        for session in self._sessions.values():
            session.slot.pause()
        try:
            names = self._screens.sync([serial for serial, _ in wanted])
            sources = self._open_sources(list(names.values())) if names else {}
        except (OSError, HostError) as exc:
            self._retry_later()
            print(f"could not set up screens ({exc}).")
            self._status("error", f"Screen setup failed: {exc}"[:100])
            return
        for serial, name in names.items():
            session = self._sessions[serial]
            session.slot.resume(sources[name])
            session.ready.set()
        if len(names) < len(wanted):
            self._retry_later()
            text = f"Only {len(names)} of {len(wanted)} screens could be created"
            print(text)
            self._status("error", text)
        elif names:
            text = f"Extending to {len(names)} device{'s' if len(names) > 1 else ''}"
            print(text)
            self._status("connected", text)
        else:
            self._status("waiting", WAITING)

    def shutdown(self) -> None:
        sessions = list(self._sessions.values())
        for session in sessions:
            session.stop.set()
            session.slot.pause()
        for session in sessions:
            session.join(timeout=10)
        self._sessions.clear()
        self._screens.sync([])
        self._shown = []


def _platform_screens(args):
    """(screens, open_sources, off): the monitors and capture for this operating system."""
    if sys.platform == "win32":
        from display_ctl import vdd_off
        from screens import Screens
        from windows_capture import WindowsScreenSource

        return (Screens(),
                lambda names: WindowsScreenSource.open_all(names, args.quality, not args.no_cursor),
                vdd_off)
    import linux_screens

    screens = linux_screens.MutterScreens(linux_screens.MutterMonitors(), linux_screens.RealLayout(),
                                         linux_screens.Flicker(), linux_screens.MutterDisplay())
    return (screens, lambda names: linux_screens.open_sources(screens, names, args.quality),
            lambda: False)


def run_auto(args, stop=None, status=None) -> int:
    """Show one virtual monitor per connected device until `stop` (threading.Event) is set.

    `status(state, text)` reports "waiting" / "connected" / "error" for a UI.
    """
    screens, open_sources, off = _platform_screens(args)
    stop = stop or threading.Event()
    status = status or (lambda state, text: None)
    status("waiting", WAITING)
    if off():
        print("virtual display off until a device connects.")
    changed = threading.Event()

    def make_host(slot):
        return M0Host(slot, fps=args.fps, reconfig=not args.no_reconfig)

    supervisor = Supervisor(
        screens, open_sources, M0Host.list_serials,
        lambda serial: Session(serial, make_host, changed),
        status)
    try:
        while not stop.is_set():
            supervisor.tick()
            changed.wait(2)
            changed.clear()
    except KeyboardInterrupt:
        print("\nstopped.")
    finally:
        supervisor.shutdown()
    return 0
