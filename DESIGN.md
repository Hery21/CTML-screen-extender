# Fast XDisplay Host — Design

A custom host that drives the **stock Splashtop Wired XDisplay app** already on your iPad 3,
but sends frames smarter than Splashtop's own `SWXDAgent.exe` to cut latency.

> You keep using the iPad app you already have. We only replace the Windows/Linux side.
> Target first: **Windows 11** (known-good reference + easy capture). Ubuntu port is a later milestone.

---

## 1. What we're bound by (all verified by reverse engineering)

| Fact | Source | Consequence for us |
|---|---|---|
| iPad app only ever negotiates **JPEG / diff-JPEG**. No H.264. | 168 logged sessions + handshake decompile + live registry test | Our codec is JPEG. Don't fight it. |
| Transport is **usbmux over USB** (libimobiledevice), device port `34074` | `CProbeUsbmuxd` decompile | Reuse Apple Mobile Device Service (installed with iTunes/Apple Devices). |
| Framing: **TLV** — 1 type byte + 24-bit big-endian length + payload | decompile | ~10 lines of code. |
| type `5`=control (JSON), `6`=image/JPEG, `7`=input (touch→host) | decompile | Three message kinds, that's all. |
| Handshake: `04`→HELLO, `05`→READY, `0xfe/0xff`→`0xfc`; sends `feature`; parses v2 **"extra data"** JSON; negotiates `diff_jpeg` | `DoHandshake` decompile | Copy exactly from HASHI + our notes. |
| Stock app runs the virtual display at **1280×720**, not the iPad's native 2048×1536 | log: `UpdateMonitorInfo (1280x720)` | We can pick resolution → big latency lever. |
| USB 2.0 on iPad 3 ≈ **35–40 MB/s** | hardware | A full 1280×720 JPEG is cheap; a full 2048×1536 is not. diff-JPEG makes it a non-issue. |

**HASHI** (github.com/ASPRNG-PRGMR/hashi, MIT/Apache) already implements transport +
handshake + framing + **full**-JPEG display in Python — on Linux only. It is our protocol
reference and starting skeleton. It never implemented diff-JPEG or Windows capture; those are
the two things we add.

---

## 2. Why the stock app lags (and where our wins come from)

Stock `SWXDAgent.exe` paces at a fixed **60 fps** (`fps(60)` in every log line) and leans on
full JPEG frames. On a USB-2.0-bound iPad 3 that means: encode and ship a whole frame 60×/sec
whether or not anything changed, and queue them — so what you see is always a little behind.

Three host-side levers, in order of payoff:

1. **diff-JPEG** — send only the screen regions that changed. A blinking cursor or a line of
   typed text is a few KB, not a whole frame. This is the headline win.
2. **Damage-driven capture** — DXGI Desktop Duplication hands us the OS's *dirty rectangles*
   for free. Capture/encode/send only when the screen actually changes, instead of 60 fps.
   Dirty rects and diff-JPEG are the same idea end to end — the OS already tells us what to send.
3. **Zero buffering** — bounded queues of size 1, drop stale frames. Latency over throughput.

Resolution (lever 0) is a dial on top: 1280×720 like stock, or lower for less to push.

---

## 3. Architecture

```
            ┌─────────────────────────────────────────────┐
            │                 Fast Host                    │
 Windows    │                                              │
 desktop ──►│  CAPTURE        ENCODE          TRANSPORT     │──USB──► iPad
 (virtual   │  DXGI dirty ─►  JPEG per    ─►  usbmux + TLV  │        (stock
  display)  │  rects          dirty tile      framing       │◄──USB── XDisplay
            │     ▲                              │           │         app)
            │     │           INPUT  ◄───────────┘ (type 7)  │
            │     └── damage-paced   inject via SendInput    │
            └─────────────────────────────────────────────┘
```

Five layers. Only **Capture** is genuinely new work; the rest is port-from-HASHI + small adds.

