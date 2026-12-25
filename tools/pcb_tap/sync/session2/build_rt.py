"""frames file from per-frame read times: build_rt.py ERRORLOG K0 TAU0_US OUT [DEFAULT_LINE]
word of LA frame k = analyzer state at fall[k] + TAU0 + t(read in MAME frame k+K0), t = (beamy-241)*LINE + beamx*LINE/440"""
import sys, numpy as np
LINE = 16661.56 / 262
log, K0, TAU0, out = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
rd = {}
for l in open(log):
    if l.startswith('W '):
        _, f, y, x = l.split(); f = int(f)
        if f not in rd: rd[f] = (int(y) - 241) * LINE + int(x) * LINE / 440
a = np.load('../la2/a.npy'); v = (a >> 7) & 1; e = np.flatnonzero(np.diff(v)) + 1; fall = e[v[e] == 0]
default = np.median(list(rd.values())) if rd else 0
BITS = [(0, 0x1), (1, 0x2), (2, 0x4), (3, 0x8), (4, 0x10), (5, 0x20), (6, 0x80)]
with open(out, 'w') as f:
    for k in range(len(fall)):
        t = rd.get(k + K0, default)
        i = int(round(fall[k] + TAU0 + t)); i = min(max(i, 0), len(a) - 1); raw = int(a[i])
        w = 0
        for ch, bit in BITS:
            if not (raw >> ch) & 1: w |= bit
        if w & 3 == 3: w &= ~3
        if w & 12 == 12: w &= ~12
        f.write(f'{k} {w:x}\n')
print('reads', len(rd), 'median t', default)
