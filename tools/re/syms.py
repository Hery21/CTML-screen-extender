#!/usr/bin/env python3
"""Print the symbol table of the first slice of a fat 32-bit Mach-O: T = defined, U = imported.

  python3 -X utf8 syms.py BINARY
"""
import struct,sys
d=open(sys.argv[1],'rb').read()
off=struct.unpack_from('>I',d,16)[0]; b=d[off:]
ncmds=struct.unpack_from('<I',b,16)[0]; p=28
for _ in range(ncmds):
    cmd,cs=struct.unpack_from('<II',b,p)
    if cmd==2:
        so,ns,stro,strs=struct.unpack_from('<IIII',b,p+8)
        for i in range(ns):
            nx,ty,sec,desc,val=struct.unpack_from('<IBBhI',b,so+12*i)
            name=b[stro+nx:].split(b'\0')[0].decode('utf-8','replace')
            kind='U' if (ty&0xe)==0 and ty&1 else ('T' if ty&0xe==0xe else '?')
            if ty&0xe0: continue
            print(kind,hex(val),name)
    p+=cs
