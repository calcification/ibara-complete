"""How much of the board's picture differs from MAME's, for every refresh of a feed.lua run.
usage: framecmp.py GRAB GLO H.gray V0 OUT.npy
GRAB = feed.lua's raw 320x240 BGRA screens from refresh GLO; H.gray = the capture at 3x (960x720 gray) from frame V0.
Both are brought to 320x240 and the capture's levels are fitted to MAME's. OUT rows: refresh, best video lag (-5..1),
share of pixels off by more than 40 levels at that lag, and the same share for each lag -5..1."""
import sys, numpy as np, cv2
from multiprocessing import Pool
DROPS = (3596, 8428, 13260)
def vf(r): v = r + 301; return v - sum(1 for d in DROPS if v >= d)
G, GLO, H, V0, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5]
g = np.memmap(G, np.uint8, 'r').reshape(-1, 240, 320, 4)
h = np.memmap(H, np.uint8, 'r'); h = h[:len(h) // 691200 * 691200].reshape(-1, 720, 960)
def one(i):
    m = cv2.GaussianBlur(g[i].astype(np.float32) @ np.float32([.114, .587, .299, 0]), (3, 3), 0)[4:-4, 8:312]
    o = []
    for lag in range(-5, 2):
        v = vf(GLO + i) + lag - V0
        if not 0 <= v < len(h): o.append(1.); continue
        b = cv2.GaussianBlur(cv2.resize(h[v], (320, 240), interpolation=cv2.INTER_AREA).astype(np.float32), (3, 3), 0)[4:-4, 8:312]
        k = b.std() / max(m.std(), 1); o.append(float((np.abs((b - b.mean()) / max(k, .1) - (m - m.mean())) > 40).mean()))
    return [GLO + i, int(np.argmin(o)) - 5, min(o)] + o
if __name__ == '__main__':
    with Pool(4) as p: R = np.array(p.map(one, range(len(g)), 50))
    np.save(OUT, R)
    for a in range(0, len(R), 100): print(int(R[a, 0]), 'lag', np.unique(R[a:a + 100, 1], return_counts=True), 'off %.4f' % np.median(R[a:a + 100, 2]))
