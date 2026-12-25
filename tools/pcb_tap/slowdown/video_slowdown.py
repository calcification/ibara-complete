#!/usr/bin/env python3
"""Skipped game updates (slowdown) from a 60 fps capture, by repeated pictures.

usage: video_slowdown.py VIDEO OUT [--art-period S --art-phase S] [--bin S]
  VIDEO   a file or URL ffmpeg can read (streamed: nothing is saved but OUT.diff.npy and OUT.txt)
  OUT     prefix for the per-frame differences (.diff.npy), repeats (.rep.npy) and the table (.txt)

A frame is a skipped update when it is nearly identical to the one before (mean |diff| under a quarter of the median
of the 17 frames around it) while the scene is moving (that median over 1.0). Quiet scenes therefore never count.
Capture chains add their own repeated frames. On the LGP2 chain they come in clusters of about 7 every 32.0 s:
--art-period 32 --art-phase 38.7 drops repeats in the 1.6 s from each cluster start. The table gives skipped updates
per --bin seconds (default 30).
"""
import argparse, subprocess, numpy as np

ap = argparse.ArgumentParser()
ap.add_argument('video'); ap.add_argument('out')
ap.add_argument('--art-period', type=float); ap.add_argument('--art-phase', type=float, default=0.0)
ap.add_argument('--bin', type=float, default=30.0)
a = ap.parse_args()
W, H = 160, 120
p = subprocess.Popen(['ffmpeg', '-v', 'error', '-i', a.video, '-vf', f'scale={W}:{H}:flags=area,format=gray',
                      '-f', 'rawvideo', '-'], stdout=subprocess.PIPE)
d, prev = [], None
while True:
    b = p.stdout.read(W * H)
    if len(b) < W * H: break
    f = np.frombuffer(b, np.uint8).astype(np.int16)
    d.append(0.0 if prev is None else float(np.abs(f - prev).mean())); prev = f
p.wait()
d = np.array(d, np.float32); n = len(d); np.save(a.out + '.diff.npy', d)
med = np.array([np.median(d[max(0, i - 8):i + 9]) for i in range(n)])
rep = (d < 0.25 * med) & (med > 1.0)
if a.art_period:
    art = np.zeros(n, bool); t = a.art_phase % a.art_period
    while t * 60 < n:
        s = int((t - 0.3) * 60); art[max(s, 0):s + 96] = True; t += a.art_period
    rep &= ~art
np.save(a.out + '.rep.npy', rep)
B = int(a.bin * 60)
with open(a.out + '.txt', 'w') as f:
    f.write(f'{n} frames, {int(rep.sum())} skipped updates ({100 * rep.sum() / max(n, 1):.2f}%)\n')
    for s in range(0, n, B):
        k = int(rep[s:s + B].sum()); m = min(B, n - s)
        f.write(f'{s / 60:7.1f} s  {k:4d}  {100 * k / m:5.1f}%\n')
print(open(a.out + '.txt').read())
