import numpy as np
F = np.memmap('../v2s/sc.gray', np.uint8, 'r').reshape(-1, 300, 110)
ND = 6
def cell(f, n, dy=0): return f[264 - 36 * n + dy:300 - 36 * n + dy, 58:94].astype(np.float32)
def norm(c): c = c - c.mean(); return c / (np.linalg.norm(c) + 1e-6)
def dig(s, n): return 10 if (n > 0 and s < 10 ** n) else s // 10 ** n % 10
def train(S, r0, lo, hi, L=3, DV=301):
    T = {}
    for r in range(lo, hi):
        for n in range(1, ND):
            ds = {dig(int(S[q - r0]), n) for q in range(r - L - 6, r - L + 7)}
            if len(ds) == 1: T.setdefault((n, ds.pop()), []).append(norm(cell(F[r + DV], n)))
    TN = {}
    for (n, d), v in T.items(): TN.setdefault(d, []).extend(v)
    return {d: norm(np.mean(v, 0)) for d, v in TN.items()}, {k: len(v) for k, v in T.items()}
def read(f, TN):
    val, conf = 0, 1.0
    for n in range(ND - 1, 0, -1):
        sc = sorted(((max(float((norm(cell(f, n, dy)) * TN[d]).sum()) for dy in (-2, 0, 2)), d) for d in TN), reverse=True)
        d = sc[0][1]; conf = min(conf, sc[0][0] - sc[1][0])
        if d != 10: val += d * 10 ** n
    return val, conf
