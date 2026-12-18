# CTML Screen

An iPad 3 app that shows a Windows PC's extended screen over USB, driven by
[CTML](../README.md), the Windows host in this repository. It replaces Splashtop's Wired XDisplay app: it listens where XDisplay
does (`127.0.0.1:6789`, reached through usbmux) and speaks the same protocol, so CTML needs no
changes.

Built for the A5X (armv7, iOS 9.3.5, 1 GB RAM). Faster than XDisplay because:

- each JPEG is decoded on a background queue into a bitmap Core Animation can use as is
  (XDisplay decoded on the main thread inside a `UIImageView`);
- only the newest frame is kept, so a slow frame is dropped instead of building up lag;
- the main thread only swaps one layer's contents.

**Status: written, not yet compiled or run on the device.** See [AGENTS.md](AGENTS.md).

## Requirements

- A jailbroken iPad 3 with OpenSSH (and `uicache`, from UIKit Tools).
- A build machine with [Theos](https://theos.dev) and the iOS 9.3 SDK, Python 3 and a C compiler.
- CTML on the Windows PC.

## Build and install

```sh
git clone --recurse-submodules https://github.com/Hery21/CTML-screen-extender && cd CTML-screen-extender/ipad
python3 tests/check_proto.py      # protocol tests, against HASHI's host codecs
./build.sh                        # tests, then packages/*.deb for armv7
iproxy 2222 22 &                  # SSH to the iPad over USB (libimobiledevice)
make install THEOS_DEVICE_IP=localhost THEOS_DEVICE_PORT=2222
```

Then on the iPad open **CTML Screen** (quit XDisplay first: only one app can own port 6789), and
start CTML on the PC.

To try the app without CTML: `python3 tools/mock_agent.py --jpeg frames/` streams JPEG files to it
and prints what it sends back.

## Layout

| Path | What |
| --- | --- |
| `src/proto.c` | Protocol state machine, plain C, tested on any machine |
| `src/HostListener.m` | Socket server and connection loop |
| `src/FrameDecoder.m` | JPEG to a Core Animation-ready bitmap |
| `src/ScreenViewController.m` | Full-screen view and the newest-frame pipeline |
| `tests/` | Protocol tests |
| `docs/protocol.md` | The wire protocol, device side |
| `docs/research/ipa-analysis.md` | How XDisplay 1.2.3 works and why it is slow |
| `tools/` | Mock PC host and the IPA analysis scripts |
| `../vendor/hashi` | Host-side protocol codecs (the repository's submodule) |

## Limits

- Landscape only; the screen size is reported once per connection.
- No touch input yet: CTML ignores input from the device.

## Credits

- [HASHI](https://github.com/ASPRNG-PRGMR/hashi) (MIT or Apache-2.0): host-side codecs used by the
  tests.
- Not affiliated with Splashtop or Apple.
