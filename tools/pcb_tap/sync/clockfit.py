#!/usr/bin/env python3
"""Fit one board clock (sample time = T0 + Pb * board_frame) to the resolver's confident decisions."""
import re, ast, bisect, sys, numpy as np
P, tap, MARG, J0, J1 = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
log = sys.argv[6] if len(sys.argv) > 6 else 'res.txt.log'  # resolve.py's decision log
tl = open(P + '/timeline.txt').read().strip()
n = 0; bf = []
for c in tl:
    if c == 'A': bf.append(n); n += 1
    elif c == 'J': bf += [n, n + 1]; n += 2
    else: n += 1
nom = [int(l.split()[1], 16) for l in open(P + '/pb.txt')]
pt = [float(l.split()[1]) for l in open(P + '/ptimes.txt')]
rows = [l.split() for l in open(tap) if not l.startswith('#') and l.strip()]
t0 = int(rows[0][0]); ts = [(int(t) - t0) / 1e9 for t, _ in rows]
def bits(h):
    b = bytes.fromhex(h); v = 0
    v |= (b[2] == 0) * 1 | (b[2] == 0xff) * 2 | (b[1] == 0) * 4 | (b[1] == 0xff) * 8
    v |= bool(b[5] & 0x10) * 0x10 | bool(b[5] & 0x80) * 0x20 | bool(b[6] & 0x20) * 0x80 | bool(b[6] & 0x10) * 0x100
    return v
bs = [bits(h) for _, h in rows]
ev = [ts[i] for i in range(1, len(bs)) if bs[i] != bs[i - 1]]
C = []  # (j, kind, t)
for l in open(P + '/' + log):
    m = re.match(r"(\d+) v\d+ K-?\d+ bg\S+ choice (\d+) ?(.*)", l)
    j, ch, info = int(m.group(1)), int(m.group(2)), m.group(3)
    if not J0 < j < J1: continue
    opts = re.findall(r"(\[[^\]]*\]):(-?[\d.]+)", info)
    if len(opts) < 2: continue
    sc = sorted((float(s) for _, s in opts), reverse=True)
    if sc[0] - sc[1] < MARG: continue
    a = bisect.bisect_right(ev, pt[j - 1]); b = bisect.bisect_right(ev, pt[j])
    if b - a != 1: continue
    md = ast.literal_eval(opts[ch][0])
    if not md: kind = 0
    else:
        (p, x), = md
        kind = -1 if p == j - 1 and x == nom[j] else 1 if p == j and x == nom[j - 1] else None
    if kind is None: continue
    C.append((j, kind, ev[a]))
# the change lands in pass q = j + kind: s(q-1) < t <= s(q)
J = np.array([c[0] + c[1] for c in C]); T = np.array([c[2] for c in C])
F1 = np.array([bf[q - 1] for q in J], float); F2 = np.array([bf[q] for q in J], float)
best = None
for Pb in np.arange(0.016660, 0.016672, 0.0000002):
    # t - Pb*F in (T0 + 0, T0 + Pb*(F2-F1)] relative: lo = t - Pb*F2 <= T0 < t - Pb*F1
    lo = T - Pb * F2; hi = T - Pb * F1
    for T0 in np.arange(np.median(lo) - 0.01, np.median(hi) + 0.01, 0.0002):
        ok = (lo <= T0) & (T0 < hi)
        mg = np.minimum(T0 - lo, hi - T0)
        key = (int((~ok).sum()), -float(mg[ok].min()) if ok.any() else 0)
        if best is None or key < best[0]: best = (key, Pb, T0, [int(x) for x in J[~ok]])
print(len(C), 'constraints; violations', best[0][0], 'min margin ms', round(-best[0][1] * 1000, 2), 'Pb', best[1] * 1000, 'Hz', 1 / best[1], 'T0', best[2], 'bad', best[3])
