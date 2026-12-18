# Handoff: CTML on Ubuntu

For a Claude Code session on the Ubuntu laptop. The work so far happened on Windows; this is what
you need from it. Read `README.md` next.

## The goal

Plug an iPhone or iPad running **Splashtop Wired XDisplay** (stock app, unmodified) into the Ubuntu
laptop over USB and get an extra screen, as CTML does on Windows: the screen exists only while the
device is connected, several devices each get their own, and resolution and position are
changeable and remembered. The owner asked to plan this before building.

## The target machine, as measured

| | |
| --- | --- |
| OS | Ubuntu 26.04.1 LTS, basic install |
| Session | Wayland, GNOME Shell 50.1 |
| `org.gnome.Mutter.ScreenCast` Version | 4 |
| `org.gnome.Mutter.RemoteDesktop` Version | 1 |
| Present | GStreamer `pipewiresrc`, Python `gi` and `PIL`, `usbmuxd` 1.1.1-7 |

Both interface versions equal the ones `vendor/hashi` verified (on GNOME 51, Fedora).

## Approaches (not yet chosen by the owner)

- **A (recommended): one CTML app for both systems.** Share the protocol session and the
  multi-device supervisor; write a Linux screen and capture backend from HASHI's approach.
- **B: run HASHI and patch it.** First picture soonest, but one device, fixed 1280x960, and
  rearranging displays freezes it.

Ask which one, then agree a short design before writing code.

## What exists to reuse

- `m0_host.py`: `M0Host` (handshake, streaming loop, reconnect-safe errors). Its socket factory
  uses TCP `127.0.0.1:27015`; Linux `usbmuxd` is a Unix socket, `/var/run/usbmuxd`.
- `sessions.py`: `Session` per device serial and `Supervisor(screens, open_sources,
  list_serials, make_session, status)`. Platform-neutral in logic.
- `screens.py`: `Screens.sync(serials) -> {serial: monitor}` and `ScreenSlot` (repeats the last
  frame while capture is paused).
- **Windows-only, imported at module level:** `display_ctl.py` (`ctypes.windll`), and through it
  `m0_host.py`, `screens.py`, `sessions.py`. Sharing code means splitting these first.
- `vendor/hashi/python` (submodule): protocol codecs, `hashi_gnome.py` (Mutter
  `RecordVirtual`, input injection), `hashi_host.py` (`PipeWireFrameSource`). Keep it unmodified.
  Read its `README.md` "Known issues" and `docs/fedora-host-live.md`.

## Protocol facts learned on real devices

- One handshake per app session. After a drop, the app must be reopened or shake hands again.
- usbmux reassigns device ids on every attach; identify devices by serial.
- Send the frame size (`stream.encode_reconfig_video`) when the resolution changes.
- Unplugging can leave the socket half-open: use a send timeout (3 s here).
- Keep sending (at least once a second) even when nothing changes.
- iPhone 13 Pro Max reports 2208x1244 (the app is letterboxed by iOS). iPad 3 is 2048x1536.

## Open questions to check early

1. Does HASHI run unmodified on GNOME 50.1? (`./hashi.sh plan`, then `run --allow-session`;
   it creates a monitor and contacts the device, so tell the owner first.)
2. Can `RecordVirtual` offer several modes, so resolution is changeable in Settings? HASHI pins
   one size.
3. Does rearranging the virtual monitor stall the stream here (HASHI issue 1)?
4. Do two virtual monitors capture at once, with no blink when the second arrives? Expected from
   the API, untested.
5. Does a tray icon (`pystray`) show on this GNOME, or is an extension needed?

## How the owner likes to work

- Plan first; approve before building. Plain, short explanations; the owner runs commands that
  need a password.
- Test first: `python -m unittest` (39 tests on Windows, offline).
- Frequent Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `build:`,
  `chore:`), with a short body saying why.
- The repository is public: no names, addresses, serial numbers or logs in commits.

A separate iPad client is on the branch `feat/ipad-client`; it is not part of this work.
