#!/usr/bin/env python3
"""List MOVW/MOVT/MOV/MOVS immediates in Thumb-2 address ranges of a fat armv7 Mach-O slice at 16384.

  python3 thumbimm.py BINARY START-END [START-END ...]   (hex VM addresses, image base 0x4000)

A quick way to find constants (ports, sizes, socket options) without a disassembler.
"""
import struct,sys
d=open(sys.argv[1],'rb').read(); SL=16384; VB=0x4000
def rd(a): return struct.unpack_from('<H',d,SL+a-VB)[0]
def imm_t2(i,imm3,imm8):
    v=(i<<11)|(imm3<<8)|imm8
    if v>>10==0:
        t=(v>>8)&3; x=v&0xff
        return [x,(x<<16)|x,(x<<24)|(x<<8),x*0x01010101][t]
    r=v>>7; x=0x80|(v&0x7f); return ((x>>r)|(x<<(32-r)))&0xffffffff
for rng in sys.argv[2:]:
    lo,hi=[int(x,16) for x in rng.split('-')]; a=lo; print('==',rng)
    while a<hi:
        h=rd(a)
        if (h>>11) in (0x1d,0x1e,0x1f):
            h2=rd(a+2)
            if (h&0xfbf0)==0xf240 or (h&0xfbf0)==0xf2c0:
                imm=((h&0xf)<<12)|(((h>>10)&1)<<11)|(((h2>>12)&7)<<8)|(h2&0xff)
                print(hex(a),'movt' if h&0x80 else 'movw','r%d'%((h2>>8)&0xf),hex(imm),imm)
            elif (h&0xfbef)==0xf04f:
                print(hex(a),'mov.w r%d'%((h2>>8)&0xf),hex(imm_t2((h>>10)&1,(h2>>12)&7,h2&0xff)))
            a+=4
        else:
            if (h>>11)==4: print(hex(a),'movs r%d'%((h>>8)&7),hex(h&0xff),h&0xff)
            a+=2
