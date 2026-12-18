# XDisplay wire protocol, device side

What this app must do to stand in for Splashtop's Wired XDisplay iOS app. Labels:
**Seen** means read in decompiled code or in a recorded capture; **Inferred** means reasoned from
it, not observed.

Sources:

- the XDisplay 1.2.3 iPad binary, decompiled with Ghidra (see [research](research/ipa-analysis.md));
- HASHI's decode of Splashtop's Windows agent, validated byte for byte against a capture of a real
  session with an iPad 3 ([`vendor/hashi/docs/fedora-startup-handshake.md`](../../vendor/hashi/docs/fedora-startup-handshake.md));
- a live run on 2026-12-18: CTML (which sends HASHI's sequence) streamed to the user's iPad 3 and
  iPhone 13 Pro Max running the App Store XDisplay app.

## Transport (seen)

- The app is the **server**: TCP on `127.0.0.1:6789`, `listen`, one host at a time.
- The PC reaches it over USB through usbmux (Apple Mobile Device Service on Windows,
  `127.0.0.1:27015`; `usbmuxd` elsewhere), which forwards to the device's loopback port.
- The original sets `SO_NOSIGPIPE` and a 10 s receive timeout on the accepted socket. CTML sends a
  frame or a probe at least once a second, so 10 s of silence means the host is gone.

## Records (seen)

```
[type:1][length:3][payload:length]
```

| type | byte order | meaning |
| --- | --- | --- |
| 1 / 5 | 1 little-endian, 5 big-endian | handshake (three 32-bit fields) |
| 2 / 6 | same | one JPEG frame |
| 3 / 7 | same | control from device to host (input, resolution) |
| 4 | none, always `04 00 00 00` | byte-order probe, also a keepalive |

Types 5–7 carry the length and every field big-endian; types 1–3 little-endian. The device answers
in the byte order of the record it is answering. Unknown types are read and ignored.

## Startup (seen, both sides)

| # | host → device | device → host |
| --- | --- | --- |
| 1 | `04 00 00 00` | `04 00 00 00` (host checks byte 0 only) |
| 2 | `05 00 00 0c` + (1, 0, 0) hello | `05 00 00 0c` + (2, width, height) |
| 3 | `05 00 00 0c` + (0xFE, 0, 0) ready | `05 00 00 0c` + (0xFF, 0, 0) |
| 4 | `05 00 00 0c` + (0xFC, 5 little-endian, 0) | `05 00 00 0c` + (0xFD, 0, 0) |
| 5+ | `06 LL LL LL` + JPEG, repeated | nothing required |

Step 4: the host treats the reply as an optional JSON "capability" block. A real device sends the
`0xFD` record, which is not JSON, so the host falls back to plain JPEG frames. That is what we want.

The device rule behind every handshake reply (from 1.2.3's `-[WiredDisplayRx handshake:]`):

| field 0 received | reply field 0 | reply fields 1, 2 |
| --- | --- | --- |
| 1 | 2 | width, height in pixels |
| 0xFE | 0xFF | 0, 0 |
| anything else | 0xFD | 0, 0 |

CTML also sends a handshake with field 0 = 1 and the new frame size whenever its monitor size
changes ("reconfig video"). By the rule above the device answers with its own size again; the host
ignores the answer. The original app sizes its picture from each JPEG, not from this message.

Width and height: the original reports its view size times the screen scale, so **2048×1536** on
an iPad 3 in landscape. The host rounds each up to a multiple of 4.

## Frames (seen)

Each type-6 payload is one complete baseline JPEG. CTML sends a new one when the screen changes
and repeats the last one once a second otherwise. The protocol also has a differential-JPEG mode
that the host only enables if the device advertises `{"diff_jpeg": true}` at step 4; we do not.

## Device → host control, type 3/7 (seen in 1.2.3, unused by CTML)

16 bytes: header (length 12), then `event, x, y` as 32-bit values (floats truncated).

| event | meaning | x, y |
| --- | --- | --- |
| 0x70 | screen size changed (rotation) | width, height in pixels |
| 5 / 6 | left button down / up | position |
| 8 / 9 | right button down / up | position |
| 0x0A | pointer move | position |
| 0x8B | relative pointer move | dx, dy |
| 0x0B | scroll | dx, -dy |

Positions are in pixels of the received frame (**inferred**). CTML discards everything the device
sends after startup, so input needs host work before it is useful.

## Not established

- The 0x70 resolution message and the input events have never been seen on the wire.
- Whether a host other than CTML (Splashtop's own agent) needs anything beyond step 4.
