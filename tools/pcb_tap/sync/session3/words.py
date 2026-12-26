"""Session words from the analyzer for a given read schedule, as feed.lua's "refresh hexbits".
usage: words.py A.npy OUT TAU_US [READLOG]   refresh = analyzer frame + K0; the coin at COIN..COIN+5.
K0 and COIN change with every power-on (environment; the defaults are session 2's): fit them on the title and the stage intro."""
import os, sys, numpy as np
K0, COIN, LINE = int(os.environ.get('K0', 518)), int(os.environ.get('COIN', 1548)), 16661.5625 / 262
BITS = [(0, 1), (1, 2), (2, 4), (3, 8), (4, 0x10), (5, 0x20), (6, 0x80)]
def load(p):
    a = np.load(p, mmap_mode='r'); v = np.asarray(a) >> 7
    e = np.flatnonzero(np.diff(v)) + 1; return np.asarray(a), e[v[e] == 0]
def word(raw):
    w = sum(b for c, b in BITS if not (int(raw) >> c) & 1)
    if w & 3 == 3: w &= ~3
    if w & 12 == 12: w &= ~12
    return w
def late(readlog):
    """us after line 241 of each refresh's first P2 port read"""
    rd = {}
    for l in open(readlog):
        if l.startswith('W '):
            _, f, y, x = l.split(); rd.setdefault(int(f), (int(y) - 241) * LINE + int(x) * LINE / 407)
    return rd
def write(path, W):
    with open(path, 'w') as f:
        for r in sorted(W): f.write(f'{r} {W[r]:x}\n')
def build(a, fall, tau, rd):
    med = float(np.median(list(rd.values()))) if rd else 56.0
    W = {}
    for k in range(len(fall)):
        r = k + K0; i = int(round(fall[k] + tau + rd.get(r, med))); W[r] = word(a[min(max(i, 0), len(a) - 1)])
    for r in range(COIN, COIN + 6): W[r] |= 0x100
    return W
if __name__ == '__main__':
    a, fall = load(sys.argv[1]); rd = late(sys.argv[4]) if len(sys.argv) > 4 else {}
    write(sys.argv[2], build(a, fall, float(sys.argv[3]), rd)); print(len(fall), 'frames')
