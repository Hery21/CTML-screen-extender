# CTML

**CTML** turns an iPad 3 into an extra screen for a Windows PC or an Ubuntu laptop
([Linux](#linux-ubuntu)), over a USB cable. The host keeps the pointer smooth, and the device side is
our own **CTML app**, in [`ipad/`](ipad/README.md). An iPhone has no app of ours yet, so it still
needs Splashtop's free Wired XDisplay app.

## Download

| For | Get | Install |
| --- | --- | --- |
| **Windows 10 / 11** (the PC) | [CTML-Setup.exe](https://github.com/Hery21/CTML-screen-extender/releases/latest/download/CTML-Setup.exe) | Run it and approve the administrator prompt. |
| **Ubuntu** with GNOME on Wayland (the PC) | [CTML-Ubuntu.deb](https://github.com/Hery21/CTML-screen-extender/releases/latest/download/CTML-Ubuntu.deb) | `sudo apt install ./CTML-Ubuntu.deb`, then start **CTML** from the app menu. |
| **iPad 3**, jailbroken with AppSync Unified | [CTML.ipa](https://github.com/Hery21/CTML-screen-extender/releases/latest/download/CTML.ipa) | `ideviceinstaller install CTML.ipa` over USB, then open **CTML** on the iPad. |

All files are on the [Releases page](https://github.com/Hery21/CTML-screen-extender/releases/latest). Plug the
iPad in with a data cable, open the CTML app on it, then start CTML on the PC. More detail for each below.

- **Extends, not mirrors.** Windows gets a real third monitor you can arrange, resize and drag
  windows onto.
- **Appears only when needed.** The extra screen exists while the device is plugged in with
  the CTML app open, and disappears completely when you unplug.
- **Several devices at once.** Each iPhone or iPad plugged in gets its own screen.
- **Smooth pointer.** The pointer is drawn into every frame as it moves (52 to 90 fps in testing),
  instead of waiting for the screen content to change.
- **Touch and refresh rate.** Tap, drag and hold on the iPad to use the screen. Pick 30, 45 or 60 Hz
  (Ubuntu) or 30, 60 or 120 Hz (Windows) in the display settings, and CTML follows it.
- **Lives in the tray.** Grey icon while waiting, colour while extending, red dot on an error.

## Contents

- [Install](#install)
- [Daily use](#daily-use)
- [Resolutions and refresh rates](#resolutions-and-refresh-rates)
- [Troubleshooting](#troubleshooting)
- [Linux (Ubuntu)](#linux-ubuntu)
- [Uninstall or repair](#uninstall-or-repair)
- [How it works](#how-it-works)
- [Development](#development)
- [Limits](#limits)
- [Credits and licences](#credits-and-licences)

## Install

### What you need

| | |
| --- | --- |
| PC | 64-bit Windows 10 or 11, an administrator account |
| Device | iPad 3 with the **CTML app** installed ([how](ipad/README.md)); an iPhone needs Splashtop's Wired XDisplay app instead |
| Apple software | **Apple Devices** (Microsoft Store) or iTunes, so Windows can see the device over USB |
| Cable | A USB cable that carries data, not only charge |

Quit Splashtop's own PC agent if it is installed: only one program can use the device at a time.

### Easy: the installer

1. Run **`CTML-Setup.exe`**. The file is not code-signed, so Windows may show "Windows protected
   your PC": click **More info**, then **Run anyway**. Approve the administrator prompt.
2. Pick a folder (the default, Program Files, is recommended) and the options: start with
   Windows, Desktop shortcut.
3. If Windows asks whether to trust software from **SignPath Foundation**, choose **Install**.
   That is the virtual display driver.
4. If the installer says **Apple Devices** is missing, let it open the Microsoft Store and
   install it.
5. Open the CTML app on the device, plug it in, and tap **Trust** if the device asks.

### From source

For development, or a PC where you would rather not run an installer.

```powershell
git clone --recurse-submodules https://github.com/Hery21/CTML-screen-extender C:\Apps\CTML
cd C:\Apps\CTML
# in an Administrator PowerShell; needs Python 3.10+ from python.org
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

`setup.ps1` creates `.venv`, installs `requirements.txt` from PyPI, runs the tests, installs the
driver and creates the shortcuts. It is safe to re-run. Keep the folder where it is: the shortcuts
point into it. To copy a source install to another PC without git, run `python package.py` and
take `dist\CTML.zip`.

## Daily use

1. Start **CTML** (Desktop or Start menu), unless it already starts with Windows.
2. Open the CTML app on the device and plug it in. Within a few seconds the extra screen appears on
   Windows and on the device.
3. Unplug, or close the app, and the screen disappears. Plug back in and it returns where it was.
4. To stop, right-click the tray icon and choose **Quit**. The extra screens are removed.

### More than one device

Plug in another device and open the app on it: Windows gets another screen, and each one can be
arranged and sized on its own. CTML remembers them per device. When a second device arrives or
leaves, the driver reloads, so the other screen freezes or blinks for a few seconds and Windows
may move some windows.

Only one copy runs at a time; starting it again says so.

## Resolutions and refresh rates

Change them in **Settings > System > Display** on the CTML screen, like any monitor. The host
follows a change mid-stream and tells the device the new size. Move the screen anywhere in the
layout; the pointer stays aligned.

Offered modes, at 30, 60 and 120 Hz:

| Shape | Sizes |
| --- | --- |
| Landscape | **2208x1244** (iPhone native), **2048x1536** (iPad 3 native), 1920x1080, 1600x1200, 1600x900, 1280x960, 1280x720, 1104x622, 1024x768, 1024x576, 960x540 |
| Portrait | 1536x2048 (iPad 3), 1244x2208 (iPhone), 1200x1600, 1080x1920, 960x1280, 900x1600, 768x1024, 720x1280, 622x1104, 576x1024, 540x960 |

Every landscape size has its portrait twin, so the screen can follow the device when you turn it.

Lower sizes make everything bigger on the device and send less data per frame.

To change the list, edit `drivers\vdd_settings.xml` and run Repair (installer) or `setup.ps1`
(source). **Keep sizes x rates under about 70.** Past that the driver silently creates no monitor
at all (119 failed, 68 and 70 worked), and the device sits on "connecting".

## Troubleshooting

The log is `xdisplay.log`: in `%LOCALAPPDATA%\iDeviceScreenExtender` for an installed copy,
or next to `xdisplay_tray.pyw` for a source install.

| Symptom | Cause and fix |
| --- | --- |
| Device stays on "connecting" | CTML is not running, or another host owns the device. Start CTML, quit Splashtop's agent, then close and reopen the app on the device. |
| Log: `on-task failed` | The virtual display could not be switched on. Run Repair, or `setup.ps1` as Administrator. |
| Log: `usbmuxd reports no devices` | Windows does not see the device: check the cable, unlock the device, tap Trust, and check Apple Devices is installed. |
| Log: `CONNREFUSED` | The app is not open in the foreground on the device. |
| Installer: "display driver could not be installed" | Read `driver-install.log` in the install folder. |
| Black bars on a notched iPhone | Expected; see [Limits](#limits). |

## Linux (Ubuntu)

Tested on Ubuntu 26.04 with GNOME 50 on Wayland, with an iPad 3 and an iPhone 7 Plus. It needs
GNOME's Mutter (the virtual monitor comes from its screen-cast service), so other desktops and X11
sessions are not supported.

### Install

```bash
git clone --recurse-submodules https://github.com/Hery21/CTML-screen-extender
cd CTML-screen-extender
./install-linux.sh                # packages (asks for sudo if any are missing), tests, app-menu entry
./install-linux.sh --autostart    # the same, and start CTML at login
./install-linux.sh --uninstall    # remove the menu entry and autostart (packages stay)
```

**Step by step**

1. Open a terminal in the folder and run `./install-linux.sh`. Add `--autostart` to start CTML at
   login.
2. If some packages are missing it lists them and asks for your password (`sudo apt-get install`).
   If everything is there it asks for nothing.
3. It runs the offline tests (about a second). If any fail it stops and installs nothing.
4. It adds **CTML** to the app menu, with the app icon. Press the Super key and type `CTML`.
5. Start CTML, open the CTML app on the device, and plug it in.

It is safe to re-run, and it never touches system files other than the packages. Keep the folder
where it is: the menu entry points into it. To remove CTML run `./install-linux.sh --uninstall`,
then delete the folder; the packages stay. The packages are `usbmuxd python3-pil python3-gi
python3-pystray gir1.2-gtk-3.0 gir1.2-gstreamer-1.0 gir1.2-gst-plugins-base-1.0
gstreamer1.0-pipewire gir1.2-ayatanaappindicator3-0.1`.

`ubuntu-appindicators` (installed and on by default in Ubuntu) puts the tray icon in the top bar.
Use a USB cable that carries data, and tap **Trust** on the device if it asks.

### Use

```bash
python3 xdisplay_tray.pyw   # or start CTML from the app menu: tray icon in the top bar
python3 m0_host.py          # the same in a terminal; Ctrl-C stops it
```

1. Start CTML, open the CTML app on the device and plug it in. A new screen appears to the right of
   your monitors, and the device shows it.
2. Unplug the device, or close the app, and its screen goes away. Other devices keep theirs.
3. After an unplug, or a restart of the app, reopen the app on the device: it shakes hands once
   per run.

Each device gets its own screen, so several can be connected at once. Change a screen's
**resolution** and **position** in **Settings > Displays** like any monitor: the picture follows
within a couple of seconds, and the size and place are remembered per device. Offered sizes
(at 60, 45 or 30 Hz): 3840x2160, 2560x1440, 2208x1244, 2048x1536 (the starting size), 1920x1080,
1600x1200, 1600x900, 1280x960, 1280x720, 1024x768, 1024x576, 960x540, 854x480, and the same 13 turned
to portrait. GNOME's Settings sorts that dropdown itself, by width and then height, so portrait sizes
sit between the landscape ones; each entry shows its shape, such as (4:3). Turn the iPad and its
screen turns with it. To change the list, edit `_OFFERED` in `linux_screens.py`.

### Linux troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Device never connects, `lsusb` shows no Apple device | The cable, port or hub. Try another data cable, a port on the laptop itself, or a powered hub. Several devices on one bus-powered hub can reset each other. |
| `cannot reach usbmux` in the log | usbmuxd starts when a device is plugged in. Plug it in; it is not an error with no device. |
| `CONNREFUSED` | The app is not open in the foreground on the device. |
| Tray icon missing | Install `gir1.2-ayatanaappindicator3-0.1` and `python3-pystray`, and check `gnome-extensions list --enabled` includes `ubuntu-appindicators`. |
| Your own monitors end up at a smaller size or switched off | CTML was killed (not quit) while a device was connected. Mutter then falls back to an old saved layout: set them in Settings > Displays, or log out and in. |

The log is `xdisplay.log` next to `xdisplay_tray.pyw`.

### How it works on Linux

```
Mutter virtual monitor (RecordVirtual) ──▶ PipeWire ──▶ JPEG ──▶ usbmuxd (/var/run/usbmuxd) ──▶ device
```

The protocol session and the supervisor are the same code as on Windows. Only the screens and the
capture differ (`linux_screens.py`):

- **Screens.** One `RecordVirtual` monitor per device, bound to a RemoteDesktop session, which is
  what makes Mutter draw the pointer into the frames. A device that stays keeps its monitor when
  another arrives or leaves, so nothing reloads or blinks.
- **Your real monitors.** Mutter rearranges them when a virtual monitor appears or goes away, and
  falls back to a stale saved layout when the last one goes. CTML saves the real arrangement first
  and puts it back afterwards (a temporary change: your saved settings are not touched).
- **The pointer.** Mutter only sends a frame when something on the screen changes, so a pointer that
  merely moves would never be seen. `linux_flicker.py` keeps a 2x2 pixel patch in the bottom-right
  corner of each virtual screen changing by one colour step, which forces a repaint; the change is
  too small to change the JPEG, so an idle screen still sends only a keepalive each second.
- **Resizing.** A PipeWire capture stalls for good once its monitor is resized, so a pause over
  1.5 s rebuilds it.

## Uninstall or repair

- Installed: **Settings > Apps > CTML** (Modify or Uninstall), or "Repair or uninstall CTML" in
  the Start menu, or run the installer again. Repair reinstalls the driver and the on/off tasks.
  Uninstall removes the app, the driver and the tasks.
- Source: quit CTML, run `drivers\uninstall-vdd.ps1` as Administrator, delete the shortcuts and
  the folder.

Both leave `C:\VirtualDisplayDriver` (driver settings and their backups) for you to delete.

## How it works

```
Windows desktop ──▶ virtual monitor (MttVDD driver) ──▶ DXGI capture + pointer ──▶ JPEG
                                                                                    │
  device: CTML app (iPad 3) ◀───────── USB ◀── usbmux (Apple, 127.0.0.1:27015) ◀────┘
```

1. **Transport.** Apple's Mobile Device Service exposes usbmux on `127.0.0.1:27015`. The host
   asks it for the device and connects to the device app's port, 6789.
2. **Protocol.** The wire protocol (TLV records, a handshake, type-6 JPEG frames) comes
   from [HASHI](https://github.com/ASPRNG-PRGMR/hashi), a clean-room decode of Splashtop's agent
   that is byte-exact against a reference capture. CTML reuses its codecs unmodified.
3. **The screen.** The open-source Virtual Display Driver adds a monitor Windows extends onto.
   The host switches the device on and off through two scheduled tasks the installer registers
   (`XDisplayFastHost-VddOn` / `-VddOff`), so it needs no admin rights at run time. The tasks
   each run one fixed command on that one device.
4. **Capture.** DXGI Desktop Duplication (`dxcam`) only produces a frame when screen content
   changes, and never includes the hardware cursor. So the host caches the last frame and draws
   the pointer into a copy on every tick: a pointer-only move costs about 10 ms instead of
   stalling until the next desktop change. This is why the pointer is smoother than stock.
5. **Sessions.** The device accepts one handshake per session, so each device has its own loop:
   connect, wait for a screen, stream until the link drops (a send that blocks for 3 s counts as
   dropped), repeat. A supervisor alone changes the displays: it sets the driver's monitor count
   to the number of live sessions and pauses every capture while it does.

## Development

### Layout

| Path | What it is |
| --- | --- |
| `m0_host.py` | One protocol session; also the CLI (`--help`) |
| `windows_capture.py` | Windows: DXGI capture with the pointer painted in |
| `linux_screens.py`, `linux_flicker.py` | Linux: Mutter virtual monitors, PipeWire capture, pointer repaint |
| `install-linux.sh` | Linux: installs packages, runs the tests, adds the app-menu entry |
| `layouts.py` | The log folder and each device's remembered screen layout |
| `sessions.py` | One session per device, and the supervisor |
| `screens.py` | One monitor per device, remembered layouts, pausable capture |
| `display_ctl.py` | Windows: finds, attaches, detaches and switches the virtual monitors |
| `xdisplay_tray.pyw` | The tray app; `--check` captures one frame and exits |
| `app_icon.py` | Tray and installer icon states, from `CTML-icon.webp` |
| `drivers/` | Driver install and uninstall scripts, mode list, the signed driver |
| `tests/` | Offline tests: no device, no admin, no virtual display |
| `setup.ps1`, `make-shortcuts.ps1`, `package.py` | Source install and zip |
| `build.ps1`, `installer.iss` | The installer |
| `ipad/` | The iPad 3 device app; see [its README](ipad/README.md) |
| `vendor/hashi` | Protocol codecs (git submodule) |

### Run it

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m unittest             # all tests
.venv\Scripts\python m0_host.py              # auto mode in a console
.venv\Scripts\python m0_host.py --output 1   # stream an existing monitor once (mirror)
```

### Build the installer

`build.ps1` runs the tests, packs the app with PyInstaller, checks that the packed app can capture
a frame on its own, and compiles `dist\CTML-Setup.exe` with Inno Setup. One-time tools:

- `.venv\Scripts\python -m pip install pyinstaller==6.22.3`
- Inno Setup 7 installed into `tools\inno` (`innosetup-7.1.1-x64.exe /CURRENTUSER /DIR=...\tools\inno`)

The installer must stay 64-bit (`SetupArchitecture=x64`): a 32-bit setup starts 32-bit PowerShell,
which cannot find `pnputil`, and the driver step fails.

### Conventions

- Tests first for behaviour changes; `python -m unittest` must pass before every commit.
- Commits follow Conventional Commits: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`, `build:`, `chore:`.
- Keep `vendor/hashi` unmodified; update it with `git submodule update --remote`.

## Limits

- **Black bars on notched iPhones.** Splashtop's app predates notched phones, so iOS runs it in an
  iPhone 8 Plus-sized 16:9 box (it reports 2208x1244). No resolution can fill the rest of the
  screen; that needs a new iOS app.
- Touch works with the CTML iPad app only: one finger is the mouse (tap clicks, drag drags, hold
  right-clicks). No scrolling or multi-touch yet. On Windows it is untested.
- The pointer is a plain arrow, not the current Windows cursor shape.
- Full JPEG frames only; the protocol's diff frames are not used.
- Linux needs GNOME on Wayland. A 2x2 pixel patch sits in the corner of each Linux screen, and the
  starting size is 2048x1536 for every device (an iPhone wants 2208x1244; change it once).
- Not tested on Linux: an iPhone 13 Pro Max, three devices at once, or hardware other than the above.

## Credits and licences

- [HASHI](https://github.com/ASPRNG-PRGMR/hashi): protocol codecs, MIT or Apache-2.0.
- [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver) 26.12.3:
  MIT, signed by SignPath Foundation.
- Python packages: Pillow, dxcam, numpy, comtypes, pystray (LGPLv3), six.
- Not affiliated with Splashtop or Apple. Splashtop Wired XDisplay is Splashtop's product.
