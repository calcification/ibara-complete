"""ssearch.py FRAMES WORK KLO KHI CK: single changes in LA frames KLO..KHI, scored by how far MAME's score matches the board's"""
import sys, os, numpy as np
os.environ['EVERY'] = '1'; os.environ['PLAYER'] = '2'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
W = [int(l.split()[1], 16) for l in open(sys.argv[1])]
klo, khi, CK = int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
VS = np.load('vscore2.npy')
def DV(r): v = r + 301; return 301 - sum(1 for d in (3596, 8428, 13260) if v >= d)
m = Mame(sys.argv[2], start=0)
def wd(t, r):
    k = r - 518; w = t[k] if 0 <= k < len(t) else 0
    return w | 0x100 if 1548 <= r < 1554 else w
while m.state[2] < CK - 5: m.step(wd(W, m.state[2]))
h0 = {}
while m.state[2] < CK: r = m.state[2]; m.step(wd(W, r)); h0[r] = int.from_bytes(m.mem(0x0C283CB4, 4), 'big')
m.bsave('ck')
def exact_to(t, cap=4500):
    m.bload('ck'); h = dict(h0); run = 0
    while m.state[2] < cap:
        r = m.state[2]; m.step(wd(t, r)); h[r] = int.from_bytes(m.mem(0x0C283CB4, 4), 'big')
        v = r + DV(r)
        if VS[v, 1] < 0.03 or int(VS[v, 0]) in {h.get(q) for q in range(r - 4, r + 1)}: run = 0
        else:
            run += 1
            if run == 4: return r - 4
    return cap
base = exact_to(W); print('base', base, flush=True)
cands = set()
for k in range(klo, khi + 1):
    for j in (k - 1, k + 1):
        if W[j] & 0x3F != W[k] & 0x3F: cands.add((k, W[j] & 0x3F))
    for b in (1, 2, 4, 8, 0x10, 0x20): cands.add((k, (W[k] ^ b) & 0x3F))
res = []
for k, alt in sorted(cands):
    t = list(W); t[k] = (t[k] & ~0x3F) | alt; e = exact_to(t); res.append((e, k, alt))
    if e > base: print('better', k, hex(alt), e, flush=True)
res.sort(reverse=True); print('top', res[:10]); m.quit()
