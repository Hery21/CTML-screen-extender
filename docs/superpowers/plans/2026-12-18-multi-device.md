# Multiple Devices Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Every connected USB device running XDisplay gets its own extra screen.

**Architecture:** A supervisor keeps one session thread per device serial and is the only code that
changes displays. When the set of live sessions changes it pauses capture, sets the driver's monitor
count, attaches one monitor per device, and resumes. Paused sessions keep resending their last
frame, so their connection stays open.

**Tech Stack:** Python 3.10+, `unittest`, ctypes, dxcam 0.3.0, the MttVDD control pipe.

**Spec:** `docs/superpowers/specs/2026-12-18-multi-device-design.md`

## Global Constraints

- No new dependencies. `vendor/hashi` stays unmodified. No admin rights at run time.
- One device behaves exactly as it does now; no device means no virtual display at all.
- Devices are told apart by USB serial number; layouts stay on this PC in `vdd_mode.json`.
- Device list is read every 2 s. Default screen: 2208x1244 at 60 Hz, right of the desktop.
- Tray text: `Extending to N devices` (`Extending to 1 device` for one).
- Tests need no device, driver or admin. Run all: `.venv\Scripts\python -m unittest`.
- Conventional Commits, each ending `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`.

## Review Focus

- A device plugged in with XDisplay closed: no screen for it, others unaffected (Task 4).
- A crash left the driver at 2 monitors: one device must still show exactly one (Task 2).
- An old single-layout or corrupt `vdd_mode.json`: keep the old position, or start fresh (Task 1).
- The driver pipe fails or gives too few monitors: tray shows an error, retries, no crash (Task 4).
- A device unplugged while screens are being rebuilt: the next pass removes its screen (Task 4).

---

### Task 1: Several monitors and per-device layouts in `display_ctl`

**Files:** Modify `display_ctl.py`. Create `tests/test_display_ctl.py`.
Old functions (`find_vdd`, `attach_vdd`, `detach_vdd`, `vdd_on`) stay until Task 4.

**Interfaces (Produces):**
- `find_vdds() -> list[str]`: names of virtual outputs that have a monitor under them, in enum order.
- `set_vdd_count(n: int, timeout_s: float = 15) -> None`: writes `SETDISPLAYCOUNT n` (UTF-16LE) to
  `\\.\pipe\MTTVirtualDisplayPipe`, retrying while the pipe is not up, then waits until
  `len(find_vdds()) == n`. Raises `OSError` on timeout.
- `enable_vdd() -> None`: runs `TASK_ON` if `find_vdds()` is empty; `OSError` as `vdd_on` does today.
- `attach(name: str, layout: dict | None) -> None`: applies `{x, y, width, height, hz}` even if already attached.
- `detach(name: str) -> None`
- `load_layouts() -> dict[str, dict]`, `save_layouts(layouts: dict[str, dict]) -> None`:
  serial -> layout. A file in today's single-layout format loads as `{"": layout}`.

- [ ] **Step 1: Write the failing tests** (patch `display_ctl._MODE_FILE` to a temp path)

```python
L = {"x": 1920, "y": 0, "width": 1280, "height": 720, "hz": 60}
def test_layouts_round_trip_by_serial(self):   # save {"a": L}; load == {"a": L}
def test_old_single_layout_file_is_kept(self): # write L as JSON; load == {"": L}
def test_missing_or_corrupt_file_is_empty(self):  # no file -> {}; "{oops" -> {}; "[1]" -> {}
```

- [ ] **Step 2: Run** `.venv\Scripts\python -m unittest tests.test_display_ctl`. Expected: errors, no attribute `load_layouts`.
- [ ] **Step 3: Implement the six functions.**
- [ ] **Step 4: Run the same command.** Expected: OK.
- [ ] **Step 5: Check on the real driver** (app not running):
  `.venv\Scripts\python -c "import display_ctl as d; d.enable_vdd(); d.set_vdd_count(2); print(d.find_vdds()); d.set_vdd_count(1); print(d.find_vdds()); d.vdd_off()"`
  Expected: two names, then one.
