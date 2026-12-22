#!/usr/bin/env python3
"""Check proto.c against the host side CTML actually runs (HASHI's codecs).

Builds a host stream with HASHI's encoders, runs it through xd_serve (tests/proto_test.c),
then parses every reply with HASHI's own decoders, the ones CTML uses to accept a device.

  python3 tests/check_proto.py [path/to/hashi/python]

Needs a C compiler (cc, or $CC) and the repository's HASHI submodule (git submodule update --init).
"""
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "..", "vendor", "hashi", "python"))
import hashi_startup as st  # noqa: E402
import hashi_stream as hs  # noqa: E402

big_jpeg = b"\xff\xd8" + bytes(range(256)) * 400 + b"\xff\xd9"  # > 64 KiB: uses all 3 length bytes
small_jpeg = b"\xff\xd8\x01\x02\xff\xd9"
legacy_hello = bytes([1, 4, 0, 0]) + struct.pack("<I", st.MSG_HELLO)  # native-order fallback

stream = (b"".join(st.host_startup_sequence())
          + hs.encode_reconfig_video(1024, 768)
          + hs.encode_image_record(big_jpeg)
          + st.encode_byte_order_probe()  # CTML-style keepalive between frames
          + hs.encode_image_record(small_jpeg)
          + bytes([7, 0, 0, 2]) + b"zz"  # unknown record: must be skipped
          + legacy_hello)

with tempfile.TemporaryDirectory() as tmp:
    exe = os.path.join(tmp, "proto_test")
    host, replies = os.path.join(tmp, "host.bin"), os.path.join(tmp, "replies.bin")
    subprocess.run([os.environ.get("CC", "cc"), "-std=c99", "-Wall", "-Werror", "-o", exe,
                    os.path.join(HERE, "proto_test.c"), os.path.join(ROOT, "src", "proto.c")], check=True)
    open(host, "wb").write(stream)
    run = subprocess.run([exe, host, replies], capture_output=True, text=True)
    assert run.returncode == 0, f"stream not fully consumed (exit {run.returncode})"
    r = open(replies, "rb").read()

frames = run.stdout.split()
assert frames == [str(len(big_jpeg)), "ffd8", str(len(small_jpeg)), "ffd8"], frames

assert st.probe_reply_accepted(r[0:4]) and r[0:4] == b"\x04\x00\x00\x00"
assert st.parse_hello_ack(r[4:20]) == (2048, 1536)
st.parse_ready_ack(r[20:36])
body_len = st.extra_data_length(r[36:40])
assert not st.diff_jpeg_enabled(r[40:40 + body_len])  # plain JPEG, like the real device
off = 40 + body_len
assert st.parse_hello_ack(r[off:off + 16]) == (2048, 1536)  # reconfig answered like the original app
off += 16


def event(at):
    """The pointer event record at r[at:at+16], as HASHI's TLV parser reads it."""
    rec = hs.parse_tlv_record(r[at:at + 4], r[at + 4:at + 16])
    return rec.tlv_type, rec.field0, rec.field1, rec.field2


assert event(off) == (7, hs.POINTER_DOWN, 1000, 700)  # answers the big frame, big-endian
off += 16
assert r[off:off + 4] == b"\x04\x00\x00\x00"  # keepalive echo
off += 4
assert event(off) == (7, hs.POINTER_UP, 1000, 700)
off += 16
assert r[off:off + 4] == b"\x01\x0c\x00\x00", r[off:off + 4].hex()  # legacy reply stays native order
assert struct.unpack("<III", r[off + 4:off + 16]) == (st.MSG_HELLO_ACK, 1536, 2048)  # the new size, after a turn
off += 16
assert event(off) == (3, hs.POINTER_MOTION, 3, 2)  # after the legacy record: little-endian type 3
assert len(r) == off + 16, f"{len(r) - off - 16} unexpected reply bytes"
with tempfile.TemporaryDirectory() as tmp:
    exe = os.path.join(tmp, "map_test")
    subprocess.run([os.environ.get("CC", "cc"), "-std=c99", "-Wall", "-Werror", "-o", exe,
                    os.path.join(HERE, "map_test.c"), os.path.join(ROOT, "src", "touchmap.c")], check=True)
    run = subprocess.run([exe], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout
with tempfile.TemporaryDirectory() as tmp:
    exe = os.path.join(tmp, "gesture_test")
    subprocess.run([os.environ.get("CC", "cc"), "-std=c99", "-Wall", "-Werror", "-o", exe,
                    os.path.join(HERE, "gesture_test.c"), os.path.join(ROOT, "src", "gesture.c")], check=True)
    run = subprocess.run([exe], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout
with tempfile.TemporaryDirectory() as tmp:
    exe = os.path.join(tmp, "screen_test")
    subprocess.run([os.environ.get("CC", "cc"), "-std=c99", "-Wall", "-Werror", "-o", exe,
                    os.path.join(HERE, "screen_test.c"), os.path.join(ROOT, "src", "screenstate.c")], check=True)
    run = subprocess.run([exe], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout
subprocess.run([sys.executable, os.path.join(HERE, "check_iphone_plist.py")], check=True)
print("proto: ok")
