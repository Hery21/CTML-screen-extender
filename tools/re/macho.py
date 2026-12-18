#!/usr/bin/env python3
"""Print a 32/64-bit Mach-O's slices, sections, dylibs and selected string sections.

  python3 -X utf8 macho.py BINARY [SECTION ...]

SECTION names a __TEXT string section to dump (__cstring, __objc_methname, __objc_classname,
__objc_methtype). Pass `none` to print only the layout. Fat files: every slice is printed.
"""
import struct
import sys

CPU = {12: "arm", 0x100000C: "arm64"}
LC_SEGMENT, LC_SEGMENT_64 = 0x1, 0x19
LC_DYLIBS = (0xC, 0xD, 0x18 | 0x80000000, 0x8000001F)
LC_ENCRYPTION = (0x21, 0x2C)
STRING_SECTIONS = ("__cstring", "__objc_methname", "__objc_classname", "__objc_methtype")


def sections(b, p, cmd):
    """Yield (segment, section, file_offset, size) for one segment load command."""
    seg = b[p + 8:p + 24].split(b"\0")[0].decode()
    is64 = cmd == LC_SEGMENT_64
    nsect = struct.unpack_from("<I", b, p + (64 if is64 else 48))[0]
    first, size = p + (72 if is64 else 56), (80 if is64 else 68)
    for i in range(nsect):
        s = first + i * size
        name = b[s:s + 16].split(b"\0")[0].decode()
        if is64:
            sz = struct.unpack_from("<Q", b, s + 40)[0]
            off = struct.unpack_from("<I", b, s + 48)[0]
        else:
            sz, off = struct.unpack_from("<II", b, s + 36)
        yield seg, name, off, sz


def thin(b, name, wanted):
    is64 = struct.unpack_from("<I", b)[0] == 0xFEEDFACF
    ncmds = struct.unpack_from("<I", b, 16)[0]
    print(f"== slice {name} filetype={struct.unpack_from('<I', b, 12)[0]} ncmds={ncmds}")
    found, p = {}, 32 if is64 else 28
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", b, p)
        if cmd in LC_DYLIBS:
            off = struct.unpack_from("<I", b, p + 8)[0]
            print("  dylib", b[p + off:p + size].split(b"\0")[0].decode())
        elif cmd in LC_ENCRYPTION:
            print("  encryption cryptid", struct.unpack_from("<I", b, p + 16)[0])
        elif cmd in (LC_SEGMENT, LC_SEGMENT_64):
            for seg, sect, off, sz in sections(b, p, cmd):
                found[sect] = (off, sz)
                print(f"  {seg},{sect} size={sz}")
        p += size
    for sect in wanted:
        if sect in found:
            off, sz = found[sect]
            strings = [s.decode("utf-8", "replace") for s in b[off:off + sz].split(b"\0") if s]
            print(f"--- {sect} ({len(strings)})")
            print("\n".join(strings))


def main():
    data = open(sys.argv[1], "rb").read()
    wanted = [s for s in sys.argv[2:] if s in STRING_SECTIONS]
    if struct.unpack_from(">I", data)[0] == 0xCAFEBABE:
        for i in range(struct.unpack_from(">I", data, 4)[0]):
            cpu, _sub, off, size, _align = struct.unpack_from(">iiIII", data, 8 + 20 * i)
            thin(data[off:off + size], CPU.get(cpu, cpu), wanted)
    else:
        thin(data, "thin", wanted)


if __name__ == "__main__":
    main()
