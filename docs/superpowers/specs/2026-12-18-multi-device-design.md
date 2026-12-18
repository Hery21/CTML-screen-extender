# CTML: one extra screen per USB device

Status: waiting for approval.

## Intent

Plug several iPhones or iPads into one PC, each running Splashtop Wired XDisplay, and get a
separate extra screen on each, making a wider desktop. Today CTML serves only the first device.

## Goals

- Each connected device gets its own virtual monitor, at its own position and resolution.
- Plugging or unplugging one device does not end another device's session.
- A screen exists only while its device is connected; with no device, none exists (as today).
- Each device's position, resolution and refresh rate are remembered for next time.
- One device behaves exactly as it does now.

## Non-goals

- Showing the same picture on several devices.
- Touch input, wireless, Linux.

## What was measured (2026-12-18)

The driver's `SETDISPLAYCOUNT 2` pipe command gave two monitors, each with all 17 resolutions,
and both were captured at once with `dxcam`. Changing the count reloads the driver: every virtual
monitor disappears briefly and comes back under a new device name.

Not measured: streaming to two real devices at once, speed with two, more than two monitors.

## Approaches

1. **One app, the monitor count follows the devices (chosen).** A second device makes the driver
   reload, so the first screen blinks for a few seconds and Windows may move windows around. In
   return, no unused screen ever shows in Settings.
2. **One app, always two monitors.** No blink, but with one device connected Settings shows an
   extra disconnected display, which was disliked before. Capped at two.
3. **One app copy per device.** Copies would fight over the single driver. Rejected.

## Design

- **Supervisor** (in `m0_host.py`, replaces the single loop of `run_auto`): every 2 s it reads
  the usbmux device list. Devices are told apart by their USB serial number. Each device gets one
  session thread, which connects and does the handshake as today. A device without XDisplay open
  is retried quietly and gets no screen.
- **Screens:** the supervisor alone changes displays and capture. When the number of handshaken
  sessions changes it pauses every session's capture, sets the monitor count, attaches one monitor
  per session with that device's saved layout, and resumes. Device connections stay open, so
  XDisplay does not need reopening. With zero sessions the display device is switched off.
- **Layout memory:** `vdd_mode.json` becomes a map from serial number to layout, stored only on
  this PC. A new device is placed to the right of the desktop.
- **Failure:** a session error ends that session only. If the driver gives fewer monitors than
  there are sessions, the earlier sessions keep theirs, the tray shows an error, and it is logged.
- **Tray:** "Extending to N devices"; grey with none, colour with one or more, red dot on error.

## Testing

Test first, with a scripted usbmux and a fake display manager (no device or driver): two devices
get two screens; unplugging one keeps the other streaming; the count follows the sessions; layouts
are kept per serial; one session failing leaves the rest; one device behaves as today.

By hand, with two real devices: plug, unplug, rearrange, replug, and record the frame rate of each.
The target is at least 30 fps each while the pointer moves.

## Left to the builder

Thread and lock layout, function names, how sessions are paused during a reload.
