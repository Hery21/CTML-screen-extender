# CTML Screen: handoff and rules for agents

Read this first. It records what was decided and found on 2026-12-18 (Windows PC session), so a new
session on the build machine can carry on without asking again.

## Goal

Replace Splashtop's **Wired XDisplay** app on the user's **iPad 3** (A5X, armv7, iOS 9.3.5,
**jailbroken**) with our own app, so the whole extended-screen setup is free of third-party code.
The PC side is already ours: **CTML** (the Windows host at the root of this repository, tray app "iDevice Screen Extender")
adds a Windows virtual monitor and streams it over USB. This app is the device side.

Must also be **faster** than XDisplay on the A5X. Why XDisplay is slow and what we do instead:
[docs/research/ipa-analysis.md](docs/research/ipa-analysis.md).

## Status

| Piece | State |
| --- | --- |
| Protocol | Decoded and documented: [docs/protocol.md](docs/protocol.md). Checked against HASHI's codecs. |
| `src/proto.c` | Written test-first. **Not yet compiled by a real C compiler**: the Windows PC has none. Its logic was checked by a throwaway Python mirror running `tests/check_proto.py`. |
| App (`src/*.m`) | Written, **never compiled or run**. |
| Build | Theos, armv7, iOS 9.3 SDK. Never run for this repo. |
| Install | Jailbreak: Theos `.deb` over SSH. Never run. |

CTML already drives the user's iPad 3 with the stock XDisplay app at 1024×768, 30–35 fps when the
screen changes. Use that as the baseline to beat.

## First steps on the build machine

1. `git submodule update --init` at the repository root (HASHI, needed by the tests).
2. `python3 tests/check_proto.py`. It must print `proto: ok`. This is the first real compile of
   `proto.c`; fix anything it finds test-first.
3. Install Theos and the iOS 9.3 SDK (see `../ipad3-hello/CLAUDE.md`; on Linux the armv7 link is
   unproven, fall back to cctools-port if it fails).
4. `./build.sh` builds `packages/*.deb`.
5. Install on the iPad (jailbroken, AppSync installed), over USB, no SSH and no password: zip
   `.theos/_/Applications/CTMLScreen.app` as `Payload/CTMLScreen.app` into an `.ipa`, then
   `ideviceinstaller install CTMLScreen.ipa`. Verified on the iPad 3. The SSH route
   (`make install`) fails on modern OpenSSH clients: the device only offers `ssh-rsa`, so it needs
   `-oHostKeyAlgorithms=+ssh-rsa -oPubkeyAcceptedAlgorithms=+ssh-rsa`, and the user types the password.
6. Quit XDisplay on the iPad, open **CTML Screen**, start CTML on the PC. Expect "Waiting for the
   PC…" then the desktop. Compare smoothness with stock XDisplay.

Without CTML, `tools/mock_agent.py` streams numbered JPEGs to the app and prints what it sends back
(`--selftest` runs offline).

## Layout

| Path | What |
| --- | --- |
| `src/proto.c`, `src/proto.h` | Protocol state machine, plain C, no Apple APIs, unit tested |
| `src/HostListener.*` | Socket server on 127.0.0.1:6789, one connection at a time |
| `src/FrameDecoder.*` | JPEG to a Core Animation-ready bitmap, off the main thread |
| `src/ScreenViewController.*` | Full-screen layer, status text, newest-frame-only pipeline |
| `src/AppDelegate.*`, `src/main.m` | Boilerplate |
| `tests/` | `check_proto.py` drives `proto_test.c` with HASHI-encoded host streams |
| `tools/mock_agent.py` | Stand-in PC host for manual tests |
| `tools/re/` | Scripts used to analyse the XDisplay IPA |
| `../vendor/hashi` | Host-side codecs (MIT or Apache-2.0), the repository's submodule, do not modify |

## Rules

- **TDD.** Write or extend a failing test, then the code. `python3 tests/check_proto.py` must pass
  before every commit that touches `src/proto.*`. App code (UIKit) has no unit tests yet; keep
  logic out of it and in plain C where it can be tested.
- **Commits**: small and frequent, Conventional Commits (`feat:`, `fix:`, `refactor:`, `test:`,
  `docs:`, `build:`, `chore:`). Keep refactors and behaviour changes in separate commits. Commit
  only; push when the user asks.
- **Style**: C and Objective-C per `.clang-format` (WebKit base, 110 columns). One class per file.
  Comments say why, not what.
- **Minimal**: no feature, option or abstraction nobody asked for. Say what was skipped and what is
  unverified. Never report an unrun build or test as passing.
- **Clean room**: no Splashtop code, assets or wording in the repo. The IPA and decompiled output
  stay outside it. Facts from them go in `docs/` in our own words.
- **Privacy**: no device UDIDs, passwords or personal details in code, docs or commits.

## Not done or not known

- Touch input: the app sends nothing; CTML ignores device input today (needs host work first).
- Portrait and rotation: landscape only; the size is reported once per connection.
- `kCGImageSourceShouldCacheImmediately` would avoid one bitmap copy; the explicit draw was chosen
  because it is certain to decode off the main thread. Measure before changing.
- Whether iOS 9 invalidates the listening socket when backgrounded (the code recreates it if so).
