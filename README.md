# CTML

**CTML** turns an iPhone or iPad running **Splashtop Wired XDisplay** into an extra screen for a
Windows PC, over a USB cable. It replaces Splashtop's own Windows agent with a host that keeps the
pointer smooth. The app on the device stays exactly as it is. For the iPad 3 there is also our own device app, in [`ipad/`](ipad/README.md) (in
development), which replaces XDisplay there too.

- **Extends, not mirrors.** Windows gets a real third monitor you can arrange, resize and drag
  windows onto.
- **Appears only when needed.** The extra screen exists while the device is plugged in with
  XDisplay open, and disappears completely when you unplug.
- **Several devices at once.** Each iPhone or iPad plugged in gets its own screen.
- **Smooth pointer.** The pointer is drawn into every frame as it moves (52 to 90 fps in testing),
  instead of waiting for the screen content to change.
- **Lives in the tray.** Grey icon while waiting, colour while extending, red dot on an error.

## Contents

- [Install](#install)
- [Daily use](#daily-use)
- [Resolutions and refresh rates](#resolutions-and-refresh-rates)
- [Troubleshooting](#troubleshooting)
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
| Device | iPhone or iPad with **Splashtop Wired XDisplay** installed |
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
5. Open XDisplay on the device, plug it in, and tap **Trust** if the device asks.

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
2. Open XDisplay on the device and plug it in. Within a few seconds the extra screen appears on
   Windows and on the device.
3. Unplug, or close XDisplay, and the screen disappears. Plug back in and it returns where it was.
4. To stop, right-click the tray icon and choose **Quit**. The extra screens are removed.

### More than one device

Plug in another device and open XDisplay on it: Windows gets another screen, and each one can be
arranged and sized on its own. CTML remembers them per device. When a second device arrives or
leaves, the driver reloads, so the other screen freezes or blinks for a few seconds and Windows
may move some windows.

Only one copy runs at a time; starting it again says so.

## Resolutions and refresh rates

Change them in **Settings > System > Display** on the CTML screen, like any monitor. The host
follows a change mid-stream and tells the device the new size. Move the screen anywhere in the
layout; the pointer stays aligned.

Offered modes, at 60, 90 and 120 Hz:

| Shape | Sizes |
| --- | --- |
| Landscape | 3840x2160, 2560x1440, **2208x1244** (iPhone native), **2048x1536** (iPad 3 native), 1920x1080, 1600x1200, 1600x900, 1280x960, 1280x720, 1104x622, 1024x768, 1024x576, 960x540, 854x480 |
| Portrait | 1536x2048 (iPad 3), 1244x2208 (iPhone), 1080x1920, 900x1600, 768x1024, 720x1280, 622x1104, 576x1024, 540x960 |

Lower sizes make everything bigger on the device and send less data per frame.

To change the list, edit `drivers\vdd_settings.xml` and run Repair (installer) or `setup.ps1`
(source). **Keep sizes x rates under about 70.** Past that the driver silently creates no monitor
at all (119 failed, 68 and 70 worked), and the device sits on "connecting".

## Troubleshooting

The log is `xdisplay.log`: in `%LOCALAPPDATA%\iDeviceScreenExtender` for an installed copy,
or next to `xdisplay_tray.pyw` for a source install.

| Symptom | Cause and fix |
| --- | --- |
| Device stays on "connecting" | CTML is not running, or another host owns the device. Start CTML, quit Splashtop's agent, then close and reopen XDisplay. |
| Log: `on-task failed` | The virtual display could not be switched on. Run Repair, or `setup.ps1` as Administrator. |
| Log: `usbmuxd reports no devices` | Windows does not see the device: check the cable, unlock the device, tap Trust, and check Apple Devices is installed. |
| Log: `CONNREFUSED` | XDisplay is not open in the foreground on the device. |
| Installer: "display driver could not be installed" | Read `driver-install.log` in the install folder. |
| Black bars on a notched iPhone | Expected; see [Limits](#limits). |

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
  device: Splashtop Wired XDisplay ◀── USB ◀── usbmux (Apple, 127.0.0.1:27015) ◀────┘
```

1. **Transport.** Apple's Mobile Device Service exposes usbmux on `127.0.0.1:27015`. The host
   asks it for the device and connects to the XDisplay app's port, 6789.
2. **Protocol.** The XDisplay wire protocol (TLV records, a handshake, type-6 JPEG frames) comes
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
| `m0_host.py` | One protocol session and screen capture; also the CLI (`--help`) |
| `sessions.py` | One session per device, and the supervisor |
| `screens.py` | One monitor per device, remembered layouts, pausable capture |
| `display_ctl.py` | Finds, attaches, detaches and switches the virtual monitors |
| `xdisplay_tray.pyw` | The tray app; `--check` captures one frame and exits |
| `app_icon.py` | Tray and installer icon states, from `CTML-icon.webp` |
| `drivers/` | Driver install and uninstall scripts, mode list, the signed driver |
| `tests/` | Offline tests: no device, no admin, no virtual display |
| `setup.ps1`, `make-shortcuts.ps1`, `package.py` | Source install and zip |
| `build.ps1`, `installer.iss` | The installer |
| `ipad/` | iPad 3 app that replaces XDisplay on the device; see [its README](ipad/README.md) |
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

- **Black bars on notched iPhones.** XDisplay predates notched phones, so iOS runs it in an
  iPhone 8 Plus-sized 16:9 box (it reports 2208x1244). No resolution can fill the rest of the
  screen; that needs a new iOS app.
- Touch input from the device is ignored.
- The pointer is a plain arrow, not the current Windows cursor shape.
- Full JPEG frames only; the protocol's diff frames are not used.
- Windows only for now. A Linux host is possible: HASHI already runs on GNOME/Wayland.

## Credits and licences

- [HASHI](https://github.com/ASPRNG-PRGMR/hashi): XDisplay protocol codecs, MIT or Apache-2.0.
- [Virtual Display Driver](https://github.com/VirtualDrivers/Virtual-Display-Driver) 26.12.3:
  MIT, signed by SignPath Foundation.
- Python packages: Pillow, dxcam, numpy, comtypes, pystray (LGPLv3), six.
- Not affiliated with Splashtop or Apple. Splashtop Wired XDisplay is Splashtop's product.