- [ ] **Step 6: Commit** `feat(display): control several virtual monitors and their layouts`

### Task 2: `Screens` and `ScreenSlot`, and opening captures together

**Files:** Create `screens.py`, `tests/test_screens.py`. Modify `m0_host.py` (capture), `xdisplay_tray.pyw` (`check`).

**Interfaces:**
- Consumes: Task 1's six functions, `display_mode`, `vdd_off`.
- Produces:
  - `screens.Screens(display=display_ctl)` with `sync(serials: list[str]) -> dict[str, str]`
    (serial -> monitor name, earlier serials first).
  - `screens.ScreenSlot()`: `pause()`, `resume(source)`, `next_payload()`, `frame_size`,
    `refresh_hz()`, `set_target(w, h)`, `close()` (same as `pause`).
  - `WindowsScreenSource.open_all(names: list[str], quality: int, cursor: bool) -> dict[str, WindowsScreenSource]`
  - `m0_host._dxgi_outputs(names: list[str], wait_s: float = 5.0) -> dict[str, tuple[int, int]]`,
    replacing `_dxgi_output_index`. It rebuilds the dxcam factory once, so **every existing
    source must be closed first**.

`sync` order: save the layout of every monitor assigned now; if `serials` is empty call `vdd_off()`;
else `enable_vdd()`, set the count only if `len(find_vdds())` differs, assign by order, `attach`
each with `layouts.get(serial)` (the `""` entry goes to the first device without one), `detach` spares.

`ScreenSlot` guards its source with a lock. While paused, `next_payload` returns the last payload
and `frame_size` the last size; with neither it raises `HostError`.

- [ ] **Step 1: Write the failing tests** with a `FakeDisplay` (holds a monitor count, attach calls, layouts)

```python
def test_one_monitor_per_device_in_order(self)   # sync(["a","b"]) -> {"a": "M1", "b": "M2"}, count 2
def test_no_devices_switches_display_off(self)   # sync([]) -> {}, vdd_off called
def test_leftover_monitor_count_is_corrected(self)  # fake starts at 2; sync(["a"]) -> one monitor
def test_layout_follows_the_device_not_the_monitor(self)
    # sync(["a","b"]); user moves b; sync(["b"]) attaches b's monitor at the moved position
def test_fewer_monitors_than_devices_serves_the_earlier(self)  # driver caps at 1 -> {"a": "M1"}
def test_paused_slot_resends_last_frame(self)    # resume(src); first = next_payload(); pause();
    # src closed; next_payload() == first; frame_size unchanged
def test_slot_without_a_frame_raises(self)       # assertRaises(HostError)
```

- [ ] **Step 2: Run** `.venv\Scripts\python -m unittest tests.test_screens`. Expected: `No module named 'screens'`.
- [ ] **Step 3: Implement** `screens.py`, then `open_all` / `_dxgi_outputs`; point the single-source
  constructor and the tray's `check()` at `_dxgi_outputs`.
- [ ] **Step 4: Run** `.venv\Scripts\python -m unittest` and `.venv\Scripts\python xdisplay_tray.pyw --check; echo $LASTEXITCODE`. Expected: OK and 0.
- [ ] **Step 5: Commit** `feat(screens): give each device its own monitor and capture slot`

### Task 3: Connect to a chosen device

**Files:** Modify `m0_host.py`, `tests/fakes.py`, `tests/test_host.py`.

**Interfaces (Produces):**
- `M0Host.connect(socket_factory=None, serial: str | None = None)`: with a serial, connect to that
  device; `HostError` if it is not listed. Without one, unchanged.
- `M0Host.list_serials(socket_factory=None) -> list[str]`: static; serials of USB-connected
  devices; `HostError` if usbmux cannot be reached. Closes its socket.

`fakes.device_list(*ids)` gives each device the serial `f"serial-{id}"`.

- [ ] **Step 1: Write the failing tests**

```python
def test_connects_to_the_device_with_the_given_serial(self)
    # list has ids 3 and 7; connect(serial="serial-7"); host.device_id == 7
def test_unknown_serial_is_a_host_error(self)
def test_lists_usb_serials(self)   # == ["serial-3", "serial-7"]; a "Network" entry is left out
```

