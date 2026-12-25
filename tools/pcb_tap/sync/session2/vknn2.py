import sys, os, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import vocr
def DV(r): v = r + 301; return 301 - sum(1 for d in (3596, 8428, 13260) if v >= d)
def build(S, ranges, L=1):
    X, Y = [], []
    for lo, hi in ranges:
        for r in range(lo, hi):
            for n in range(1, 6):
                ds = {vocr.dig(int(S[q]), n) for q in range(r - L - 3, r - L + 4)}
                if len(ds) == 1: X.append(vocr.norm(vocr.cell(vocr.F[r + DV(r)], n)).ravel()); Y.append(ds.pop())
    return np.array(X, np.float32), np.array(Y)
def read(f, X, Y):
    v = 0; conf = 1
    for n in range(1, 6):
        c = vocr.norm(vocr.cell(f, n)).ravel(); s = X @ c; i = s.argmax(); d = Y[i]
        conf = min(conf, s[i] - s[Y != d].max()); v += (0 if d == 10 else d) * 10 ** n
    return v, conf
