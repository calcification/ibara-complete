#!/usr/bin/env python3
"""Turn a logic-analyzer recording of the board (sigrok .sr, or .bin) into one input word per board frame.

Record with `-O binary -o REC.bin`: sigrok rewrites a whole .sr for every 10 ms of data and dies after some minutes.

Channels (as wired for session 2): D0 up, D1 down, D2 left, D3 right, D4 shot, D5 bomb, D6 start, D7 vertical sync.
The inputs are active low (0 V while held). Vsync is a short low pulse once a frame; frame k starts at the k-th
falling edge. The board reads its inputs at a fixed point in the frame, PHASE microseconds after the falling edge,
so frame k's word is the input state at fall[k] + PHASE. (The phase is not known yet: fit it with the video.)

Output, one line per frame: "<frame> <hex word>", word bits as mame_server.lua takes them (U D L R B1 B2 B3 Start
Coin = bits 0..8). Coin is not wired: pass --coin FRAME to add a coin press of 6 frames there.

usage: la_frames.py REC.sr OUT.txt [--phase US] [--coin FRAME] [--info]
"""
import argparse, zipfile
import numpy as np

ap = argparse.ArgumentParser()
ap.add_argument('rec'); ap.add_argument('out')
ap.add_argument('--phase', type=float, default=0.0, help='microseconds after the vsync falling edge')
ap.add_argument('--coin', type=int, help='frame to add a coin press at (coin is not wired)')
ap.add_argument('--info', action='store_true', help='print timing and bounce statistics')
a = ap.parse_args()

if not zipfile.is_zipfile(a.rec):   # sigrok-cli -O binary: one byte per sample, at the 1 MHz asked for
    rate, s = 1e6, np.fromfile(a.rec, np.uint8)
else:
    z = zipfile.ZipFile(a.rec)
    meta = z.read('metadata').decode()
    rate = None
    for line in meta.splitlines():
        if line.startswith('samplerate='):
            v, u = line.split('=')[1].split()
            rate = float(v) * {'Hz': 1, 'kHz': 1e3, 'MHz': 1e6}[u]
    names = sorted((n for n in z.namelist() if n.startswith('logic-1-')), key=lambda n: int(n.rsplit('-', 1)[1]))
    s = np.frombuffer(b''.join(z.read(n) for n in names), np.uint8)
v = (s >> 7) & 1
e = np.flatnonzero(np.diff(v)) + 1
fall = e[v[e] == 0]
if a.info:
    p = np.diff(fall) / rate * 1e6
    print(f'{len(s) / rate:.1f} s at {rate / 1e6:g} MHz; {len(fall)} frames from {fall[0] / rate:.3f} s; '
          f'period median {np.median(p):.2f} us, mean {p.mean():.3f} us ({1e6 / p.mean():.4f} Hz), '
          f'outliers {int(np.sum(np.abs(p - np.median(p)) > 30))}')
t = fall + int(round(a.phase * rate / 1e6))
t = t[t < len(s)]
raw = s[t]
BITS = [(0, 0x1), (1, 0x2), (2, 0x4), (3, 0x8), (4, 0x10), (5, 0x20), (6, 0x80)]
w = np.zeros(len(t), np.int32)
for ch, bit in BITS:
    w |= np.where((raw >> ch) & 1, 0, bit)
w[(w & 3) == 3] &= ~3   # both up and down (bounce or a worn lever): neither
w[(w & 12) == 12] &= ~12
if a.coin is not None: w[a.coin:a.coin + 6] |= 0x100
with open(a.out, 'w') as f:
    for k, x in enumerate(w): f.write(f'{k} {x:x}\n')
if a.info:
    st = np.flatnonzero(w & 0x80)
    print('start held at frames', st[:3], '...' if len(st) > 3 else '')
    for ch, bit in BITS[:6]:
        c = (s >> ch) & 1; ee = np.flatnonzero(np.diff(c[fall[0]:])) + 1 + fall[0]
        # a press is a falling edge after at least 20 ms high; its bounce lasts until the last edge within 10 ms
        gaps = np.diff(ee)
        starts = ee[np.r_[True, gaps > 0.01 * rate]]
        print(f'D{ch}: {len(ee)} edges, {len(starts)} settled changes')
