#!/bin/bash
# liverec.sh ISO OUTDIR SECONDS [p2]: boot, Arcade NORMAL, play (shot + wiggle), savestate, replay -> OUTDIR/live.card
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
# Needs PCSX2.ini [Pad2] keys for p2 (Up I, Down K, Left J, Right L, Cross N, Circle M, Start P) and the menus at
# GAME LOGIC / SLOWDOWN ARCADE on the session card. Reads the recording from RAM (0x01D00000) mid-game: its end
# checkpoint is not final, so replay_check reports the end as differing; the per-update checks are what count.
S=${WORK:?set WORK (tools/pcsx2_session/README.md)}; export DISPLAY=:50; c=$ROOT/tools/pcsx2_session/ctl.sh; SD=$S/ext/pcsx2/build/bin/sstates
ISO=$1; O=$2; T=$3; mkdir -p "${O:?}"; rm -f "${O:?}"/*.p2s
bash "$ROOT/tools/pcsx2_session/session.sh" $ISO >/dev/null 2>&1
sleep 2; $ROOT/tools/pcsx2_session/tomenu.sh >/dev/null; $c key x 0.15; sleep 3; $ROOT/tools/pcsx2_session/tomenu.sh >/dev/null
$c key x 0.15; sleep 2; $c key x 0.15; sleep 2; $c key x 0.15
sleep 3; [ "$4" = p2 ] && $c key p 0.2; sleep 8
$c down z; [ "$4" = p2 ] && $c down n
for i in $(seq 1 $((T / 2))); do $c key Left 0.6; [ "$4" = p2 ] && $c key l 0.6; sleep 0.7; $c key Right 0.6; [ "$4" = p2 ] && $c key j 0.6; sleep 0.7; done
$c up z; $c up n; $c key F1 0.1; sleep 4; cp "$(ls -t $SD/*.p2s | head -1)" $O/end.p2s
pkill -9 -f pcsx2-qt
cd "$ROOT"; python3 - "$O" "${TEMPLATE:?set TEMPLATE to a card with an Arcade replay (the recording replaces it)}" <<'PY'
import sys, struct
sys.path.insert(0,'scripts'); sys.path.insert(0,'tools')
from p2s_tools import load_ee
from pathlib import Path
from mame_to_replay import Card, write_file, adler
O=sys.argv[1]
r=load_ee(Path(O+"/end.p2s"))
hs=struct.unpack_from("<I",r,0x01D00000+12)[0]; upd=struct.unpack_from("<I",r,0x01D00000+20)[0]-2
d=bytearray(r[0x01D00000:0x01D00000+hs+0x100000]); pos=hs; n=0
while n<upd:
    op=d[pos]; pos+=1
    if op==0x83: pos+=12
    elif op==0x82: pos+=1+d[pos]*14
    elif op in (0x84,0x81): pos+=1+d[pos]*2
    elif op<0x80: n+=op+1
    elif op==0x80:
        m=d[pos]|d[pos+1]<<8|d[pos+2]<<16; pos+=3+2*bin(m).count('1'); n+=1
    else: raise SystemExit(f"bad op {op:#x} at {pos}")
d=d[:pos]; struct.pack_into("<I",d,16,pos-hs); struct.pack_into("<I",d,20,n); struct.pack_into("<I",d,4,adler(bytes(d[8:])))
open(O+"/REPLAY.DAT","wb").write(d)
card=bytearray(open(sys.argv[2],"rb").read()); c=Card(bytes(card))
t=[(f,cl,ln) for f,sz,cl,ln in c.walk() if sz is None and f.startswith("BISLPM-66301R") and "/" not in f][0]
write_file(card,c,t[1],t[2],"REPLAY.DAT",bytes(d)); open(O+"/live.card","wb").write(card); print("updates",n)
PY
