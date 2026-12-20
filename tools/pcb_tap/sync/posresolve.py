#!/usr/bin/env python3
"""Place the ambiguous tap changes of a PCB session by the ship's position on screen.

A stick change put in the wrong pass moves MAME's ship one pass's worth (about 3.5 px) away from the board's ship, and
that offset stays. The ship's place in MAME's frame comes from RAM (x +0x10, y +0x14 of the player record, less the
camera 0x0C3929E0); the 28 px patch around it is found in the capture frame (best of offsets K -3..-1) within +-14
px. In sync the offset is a constant 0 or 1 px (the capture's rounding).

For each change within W ms of a sample, in time order, both placements are played N passes on, and the one whose
offset stays nearer the reference (the median offset of the REF passes before) is kept. Changes of B1/B2 are placed
the same way. Margins are logged.

usage: posresolve.py OUT.txt WORKDIR START.txt --t0 T0 --pb PB_MS [--w 4] [--n 24] [--first 900] [--last 4000]
       [--v2x V2X.gray --margin 0.15]
Needs PCBSYNC (ext/mame/cv1k, ibara_rom/, pcbm/timeline.txt, pcbm/v70.gray) and TAP (the session's tap log).
START.txt: a passes file; its lines before --first are used as they are, and the events after are placed afresh.
"""
import argparse, os, sys, time
import numpy as np
import cv2
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mclient import Mame

S = os.environ['PCBSYNC']
ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('work'); ap.add_argument('start')
ap.add_argument('--t0', type=float, required=True); ap.add_argument('--pb', type=float, required=True)
ap.add_argument('--w', type=float, default=4.0); ap.add_argument('--n', type=int, default=24)
ap.add_argument('--ref', type=int, default=30)
ap.add_argument('--v2x', help='the capture at twice the game resolution (640x480 gray, from the same crop): sub-pixel offsets')
ap.add_argument('--margin', type=float, default=0.3)
ap.add_argument('--group', type=int, default=12, help='changes within this many passes are placed together')
ap.add_argument('--maxgroup', type=int, default=7)
ap.add_argument('--first', type=int, default=900); ap.add_argument('--last', type=int, default=4000)
ap.add_argument('--release-ms', type=float, default=0.0, help='the board takes stick and button releases this much later than the log shows (contact chatter)')
a = ap.parse_args()
PC0 = 1728

tl = open(f'{S}/pcbm/timeline.txt').read().strip()
bf, vf, n = [], [], 0
for v, c in enumerate(tl):
    if c == 'A': bf.append(n); vf.append(v); n += 1
    elif c == 'J': bf += [n, n + 1]; vf += [v, v]; n += 2
    else: n += 1
samp = a.t0 + a.pb / 1000 * np.array(bf, float)

rows = [l.split() for l in open(os.environ['TAP']) if not l.startswith('#') and l.strip()]
t0 = int(rows[0][0])
def bits(h):
    b = bytes.fromhex(h); v = 0
    v |= (b[2] == 0) * 1 | (b[2] == 0xff) * 2 | (b[1] == 0) * 4 | (b[1] == 0xff) * 8
    v |= bool(b[5] & 0x10) * 0x10 | bool(b[5] & 0x80) * 0x20 | bool(b[6] & 0x20) * 0x80 | bool(b[6] & 0x10) * 0x100
    return v
ev = []
prev = bits(rows[0][1])
for t, h in rows[1:]:
    cur = bits(h)
    for b in range(9):
        if (cur ^ prev) >> b & 1: ev.append([(int(t) - t0) / 1e9, b, cur >> b & 1])
    prev = cur
for e in ev:
    if e[2] == 0 and e[1] <= 5: e[0] += a.release_ms / 1000
ev.sort()
state0 = bits(rows[0][1])

def build(evs):
    ts = sorted(evs)
    out = np.zeros(len(samp), np.int32); cur = state0; k = 0
    for i, s in enumerate(samp):
        while k < len(ts) and ts[k][0] <= s:
            _, b, on = ts[k]; cur = cur | (1 << b) if on else cur & ~(1 << b); k += 1
        out[i] = cur
    return out

st = [int(l.split()[1], 16) for l in open(a.start)]
cur_inp = build(ev); cur_inp[:a.first] = st[:a.first]

V = np.memmap(f'{S}/pcbm/v70.gray', np.uint8, 'r').reshape(-1, 240, 320)
H, R, PAD = 14, 14, 30
V2 = np.memmap(a.v2x, np.uint8, 'r').reshape(-1, 480, 640) if a.v2x else None
def subpix(res, loc):
    x, y = loc; dx = dy = 0.0
    if 0 < x < res.shape[1] - 1:
        p, q, r_ = res[y, x - 1], res[y, x], res[y, x + 1]; d = p - 2 * q + r_; dx = 0.5 * (p - r_) / d if d else 0.0
    if 0 < y < res.shape[0] - 1:
        p, q, r_ = res[y - 1, x], res[y, x], res[y + 1, x]; d = p - 2 * q + r_; dy = 0.5 * (p - r_) / d if d else 0.0
    return x + dx, y + dy
