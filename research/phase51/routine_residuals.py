#!/usr/bin/env python3
"""Which routines carry the cost model's leftover error (research/phase51, step 2c).

    python3 research/phase51/routine_residuals.py DIR PREFIX FEATSUFFIX ROUTE...

Per route: DIR/PREFIX<route>_funcs.csv (aggregate.py), DIR/PREFIX<route>_FEATSUFFIX.csv (features.lua or
features2.lua), DIR/PREFIX<route>_probe.txt (for the #objects / #pieces counts) and DIR/PREFIX<route>.csv (blitter
statistics: area drawn of update t is in the list submitted at t + 1). Each routine's per-update time is fitted to all
features by ridge regression, leaving one route out; prints, per routine, the held-out error it contributes and its
share of the total, plus the summed model's error.
"""
import csv
import sys

import numpy as np

D, PRE, FS = sys.argv[1:4]
ROUTES = sys.argv[4:]
LO, HI = 12814, 13414


def counts(path):
    out, pend = {}, {}
    for line in open(path):
        if line[0] == "C":
            _, n, v = line.split()
            pend[n] = int(v)
        elif line.startswith("E tick"):
            v = int(line.split()[3])
            if pend:
                out[v - 1] = dict(pend)
                pend = {}
    return out


def load(route):
    base = f"{D}/{PRE}{route}"
    feat = {int(r["tick"]): r for r in csv.DictReader(open(f"{base}_{FS}.csv"))}
    names = [k for k in next(iter(feat.values())) if k != "tick"]
    area = {}
    for r in csv.DictReader(open(f"{base}.csv")):
        if int(r["draws"] or 0) > 0:
            area.setdefault(int(r["logic"]), float(r["dest_vram_blocks"]))
    cn = counts(f"{base}_probe.txt")
    rows = list(csv.DictReader(open(f"{base}_funcs.csv")))
    fns = [c for c in rows[0] if c not in ("tick", "busy_ms")]
    T, X, Y = [], [], []
    for r in rows:
        t = int(r["tick"])
        if not (LO <= t < HI) or t not in feat or t + 1 not in area or t not in cn:
            continue
        x = [float(feat[t][k]) for k in names] + [cn[t].get("objects", 0), cn[t].get("pieces", 0), area[t + 1]]
        T.append(t)
        X.append(x)
        Y.append({f: float(r[f]) for f in fns})
    return np.array(T), np.array(X), Y, names + ["objects", "pieces", "area"]


data = {r: load(r) for r in ROUTES}
names = data[ROUTES[0]][3]
fns = sorted(set().union(*[set(y) for r in ROUTES for y in data[r][2]]))
Ym = {r: np.array([[y.get(f, 0.0) for f in fns] for y in data[r][2]]) for r in ROUTES}
resid = {r: np.zeros_like(Ym[r]) for r in ROUTES}
for test in ROUTES:
    tr = [r for r in ROUTES if r != test]
    X = np.vstack([data[r][1] for r in tr])
    mu, sd = X.mean(0), X.std(0) + 1e-9
    A = np.c_[np.ones(len(X)), (X - mu) / sd]
    Y = np.vstack([Ym[r] for r in tr])
    lam = 1.0
    C = np.linalg.solve(A.T @ A + lam * np.eye(A.shape[1]), A.T @ Y)
    At = np.c_[np.ones(len(data[test][1])), (data[test][1] - mu) / sd]
    resid[test] = At @ C - Ym[test]
R = np.vstack([resid[r] for r in ROUTES])
Yall = np.vstack([Ym[r] for r in ROUTES])
tot = R.sum(1)
print(f"summed model held-out error sd {tot.std():.3f} ms (busy sd {Yall.sum(1).std():.3f})")
for r in ROUTES:
    e = resid[r].sum(1)
    print(f"  {r:8} err sd {e.std():.3f} bias {e.mean():+.3f}")
# contribution of each routine to the total error variance: cov(resid_f, total)
contrib = np.array([np.cov(R[:, j], tot)[0, 1] for j in range(len(fns))]) / tot.var()
order = np.argsort(-contrib)
print("routine    share  resid sd  time mean  time sd")
for j in order[:15]:
    print(f"{fns[j]}  {contrib[j]*100:5.1f}%  {R[:, j].std():.3f}    {Yall[:, j].mean():.3f}     {Yall[:, j].std():.3f}")