- [ ] **Step 2: Run** `.venv\Scripts\python -m unittest tests.test_host`. Expected: unexpected keyword `serial`.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run the same command.** Expected: OK.
- [ ] **Step 5: Commit** `feat(host): connect to a chosen device by serial`

### Task 4: Supervisor replaces the single-device loop

**Files:** Create `sessions.py`, `tests/test_sessions.py`. Delete `tests/test_auto_mode.py`.
Modify `m0_host.py` (remove `run_auto`; `main` imports it from `sessions`), `xdisplay_tray.pyw`
(import), `display_ctl.py` (remove `find_vdd`, `attach_vdd`, `detach_vdd`, `vdd_on`; make `vdd_off`
and `__main__` use `find_vdds`), `package.py` (add `screens.py`, `sessions.py`).

**Interfaces:**
- Consumes: Tasks 2 and 3.
- Produces: `sessions.run_auto(args, stop=None, status=None) -> int` (same contract as today), and
  - `Session(serial, make_host, changed: threading.Event)`, a thread: connect, retrying every 2 s;
    once handshaken set `live`, set `changed`, wait for `ready`, `run(stop=self.stop)`; on any
    session error clear `live` and `ready`, set `changed`, connect again. Has `slot: ScreenSlot`.
  - `Supervisor(screens, open_sources, list_serials, make_session, status)` with `tick() -> None`
    and `shutdown() -> None`.

`tick`: stop and drop sessions whose serial is gone; start sessions for new serials; if the live
serials differ from those shown, `pause` every slot, `screens.sync`, `open_sources(names)`,
`resume` and set `ready` for each. Live serials keep arrival order. A failed `list_serials` counts
as no devices. An `OSError`/`HostError` from sync or capture reports `status("error", ...)` and
leaves "shown" unchanged so the next tick retries.

- [ ] **Step 1: Write the failing tests** with fake screens, sources and sessions (no threads)

```python
def test_two_live_devices_get_two_screens(self)     # status "Extending to 2 devices"
def test_unplugging_one_keeps_the_other_streaming(self)  # survivor not stopped, synced to ["a"]
def test_device_without_the_app_gets_no_screen(self)     # live False -> not in sync
def test_no_change_touches_no_display(self)         # second tick: no sync call
def test_screen_error_is_reported_and_retried(self) # sync raises once: "error", then success
def test_usbmux_failure_removes_screens(self)       # list raises HostError -> sync([])
def test_shutdown_removes_every_screen(self)
```
  and one `Session` test with a scripted host: `run` raising `ConnectionError` leads to a second connect.

- [ ] **Step 2: Run** `.venv\Scripts\python -m unittest tests.test_sessions`. Expected: `No module named 'sessions'`.
- [ ] **Step 3: Implement** `sessions.py`; `run_auto` calls `vdd_off()`, ticks while not `stop`,
  waiting up to 2 s on `changed`, and calls `shutdown()` in `finally`. Then make the removals.
- [ ] **Step 4: Run** `.venv\Scripts\python -m unittest`, the tray `--check`, and `grep -rn "vdd_on\|find_vdd\b\|_dxgi_output_index" --include=*.py* . --exclude-dir=.venv --exclude-dir=build`. Expected: OK, 0, no matches.
- [ ] **Step 5: Commit** `feat(host): run one session per connected device`

### Task 5: Documentation, package and a real two-device run

**Files:** Modify `README.md`.

- [ ] **Step 1:** README: several devices (own screen, remembered per device, brief blink when a
  second one comes or goes), the Development table rows for `screens.py` and `sessions.py`, test count removed if stated.
- [ ] **Step 2: Run** `powershell -File .\build.ps1`. Expected: tests pass and `dist\CTML-Setup.exe` is built.
- [ ] **Step 3: By hand with two devices:** plug both; unplug one; replug; move and resize each,
  replug, check they are remembered; note each frame rate from the log while moving the pointer
  (target at least 30 fps). Record the result in the spec under "What was measured".
- [ ] **Step 4: Commit** `docs: describe multiple devices`
