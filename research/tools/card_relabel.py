#!/usr/bin/env python3
"""Relabel a replay on a memory card image to another replay format (test only: the PS2 then plays it under that
format's rules). Fixes the checksum and the page ECC.

    python3 research/tools/card_relabel.py IN.ps2 OUT.ps2 NAME_PART FORMAT
"""
import sys,struct
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'tools'))
from mc_read import Card, ecc
from replay_check import adler
src,dst,want,ver=sys.argv[1],sys.argv[2],sys.argv[3],int(sys.argv[4])
d=bytearray(open(src,'rb').read()); c=Card(bytes(d))
for path,length,cl,_ in c.walk():
    if length is None or want not in path or not path.endswith('REPLAY.DAT'): continue
    data=bytearray(c.read(cl,length))
    print(path,'version',struct.unpack_from('<I',data,8)[0])
    struct.pack_into('<I',data,8,ver); n=sum(struct.unpack_from("<2I",data,12)); struct.pack_into("<I",data,4,adler(bytes(data[8:n])))
    phys=(c.alloc_offset+c.chain(cl)[0])*c.ppc  # first page
    off=phys*c.raw
    d[off:off+16]=data[:16]
    page=bytes(d[off:off+512])
    if c.raw > 512: d[off+512:off+512+12]=b''.join(ecc(page[k:k+128]) for k in range(0,512,128))
open(dst,'wb').write(d)
c2=Card(bytes(d))
for path,length,cl,_ in c2.walk():
    if length and want in path and path.endswith('REPLAY.DAT'):
        x=c2.read(cl,length); print('now',struct.unpack_from('<I',x,8)[0],'adler ok',adler(x[8:sum(struct.unpack_from('<2I',x,12))])==struct.unpack_from('<I',x,4)[0])
