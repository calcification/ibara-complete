#!/usr/bin/env python3
"""Place tap events so that MAME's score follows the capture's score for as long as possible.

The score on screen is a discrete check that the image match lacks: while MAME and the board play the same game, the
score read from the capture (scoreocr.py) equals MAME's (0x0C283794 + 0x270) pass for pass. Starting from a passes
file, this finds the first pass D where they differ for RUN passes in a row, then tries moving each tap change in the
WIN passes before D across its nearest sample boundary (changes within MAXD ms of it), one at a time, playing from a
checkpoint to D + AHEAD. The move that pushes D furthest is kept, and the search goes on from the new D. It stops when
no single move helps.

usage: scoresolve.py OUT.txt WORKDIR START.txt VSCORE.txt --t0 T0 --pb PB_MS [--maxd 6] [--win 90] [--ahead 300]
       [--first 900] [--last 4000] [--run 10] [--minabs 10]
Needs PCBSYNC (ext/mame/cv1k, ibara_rom/, pcbm/timeline.txt) and TAP (the session's tap log).
START.txt: a passes file (video frame, hex input word per line); its lines before --first are used as they are.
VSCORE.txt: "frame score confidence" per capture frame, from scoreocr.py.
"""
import argparse, os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mclient import Mame

S = os.environ['PCBSYNC']
ap = argparse.ArgumentParser()
ap.add_argument('out'); ap.add_argument('work'); ap.add_argument('start'); ap.add_argument('vscore')
ap.add_argument('--t0', type=float, required=True); ap.add_argument('--pb', type=float, required=True)
ap.add_argument('--maxd', type=float, default=6.0); ap.add_argument('--win', type=int, default=90)
ap.add_argument('--ahead', type=int, default=300); ap.add_argument('--run', type=int, default=10)
ap.add_argument('--first', type=int, default=900); ap.add_argument('--last', type=int, default=4000)
ap.add_argument('--release-ms', type=float, default=0.0, help='the board takes stick and button releases this much later than the log shows (contact chatter)')
ap.add_argument('--minabs', type=int, default=10, help='score differences below this are ignored')
ap.add_argument('--count', action='store_true', help='judge a move by the passes whose score differs up to D + AHEAD, not by D')
ap.add_argument('--lag', type=int, default=0, help='capture frame offset of the score (frame vf + LAG shows pass)')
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
# the start file's placement of each event: put each event on the side of its sample boundary that reproduces START
base = build(ev)
for e in ev:
    q = int(np.searchsorted(samp, e[0]))
    if not a.first <= q < len(st): continue
    # does START have this bit already changed at pass q-1 (earlier) or only at q+1 (later)?
    b, on = e[1], e[2]
    has = lambda i: (st[i] >> b & 1) == on
    if has(q - 1) and not ((base[q - 1] >> b & 1) == on): e[0] = samp[q - 1] - 1e-6
    elif not has(q) and q + 1 < len(st) and has(q + 1): e[0] = samp[q] + 1e-6
cur_inp = build(ev)
cur_inp[:a.first] = st[:a.first]
mism = int((cur_inp[a.first:min(len(st), a.last)] != np.array(st[a.first:min(len(st), a.last)])).sum())
print('start file reproduced from events with', mism, 'passes different', flush=True)

vs = {}
for l in open(a.vscore):
    f, s_, _ = l.split(); vs[int(f)] = int(s_)
vscore = np.array([vs.get(v + a.lag, -1) for v in vf])

m = Mame(a.work)
def idx(): return m.state[0] - PC0

def play_until(seq, end, from_idx):
    """play from the current state to pass END; return the first divergence pass (or END)"""
    run = 0
    while idx() < end:
        i = idx(); m.step(int(seq[i]))
        w = vscore[i]
        if w >= 0 and abs(m.state[5] - w) >= a.minabs: run += 1
        else: run = 0
        if run >= a.run and i >= from_idx: return i - a.run + 1
    return end

def play_count(seq, end):
    """play from the current state to pass END; return (first divergence, passes whose score differs)"""
    run, cnt, first = 0, 0, end
    while idx() < end:
        i = idx(); m.step(int(seq[i]))
        w = vscore[i]
        bad = w >= 0 and abs(m.state[5] - w) >= a.minabs
        cnt += bad; run = run + 1 if bad else 0
        if run >= a.run and first == end: first = i - a.run + 1
    return first, cnt

log = open(a.out + '.log', 'w')
def save():
    with open(a.out, 'w') as f:
        for v, x in zip(vf, cur_inp): f.write(f"{v} {x:x}\n")

# the first divergence of the start placement (checkpoints every 100 passes on the way)
m.bsave('boot')
D = play_until(cur_inp, a.last, a.first)
print('start: first divergence at pass', D, flush=True)
tried = set()
t_start = time.time()
while D < a.last:
    lo = max(a.first, D - a.win)
    cand = []
    for j, e in enumerate(ev):
        q = int(np.searchsorted(samp, e[0]))
        if not lo <= q <= D or e[1] > 5: continue
        d_after = (samp[q] - e[0]) * 1000; d_before = (e[0] - samp[q - 1]) * 1000
        if d_after < a.maxd: cand.append((d_after, j, samp[q] + 1e-6, q))
        if d_before < a.maxd: cand.append((d_before, j, samp[q - 1] - 1e-6, q - 1))
    cand.sort()
    # checkpoint just before the window
    m.bload('boot')
    while idx() < lo - 2: m.step(int(cur_inp[idx()]))
    m.bsave('w')
    if a.count:
        m.bload('w'); base_cnt = play_count(cur_inp, min(a.last, D + a.ahead))[1]
        best = (-base_cnt, None)
        log.write(f"D{D} base mismatches {base_cnt}\n")
    else:
        best = (D, None)
    for d, j, nt, q0 in cand:
        key = (j, round(nt, 6))
        if key in tried: continue
        tried.add(key)
        alt_ev = [list(x) for x in ev]; alt_ev[j][0] = nt
        alt = build(alt_ev); alt[:a.first] = cur_inp[:a.first]
        m.bload('w')
        if a.count:
            Dn, cnt = play_count(alt, min(a.last, D + a.ahead))
            log.write(f"D{D} try ev{j} bit{ev[j][1]}{'+' if ev[j][2] else '-'} pass{q0} d{d:.2f} -> D{Dn} mismatches {cnt}\n"); log.flush()
            if -cnt > best[0] + 4: best = (-cnt, (j, nt, alt))
            continue
        Dn = play_until(alt, min(a.last, D + a.ahead), D - a.win)
        log.write(f"D{D} try ev{j} bit{ev[j][1]}{'+' if ev[j][2] else '-'} pass{q0} d{d:.2f} -> {Dn}\n"); log.flush()
        if Dn > best[0]: best = (Dn, (j, nt, alt))
    if best[1] is None:
        print(f'no single move passes D={D}; stopping', flush=True)
        log.write(f'STOP at D{D}\n'); break
    j, nt, alt = best[1]
    ev[j][0] = nt; cur_inp = alt
    # re-measure D on the whole run from the window checkpoint (the move may also change later passes)
    m.bload('w')
    D = play_until(cur_inp, a.last, lo)
    log.write(f"KEEP ev{j} -> D{D}\n"); log.flush()
    print(f'kept ev{j} bit{ev[j][1]}: first divergence now {D} ({time.time() - t_start:.0f}s)', flush=True)
    save()
save()
m.quit()