def offset(p):
    """(dx, dy, ncc) of MAME's ship patch in the capture after pass p, or None"""
    x, y, cam = m.state[3] / 65536, m.state[4] / 65536, m.state[6] / 65536
    c, r = int(round(x + 3)) + PAD, int(round(y - cam + 3)) + PAD
    g = np.pad(m.grab().astype(np.float32), PAD, mode='edge')
    if not (H + R <= c < g.shape[1] - H - R and H + R <= r < g.shape[0] - H - R): return None
    tpl = g[r - H:r + H, c - H:c + H]
    best = None
    if V2 is not None:
        tpl = cv2.resize(tpl, (4 * H, 4 * H), interpolation=cv2.INTER_LINEAR); R2 = 8
        for K in (-4, -3, -2):
            if not 0 <= vf[p] + K < len(V2): continue
            vv = np.pad(V2[vf[p] + K].astype(np.float32), 2 * PAD, mode='edge')
            win = vv[2 * (r - H - R2):2 * (r + H + R2), 2 * (c - H - R2):2 * (c + H + R2)]
            res = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED); _, mx, _, loc = cv2.minMaxLoc(res)
            if best is None or mx > best[2]:
                sx, sy = subpix(res, loc); best = ((sx - 2 * R2) / 2, (sy - 2 * R2) / 2, mx)
        return best
    for K in (-3, -2, -1):
        if not 0 <= vf[p] + K < len(V): continue
        v = np.pad(V[vf[p] + K].astype(np.float32), PAD, mode='edge')[r - H - R:r + H + R, c - H - R:c + H + R]
        res = cv2.matchTemplate(v, tpl, cv2.TM_CCOEFF_NORMED); _, mx, _, loc = cv2.minMaxLoc(res)
        if best is None or mx > best[2]: best = (loc[0] - R, loc[1] - R, mx)
    return best

m = Mame(a.work)
def idx(): return m.state[0] - PC0

amb = []
for e in ev:
    t = e[0]; q = int(np.searchsorted(samp, t))
    if not a.first <= q < a.last or e[1] > 5: continue
    d_after = (samp[q] - t) * 1000; d_before = (t - samp[q - 1]) * 1000
    if d_after < a.w: amb.append((q, e, +1, d_after))
    elif d_before < a.w: amb.append((q, e, -1, d_before))
print(len(amb), 'ambiguous changes', flush=True)

hist = {}  # pass -> offset on the kept line
def step_keep():
    p = idx(); m.step(int(cur_inp[p])); o = offset(p)
    if o and o[2] > 0.5: hist[p] = o
def ref_at(p):
    ds = [hist[k] for k in range(p - a.ref, p) if k in hist]
    if len(ds) < 5: return None
    return float(np.median([d[0] for d in ds])), float(np.median([d[1] for d in ds]))

log = open(a.out + '.log', 'w')
t_start = time.time()
# changes close together are placed jointly: every combination of placements in a group is played
groups = []
for x in amb:
    if groups and x[0] - groups[-1][-1][0] <= a.group and len(groups[-1]) < a.maxgroup: groups[-1].append(x)
    else: groups.append([x])
import itertools
for gi, grp in enumerate(groups):
    lo = min(q - 1 if sgn < 0 else q for q, e, sgn, d in grp)
    hi = max(q for q, e, sgn, d in grp) + a.n
    while idx() < lo: step_keep()
    ref = ref_at(lo) or (0.5, 0.0)
    m.bsave('d')
    js = [ev.index(e) for q, e, sgn, d in grp]
    alts = [samp[q] + 1e-6 if sgn > 0 else samp[q - 1] - 1e-6 for q, e, sgn, d in grp]
    olds = [ev[j][0] for j in js]
    results = []
    for combo in itertools.product((0, 1), repeat=len(grp)):
        for j, c, o_, n_ in zip(js, combo, olds, alts): ev[j][0] = n_ if c else o_
        seq = build(ev); seq[:lo] = cur_inp[:lo]
        m.bload('d'); es = []
        while idx() < hi:
            p = idx(); m.step(int(seq[p])); o = offset(p)
            if o and o[2] > 0.5: es.append(min(4.0, abs(o[0] - ref[0]) + abs(o[1] - ref[1])))
        results.append((float(np.mean(es)) if len(es) >= (hi - lo) // 3 else 99.0, combo, seq))
    m.bload('d')
    keep = results[0]
    best = min(results, key=lambda r: r[0])
    choice = best if best[0] + a.margin < keep[0] else keep
    for j, c, o_, n_ in zip(js, choice[1], olds, alts): ev[j][0] = n_ if c else o_
    cur_inp = choice[2]
    desc = ' '.join(f"{q}:b{e[1]}{'+' if e[2] else '-'}{'@' if c else ''}{sgn * d:+.2f}" for (q, e, sgn, d), c in zip(grp, choice[1]))
    log.write(f"G{gi} ref{ref[0]:.2f},{ref[1]:.2f} keep{keep[0]:.3f} best{best[0]:.3f} chose{choice[0]:.3f} {desc}\n")
    log.flush()
    if (gi + 1) % 10 == 0:
        print(f'group {gi + 1}/{len(groups)} pass {lo} {time.time() - t_start:.0f}s', flush=True)
        with open(a.out, 'w') as f:
            for v, x in zip(vf, cur_inp): f.write(f"{v} {x:x}\n")
with open(a.out, 'w') as f:
    for v, x in zip(vf, cur_inp): f.write(f"{v} {x:x}\n")
m.quit()
print('done', flush=True)