### 3.1 Transport  *(port from HASHI, ~as-is)*
- Connect to the iPad through usbmux (Apple Mobile Device Service on Windows).
- Python: `pymobiledevice3` for the usbmux connect + device port tunnel, or talk to the
  usbmux pipe directly if pymobiledevice3 fights us.
- TLV read/write: trivial once ported.

### 3.2 Handshake  *(port from HASHI + our decompile notes)*
- Exact byte sequence from `DoHandshake`; send `feature`, parse `extra data`, request `diff_jpeg`.
- **Open item:** the exact on-wire layout of a *diff frame* (rect coords + JPEG blob per rect)
  is the one piece HASHI never did and we only partly have. See §5.

### 3.3 Capture  *(NEW — the real work)*
- **DXGI Desktop Duplication** via `dxcam` (or direct `d3d11` if we need the raw dirty-rect
  metadata dxcam hides). DXGI gives us changed regions directly — exactly what diff-JPEG needs.
- **Extend, not mirror:** we need a virtual display to capture.
  - *Lazy first choice:* reuse the **Splashtop virtual display already installed** (LuminonCore
    `XDISPLAY`, the `\\.\DISPLAY5` in the logs). It's a standard WDDM monitor — any capture can
    read it. Risk: enabling/arranging it may be tied to `SWXDAgent.exe`; if we can't toggle it
    independently, fall back to a generic IDD virtual display (`usbmmidd` / IddSampleDriver).

### 3.4 Encode  *(small add)*
- `PyTurboJPEG` (libjpeg-turbo, SIMD). Encode each dirty tile, not the whole frame.
- Quality dial exposed; start ~80, tune down if USB-bound.

### 3.5 Input  *(port from HASHI)*
- Receive touch (type 7), map iPad coords → virtual-display coords, inject with `SendInput`.

### 3.6 Pipeline
- Three threads: capture → encode → send, each joined by a **queue of maxlen 1** that drops the
  old frame on overflow. Never block the capture on a slow send. No frame older than "now".

---

## 4. Build milestones

| # | Goal | Proves |
|---|---|---|
| **M0** | Run HASHI's transport+handshake on Windows; feed it a dumb full-screen DXGI grab | We can talk to the iPad from Windows at all |
| **M1** | Extend (not mirror) onto a virtual display; show the desktop | Capture + display path works |
| **M2** | DXGI dirty-rects → diff-JPEG; measure latency vs stock | The headline win is real |
| **M3** | Tune resolution / quality / tile size / thread count / queue policy | Squeeze the last ms |
| **M4** (later) | Port **Capture** to Ubuntu (PipeWire/KMS); keep Transport/Handshake/Encode/Input | Your original Linux goal |

M0–M1 are mostly porting. M2 is where the latency actually drops.

---

## 5. Risks / open items (worth settling before M2)

1. **Diff-frame wire format** — exact structure of a `diff_jpeg` payload (per-rect header +
   JPEG). HASHI doesn't have it. Two ways to nail it: (a) decompile the diff-JPEG *send* path in
   `SWXDAgent.exe`, or (b) capture stock USB traffic during a session. (a) is cleaner and we
   already have the toolchain. **This is the one thing that can block M2.**
2. **Independent control of the Splashtop virtual display** — can we enable/position it without
   `SWXDAgent.exe` running? If not, use a generic IDD driver instead.
3. **usbmux on Windows** — pymobiledevice3 vs raw usbmux socket; confirm it tunnels the device
   port cleanly while the stock agent is *not* running (only one host can own the iPad at a time).

## 6. Tech stack

Python 3.11+, `pymobiledevice3`, `dxcam` (DXGI), `PyTurboJPEG`, `numpy`.
**Not Rust** — at 1280×720 the bottleneck is USB transfer and capture latency, not CPU; Python
drives the pipeline fine and iterates far faster against a protocol we're still learning. Revisit
only if M3 shows encode/copy as the measured bottleneck (it won't at these sizes).
