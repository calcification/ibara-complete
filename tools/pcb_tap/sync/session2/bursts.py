import sys, os, numpy as np, cv2
os.environ['EVERY'] = '1'; os.environ['PLAYER'] = '2'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
V = np.memmap('../v2/v.gray', np.uint8, 'r').reshape(-1, 240, 320)
def DV(r): v = r + 301; return 301 - sum(1 for d in (3596, 8428, 13260) if v >= d)
W = [int(l.split()[1], 16) for l in open('lf3snap.txt')]
B = [4746, 5146, 5581, 7742, 7800, 8836]
want = {b + o: b for b in B for o in range(-6, 30)}
m = Mame('w_bu', start=0); G = {}
while m.state[2] < max(want) + 1:
    r = m.state[2]; k = r - 518; w = W[k] if 0 <= k < len(W) else 0
    if 1548 <= r < 1554: w |= 0x100
    m.step(w)
    if r in want: G[r] = (m.grab().astype(np.uint8), m.state[0])
m.quit()
def prep(f): x = cv2.resize(f[:, :288], (72, 60), interpolation=cv2.INTER_AREA).astype(np.float32); x -= x.mean(); return x / (np.linalg.norm(x) + 1e-6)
for b in B:
    rs = range(b - 6, b + 30)
    corr = [max(float((prep(G[r][0]) * prep(V[r + DV(r) + K])).sum()) for K in (-1, 0, 1)) for r in rs]
    mupd = ''.join('.' if G[r][1] == G[r - 1][1] else '|' for r in rs[1:])
    bd = ''.join('.' if np.abs(V[r + DV(r)].astype(np.int16) - V[r + DV(r) - 1]).mean() < 1.5 else '|' for r in rs[1:])
    print(f'burst {b}: screen corr min {min(corr):.2f} mean {np.mean(corr):.2f}')
    print('  MAME  ', mupd); print('  board ', bd)
    cv2.imwrite(f'burst{b}.png', np.hstack([np.rot90(G[b + 2][0][:, :288]), np.rot90(V[b + 2 + DV(b + 2)][:, :288])]))
