"""Lost refreshes (slowdown) of the board, MAME's recompiler and the PS2's SLOWDOWN ARCADE on the same played game.
usage: holdcmp.py BOARD_TRACE DRC_TRACE PS2_SLOWDOWN [--scene N] [--from TICK]

BOARD_TRACE    feed.lua's trace with the board's holds forced (HOLDS=, -nodrc): the board's run, refresh by refresh
DRC_TRACE      feed.lua's trace of the same words with the recompiler (-drc) and no holds: MAME's own
PS2_SLOWDOWN   x/run/slowdown.txt of the pipeline's replay (trace disc with SLOWDOWN_TRACE): scene tick hold cost_us
Joined by the gameplay tick. A refresh is lost when the pass counter stands; it counts for the update just finished."""
import argparse
from collections import Counter
ap = argparse.ArgumentParser(); ap.add_argument('board'); ap.add_argument('drc'); ap.add_argument('ps2')
ap.add_argument('--scene', type=int, help='default: all; the tick runs on through the stages'); ap.add_argument('--from', dest='lo', type=int, default=326)
A = ap.parse_args()
def trace(path):
    lost, seen, prev, hi = Counter(), {}, None, 0
    rows = [tuple(map(int, l.split()[:3])) for l in open(path)]
    start = max(i for i, r in enumerate(rows) if r[2] == A.lo)  # the attract's ticks come before the game's
    for r, p, t in rows[start:]:
        if p == prev: lost[t] += 1
        seen.setdefault(t, r); prev, hi = p, t
    return lost, seen, hi
b, seen, hb = trace(A.board); d, _, hd = trace(A.drc)
pred = {}
for l in open(A.ps2):
    s, t, h, c = map(int, l.split())
    if A.scene in (None, s): pred[t] = (h, c)  # the last one: a loader wait predicts the same update again
hi = min(hb, hd, max(pred)); T = range(A.lo, hi + 1)
p = Counter({t: h for t, (h, c) in pred.items() if h})
print(f'ticks {A.lo}..{hi} ({len(T)} updates), PS2 predictions for {sum(t in pred for t in T)}')
for n, x in (('board', b), ('MAME -drc', d), ('PS2', p)): print(f'{n:>10}: {sum(x[t] for t in T)} refreshes lost')
print('tick (refresh)  board  MAME  PS2   PS2 cost (ms)')
last = None
for t in T:
    if b[t] or d[t] or p[t]:
        if last and t - last > 10: print('  --')
        print(f'{t:6d} ({seen[t]:5d}) {b[t]:6d} {d[t]:5d} {p[t]:4d}   {pred.get(t, (0, 0))[1] / 1000:.2f}'); last = t
