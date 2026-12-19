#!/usr/bin/env python3
"""Place the ambiguous presses of a PCB session by looking well ahead (research notes: README.md, "Clock analysis").

Inputs come from one board clock (clockpasses.py's model: pass i samples the tap at T0 + Pb * board_frame(i)). A tap
change that falls within W ms of a sample is ambiguous: it may belong to the pass before or after. For each one, in
time order, both placements are played H passes ahead in MAME (mame_server.lua), and the screen at a few checkpoints
is compared with the capture (gradient NCC over the whole frame, best of capture offsets K). The better placement is
kept; with no clear difference the clock's own is kept.

usage: lookahead.py OUT.txt WORKDIR --t0 T0 --pb PB_MS [--w 4] [--h 48] [--first 900] [--last 4000] [--start START.txt]
Needs PCBSYNC (ext/mame/cv1k, ibara_rom/, pcbm/timeline.txt, pcbm/v70.gray) and TAP (the session's tap log).
START.txt: a passes file whose lines before --first are used as they are (the resolved coin and Start).
"""
import argparse, bisect, os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mclient import Mame

S = os.environ['PCBSYNC']
ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('work')
ap.add_argument('--t0', type=float, required=True); ap.add_argument('--pb', type=float, required=True)
ap.add_argument('--w', type=float, default=4.0); ap.add_argument('--h', type=int, default=48)
ap.add_argument('--first', type=int, default=900); ap.add_argument('--last', type=int, default=4000)
ap.add_argument('--start'); ap.add_argument('--eps', type=float, default=0.004)
a = ap.parse_args()
PC0 = 1728  # the pass counter at the feed's first pass (master MAME, refresh 2300)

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
ev = []  # (time, bit, on): one per bit change
prev = bits(rows[0][1])
for t, h in rows[1:]:
    cur = bits(h)
    for b in range(9):
        if (cur ^ prev) >> b & 1: ev.append([(int(t) - t0) / 1e9, b, cur >> b & 1])
    prev = cur
ev.sort()
state0 = bits(rows[0][1])

def build(evs):
    """per pass input word from the events (each event's time may have been moved)"""
    ts = sorted(evs)
    out = np.zeros(len(samp), np.int32); cur = state0; k = 0
    for i, s in enumerate(samp):
        while k < len(ts) and ts[k][0] <= s:
            _, b, on = ts[k]; cur = cur | (1 << b) if on else cur & ~(1 << b); k += 1
        out[i] = cur
    return out

base = build(ev)
if a.start:
    st = [int(l.split()[1], 16) for l in open(a.start)]
    base[:a.first] = st[:a.first]
fixed = base.copy()

V = np.memmap(f'{S}/pcbm/v70.gray', np.uint8, 'r').reshape(-1, 240, 320)
def grad(x):
    x = np.asarray(x, np.float32)
    g = np.hypot(np.diff(x, axis=1)[:-1], np.diff(x, axis=0)[:, :-1]); g -= g.mean()
    return g / (np.sqrt((g * g).sum()) + 1e-9)
def match(frame, p):
    v = vf[p]
    g = grad(frame)
    return max(float((g * grad(V[v + k])).sum()) for k in (-3, -2, -1) if 0 <= v + k < len(V))

# the ambiguous events: within W ms of the sample of the pass they land on, or of the one before
amb = []
for e in ev:
    t = e[0]; q = int(np.searchsorted(samp, t))  # lands in pass q (first sample at/after t)
    if not a.first <= q < a.last or e[1] > 5: continue
    d_after = (samp[q] - t) * 1000; d_before = (t - samp[q - 1]) * 1000
    if d_after < a.w: amb.append((q, e, +1, d_after))     # could land one pass later
    elif d_before < a.w: amb.append((q, e, -1, d_before))  # could land one pass earlier
print(len(amb), 'ambiguous changes', flush=True)

m = Mame(a.work)
def idx(): return m.state[0] - PC0
cur_inp = fixed
log = open(a.out + '.log', 'w')
CH = [a.h // 3, 2 * a.h // 3, a.h]
t_start = time.time()
for k, (q, e, sgn, d) in enumerate(amb):
    lo = q - 1 if sgn < 0 else q  # first pass whose input differs between the two placements
    while idx() < lo: m.step(int(cur_inp[idx()]))
    m.bsave('d')
    alt_ev = [list(x) for x in ev]
    j = ev.index(e)
    alt_ev[j][0] = samp[q] + 1e-6 if sgn > 0 else samp[q - 1] - 1e-6
    alt = build(alt_ev)
    if a.start: alt[:a.first] = cur_inp[:a.first]
    alt[:lo] = cur_inp[:lo]
    scores = []
    for opt, seq in enumerate((cur_inp, alt)):
        if opt: m.bload('d')
        sc = 0.0
        for h in range(1, a.h + 1):
            m.step(int(seq[idx()]))
            if h in CH: sc += match(m.grab(), idx() - 1)
        scores.append(sc / len(CH))
    m.bload('d')
    take = scores[1] - scores[0] > a.eps
    if take:
        ev[j][0] = alt_ev[j][0]
        cur_inp = alt
    log.write(f"{q} bit{e[1]}{'+' if e[2] else '-'} d{d:.2f} sgn{sgn:+d} keep{scores[0]:.4f} alt{scores[1]:.4f} {'MOVED' if take else ''}\n")
    log.flush()
    if (k + 1) % 20 == 0:
        print(f'{k + 1}/{len(amb)} pass {q} {time.time() - t_start:.0f}s', flush=True)
        with open(a.out, 'w') as f:
            for v, x in zip(vf, cur_inp): f.write(f"{v} {x:x}\n")
with open(a.out, 'w') as f:
    for v, x in zip(vf, cur_inp): f.write(f"{v} {x:x}\n")
m.quit()
print('done', flush=True)
