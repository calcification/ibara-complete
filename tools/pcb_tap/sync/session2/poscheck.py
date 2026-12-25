"""poscheck.py FRAMES WORK K0 COIN LO HI OUT: ship offset (px) between MAME (P2) and the video at v = r + 301"""
import sys, os, numpy as np, cv2
os.environ['EVERY'] = '1'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
V = np.memmap('../v2/v.gray', np.uint8, 'r').reshape(-1, 240, 320)
W = [int(l.split()[1], 16) for l in open(sys.argv[1])]
work, K0, COIN, LO, HI, out = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6]), open(sys.argv[7], 'w')
DV = 301; H, R, PAD = 12, 10, 40
m = Mame(work, start=0)
def rd(a): return int.from_bytes(m.mem(a, 4), 'big', signed=True) / 65536
while m.state[2] < HI:
    r = m.state[2]; k = r - K0; w = W[k] if 0 <= k < len(W) else 0
    if COIN <= r < COIN + 6: w |= 0x100
    m.step(w)
    if r < LO: continue
    x, y, cam = rd(0x0C283A54), rd(0x0C283A58), m.state[6] / 65536
    st = int.from_bytes(m.mem(0x0C283A4C, 4), 'big') >> 4 & 3
    sc = int.from_bytes(m.mem(0x0C283CB4, 4), 'big')
    g = np.pad(m.grab().astype(np.float32), PAD, mode='edge')
    c, rr = int(round(x)) + PAD, int(round(y - cam)) + PAD
    best = None
    if H + R <= c < g.shape[1] - H - R and H + R <= rr < g.shape[0] - H - R:
        tpl = g[rr - H:rr + H, c - H:c + H]
        for K in (-1, 0, 1):
            vv = np.pad(V[r + DV - (1 if r + 301 >= 3596 else 0) + K].astype(np.float32), PAD, mode='edge')
            win = vv[rr - H - R:rr + H + R, c - H - R:c + H + R]
            res = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED); _, mx, _, loc = cv2.minMaxLoc(res)
            if best is None or mx > best[2]: best = (loc[0] - R, loc[1] - R, mx, K)
    out.write(f'{r} {x:.2f} {y - cam:.2f} {st} {sc} ' + (f'{best[0]} {best[1]} {best[2]:.3f} {best[3]}' if best else '- - 0 -') + '\n')
m.quit()
