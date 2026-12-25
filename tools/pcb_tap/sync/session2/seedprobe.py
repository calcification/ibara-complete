"""seedprobe.py FRAMES WORK CK F0 F1 STEP: step the seed one rand() call forward/back before frame f; how far does the score stay exact"""
import sys, os, numpy as np
os.environ['EVERY'] = '1'; os.environ['PLAYER'] = '2'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
W = [int(l.split()[1], 16) for l in open(sys.argv[1])]
CK, F0, F1, ST = map(int, sys.argv[3:7])
VS = np.load('vscore2.npy'); SEED = 0x0C1F61A8; A, C = 0x41C64E6D, 0x3039; AI = pow(A, -1, 1 << 32)
def DV(r): v = r + 301; return 301 - sum(1 for d in (3596, 8428, 13260) if v >= d)
m = Mame(sys.argv[2], start=0)
def wd(r):
    k = r - 518; w = W[k] if 0 <= k < len(W) else 0
    return w | 0x100 if 1548 <= r < 1554 else w
while m.state[2] < CK - 5: m.step(wd(m.state[2]))
h0 = {}
while m.state[2] < CK: r = m.state[2]; m.step(wd(r)); h0[r] = int.from_bytes(m.mem(0x0C283CB4, 4), 'big')
m.bsave('ck')
def run(f=None, n=0, cap=4600):
    m.bload('ck'); h = dict(h0); bad = 0
    while m.state[2] < cap:
        r = m.state[2]
        if r == f:
            s = int.from_bytes(m.mem(SEED, 4), 'big')
            s = (s * A + C) % (1 << 32) if n > 0 else ((s - C) * AI) % (1 << 32)
            m.poke(SEED, s.to_bytes(4, 'big'))
        m.step(wd(r)); h[r] = int.from_bytes(m.mem(0x0C283CB4, 4), 'big')
        v = r + DV(r)
        if VS[v, 1] < 0.03 or int(VS[v, 0]) in {h.get(q) for q in range(r - 4, r + 1)}: bad = 0
        else:
            bad += 1
            if bad == 4: return r - 4
    return cap
print('base', run(), flush=True)
for f in range(F0, F1, ST):
    print(f, '+1:', run(f, 1), ' -1:', run(f, -1), flush=True)
m.quit()
