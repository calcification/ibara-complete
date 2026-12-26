"""Find when a coin went in on a CONTINUE screen (the analyzer has no coin channel): plays every timing and compares with the capture.

usage: coin.py CAP.u8 WORDS HOLDS WORK OFFSET FROM LO HI AFTER OUT_WORDS   (PCBSYNC and LEVELS as for exact.py)
OFFSET: capture frame - refresh where the pictures move just before the CONTINUE; FROM: a refresh there; the coin is tried at
LO..HI; AFTER: a refresh just after the game goes on. OUT_WORDS gets the words with the best coin (six refreshes long)."""
import os, sys, numpy as np, cv2
os.environ.update(EVERY='1', PLAYER='2', MAME_ARGS='-nodrc')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from mclient import Mame
cap_, words, holds, work = sys.argv[1:5]; off, r0, lo, hi, after = map(int, sys.argv[5:10]); out = sys.argv[10]
a0, a1 = (float(x) for x in os.environ.get('LEVELS', '0,1').split(','))
W = {int(l.split()[0]): int(l.split()[1], 16) for l in open(words)}; H = {int(l) for l in open(holds)}
C = np.memmap(cap_, np.uint8, 'r').reshape(-1, 240, 320)
B = lambda x: cv2.GaussianBlur(x.astype(np.float32), (3, 3), 0)[4:-4, 8:]
m = Mame(work, start=0)
def step(w):
    r = m.state[2]
    if r in H: m.send('H 1')
    m.step(w.get(r, 0)); return r
while m.state[2] < r0: step(W)
m.bsave('a'); CB = {}
def cb(v):
    if v not in CB: CB[v] = (B(C[v]) - a0) / a1
    return CB[v]
def err(g, r): return min(float(cv2.boxFilter((np.abs(cb(r + off + k) - g) > 40).astype(np.float32), -1, (16, 16)).max()) for k in (-1, 0, 1))
look = sorted({*range(r0, r0 + 6), *range(lo + 4, hi + 18), *range(hi + 18, after, 6), *range(after, after + 24, 2)}); res = []
for c in range(lo, hi + 1):
    w = dict(W)
    for r in range(c, c + 6): w[r] = w.get(r, 0) | 0x100
    m.bload('a'); e = []
    while m.state[2] < after + 24:
        r = step(w)
        if r in look: e.append((r, err(B(m.grab()), r)))
    res.append((sum(x > .25 for _, x in e), round(float(np.mean([x for _, x in e])), 3), c, [r for r, x in e if x > .25][:8])); print(res[-1], flush=True)
b = min(res); print('BEST', b)
for r in range(b[2], b[2] + 6): W[r] = W.get(r, 0) | 0x100
open(out, 'w').write(''.join(f'{r} {W[r]:x}\n' for r in sorted(W))); m.quit()
