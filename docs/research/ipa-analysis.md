# Research: Splashtop Wired XDisplay HD 1.2.3 (iPad)

Done on 2026-12-18 to learn how the app works and why it is slow on an iPad 3, before replacing it.
This file records findings and how to reproduce them. It contains no Splashtop code or assets:
the IPA and the decompiled output stay out of the repo.

## Target

| | |
| --- | --- |
| File | `Splashtop Wired XDisplay HD - Extend and Mirror v1.2.3 ... com.splashtop.wiredxdisplayipad-iOS7.0-(Clutch-2.0.4)-3.ipa` (7.8 MB, Clutch-decrypted) |
| Bundle id | `com.splashtop.wiredxdisplayipad`, version 1.2.3 (84686), iPad only |
| Built with | Xcode 8.1, iOS 10.1 SDK, minimum iOS 7.0 |
| Executable | `XDisplay`, 197 KB, one **armv7** slice, `cryptid 0`, **symbols not stripped** |
| Frameworks | Foundation, UIKit, CoreGraphics, QuartzCore, CoreFoundation, libobjc, libSystem; no OpenGL ES, no VideoToolbox |

Size: about 7.5 MB of the 7.8 MB is images (`Assets.car` 5.99 MB, eleven ~470 KB icons, launch
images). The code itself is 37 KB of `__text`.

## Classes

| Class | Role |
| --- | --- |
| `WiredDisplayRx` | Singleton. Socket server on 127.0.0.1:6789, receive loop, handshake, control sends |
| `WDRxMain` | The one view controller: status text, frame display, rotation, trial and rating prompts |
| `WDRxControl` | Gesture recognisers turned into mouse events |
| `ST2Button*` | Coloured buttons |
| `SRRatingPage`, `SRRatingPageTransition` | "Rate us / email support" sheet |
| `AppDelegate`, `__ARCLite__` | Boilerplate, ARC back-compat for iOS 7 |

Bloat a rebuild can drop: free-trial timer (6-minute limit keyed on the free bundle id), upgrade
and rating prompts, storyboards, asset catalog, ARCLite.

## Why it is slow on the iPad 3

Read in `-[WDRxMain gotJpegData:]` and its block, and in `-[WDRxMain resolution]`:

1. The network thread hands every frame to the **main queue**, which runs
   `+[UIImage imageWithData:]` and sets it on a `UIImageView`. UIImage decodes lazily, so the JPEG
   is decoded on the main thread at Core Animation commit, competing with touch handling.
2. **No frame dropping**: one main-queue block per frame, so a slow decode turns into growing lag.
3. Width and height constraints are reset to the image size per frame, adding layout passes.
4. It asks for `view size × screen scale`: **2048×1536** on an iPad 3, the most expensive size.

The A5X has two Cortex-A9 cores at 1 GHz and 1 GB RAM. This client decodes on a background queue
into a Core Animation-native bitmap, keeps only the newest frame, and lets the host choose a
smaller size (CTML offers 1024×768).

## Protocol

See [../protocol.md](../protocol.md). Key facts from this binary: port literal `0x1a85` (6789) in
`-[WDRxMain viewDidLoad]`; the receive loop in `-[WiredDisplayRx waitForPlug:]`'s block; header
bit-field `{wired_display_packet_header=b8b24}` in the method type strings; handshake templates at
`0x17fc0`–`0x17ff0` (`01 0c 00 00` + code 2 / 0xFF / 0xFD, control `03 0c 00 00`).

## How to reproduce

Tools in `tools/re/` (Python 3 stdlib, run on any OS). Keep the IPA and outputs outside the repo.

```sh
mkdir -p /tmp/xd && python3 -c "import zipfile,sys; zipfile.ZipFile(sys.argv[1]).extractall(sys.argv[2])" XDisplay.ipa /tmp/xd
python3 -X utf8 tools/re/macho.py /tmp/xd/Payload/XDisplay.app/XDisplay none          # slices, sections, dylibs
python3 -X utf8 tools/re/macho.py /tmp/xd/Payload/XDisplay.app/XDisplay __cstring __objc_methname
python3 -X utf8 tools/re/syms.py  /tmp/xd/Payload/XDisplay.app/XDisplay              # every method with its address
python3 tools/re/thumbimm.py /tmp/xd/Payload/XDisplay.app/XDisplay 101f4-1071a        # immediates in a Thumb range
```

Decompile with Ghidra 12.2 headless (needs JDK 21+; 25 used). Extract the armv7 slice first, since
the file is a fat binary with one slice at offset 16384:

```sh
python3 -c "import sys; d=open(sys.argv[1],'rb').read(); open(sys.argv[2],'wb').write(d[16384:16384+181008])" XDisplay XDisplay.armv7
analyzeHeadless /tmp/ghidra-proj xd -import XDisplay.armv7 -overwrite \
  -scriptPath tools/re -postScript DumpFns.java /tmp/decomp.c WiredDisplayRx WDRxMain WDRxControl
```

On Windows under the Claude desktop app, point `APPDATA` and `LOCALAPPDATA` at a scratch folder
for that command: Ghidra's OSGi cache fails ("The data file must be inside the data dir") under the
app's redirected `%APPDATA%`.

REA could not take this target on Windows: its native route wanted an x64 slice, and its Ghidra
route accepts PE files only and pins Ghidra 12.1 with JDK 25.
