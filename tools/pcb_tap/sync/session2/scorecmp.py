"""scorecmp.py FRAMES WORK HI: MAME score vs the board's (video, hundreds..ten-thousands); prints lasting mismatches"""
import sys, os, numpy as np
os.environ['EVERY'] = '1'; os.environ['PLAYER'] = '2'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
W = [int(l.split()[1], 16) for l in open(sys.argv[1])]; HI = int(sys.argv[3])
VS = np.load('vscore.npy')
def DV(r): v = r + 301; return 301 - sum(1 for d in (3596, 8428, 13260) if v >= d)
m = Mame(sys.argv[2], start=0); h = {}; run = []; full = {}
while m.state[2] < HI:
    r = m.state[2]; k = r - 518; w = W[k] if 0 <= k < len(W) else 0
    if 1548 <= r < 1554: w |= 0x100
    m.step(w); sc = int.from_bytes(m.mem(0x0C283CB4, 4), 'big'); full[r] = sc; h[r] = sc // 100 % 1000 * 100
    if r < 2450: continue
    v = r + DV(r); vv = int(VS[v, 0])
    if VS[v, 1] < 0.08 or vv in {h.get(q) for q in range(r - 20, r + 1)}:
        if len(run) >= 8: print(f'{run[0][0]}-{run[-1][0]} board {run[0][1]}..{run[-1][1]} MAME {run[0][2]}..{run[-1][2]}', flush=True)
        run = []
    else: run.append((r, vv, sc))
m.quit(); np.save(sys.argv[2] + '.score.npy', np.array([full.get(r, 0) for r in range(HI)]))
