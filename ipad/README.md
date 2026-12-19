# CTML app for the iPad 3

An iPad 3 app that shows a PC's extended screen over USB, driven by [CTML](../README.md), the host
in this repository (Windows, or Ubuntu with GNOME). It listens on `127.0.0.1:6789`, reached through
usbmux, and speaks the protocol in [docs/protocol.md](docs/protocol.md).

Built for the A5X (armv7, iOS 9.3.x, 1 GB RAM), so it is tuned for a slow CPU:

- up to two JPEGs decode at once, one per core, off the main thread;
- the image is handed to Core Animation undecoded, so iOS decodes it with its own fast path;
- only the newest frame is kept, so a slow frame is dropped instead of building up lag.

A small green counter in the top-left corner shows frames received and shown per second.

**Status:** built, installed and run on a jailbroken iPad 3 against CTML on Ubuntu. Not yet run
against the Windows host. See [AGENTS.md](AGENTS.md).

## Requirements

- A jailbroken iPad 3 with AppSync Unified (to install an unsigned app).
- A build machine with [Theos](https://theos.dev) and the iOS 9.3 SDK, Python 3, a C compiler and
  libimobiledevice (`ideviceinstaller`).
- CTML on the PC.

## Build and install

```sh
git clone --recurse-submodules https://github.com/Hery21/CTML-screen-extender && cd CTML-screen-extender/ipad
python3 tests/check_proto.py      # protocol tests, against HASHI's host codecs
THEOS=~/theos make stage FINALPACKAGE=1
mkdir -p /tmp/ctml/Payload && cp -r .theos/_/Applications/CTMLScreen.app /tmp/ctml/Payload/
(cd /tmp/ctml && zip -qr CTML.ipa Payload)
ideviceinstaller install /tmp/ctml/CTML.ipa     # over USB, no SSH
```

Then open **CTML** on the iPad and start CTML on the PC. Only one app can own port 6789 at a time.

`./build.sh` builds a `.deb` instead, for installing with `dpkg` over SSH.

To try the app without a host: `python3 tools/mock_agent.py --jpeg frames/` streams JPEG files to
it and prints what it sends back.

## Layout

| Path | What |
| --- | --- |
| `src/proto.c` | Protocol state machine, plain C, tested on any machine |
| `src/HostListener.m` | Socket server and connection loop |
| `src/FrameDecoder.m` | JPEG to a Core Animation-ready bitmap |
| `src/ScreenViewController.m` | Full-screen view and the newest-frame pipeline |
| `tests/` | Protocol tests |
| `docs/protocol.md` | The wire protocol, device side |
| `tools/` | Mock PC host, icon script and protocol analysis scripts |
| `../vendor/hashi` | Host-side protocol codecs (the repository's submodule) |

## Limits

- Landscape only; the screen size is reported once per connection.
- No touch input yet: CTML ignores input from the device.

## Credits

- [HASHI](https://github.com/ASPRNG-PRGMR/hashi) (MIT or Apache-2.0): host-side codecs used by the
  tests.
- Not affiliated with Splashtop or Apple.
