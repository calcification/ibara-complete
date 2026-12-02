#!/usr/bin/env python3
"""Leave-one-route-out test of the per-update cost model on exact costs (research/phase51, step 2c).

    python3 research/phase51/cost_cv.py DIR FEATSUFFIX ROUTE... [--lam 1.0]

Per route: DIR/p<route>_costs.csv (probe_costs.py, unsampled run: exact cost and refreshes per update),
DIR/q<route>_<FEATSUFFIX>.csv (features2.lua; the game is the same with or without the sampler, checked by comparing
features.lua logs), DIR/p<route>_probe.txt (#objects / #pieces) and DIR/p<route>.csv (area drawn of update t is in the
list submitted at t + 1). Ridge regression on standardized features; each route predicted by the other routes' model
over the 600-update window from the Hadou release. A hold is predicted when the cost passes 16.57 ms.
"""
import argparse
import csv
import json
import subprocess
import sys

import numpy as np

DEAD = 16.57
LO, HI = 12814, 13414


class Keys:
    """Key each update by (n, tick), n = earlier occurrences of the same tick value: the gameplay tick 0x0C21F880
    restarts or counts down between scenes, so a whole-game run repeats tick values. Within one pass through a stretch
    of ticks, t - 1, t and t + 1 share n, and a missed row in one file only shifts that one value."""

    def __init__(self):
        self.seen = {}

    def __call__(self, t):
        n = self.seen.get(t, 0)
        self.seen[t] = n + 1
        return (n, t)


def counts(path):
    out, pend, key = {}, {}, Keys()
    for line in open(path):
        if line[0] == "C":
            _, n, v = line.split()
            pend[n] = int(v)
        elif line.startswith("E tick"):
            v = int(line.split()[3])
            n, t = key(v)
            if pend:
                out[(n, t - 1)] = dict(pend)
                pend = {}
    return out


def load(d, fs, route, lag=False, window=True):
    cost, key = {}, Keys()
    for r in csv.DictReader(open(f"{d}/p{route}_costs.csv")):
        k = key(int(r["tick"]))
        if r["refreshes"]:
            cost[k] = (float(r["total_ms"]), int(r["refreshes"]))
    feat, key = {}, Keys()
    for r in csv.DictReader(open(f"{d}/q{route}_{fs}.csv")):
        feat[key(int(r["tick"]))] = r
    names = [k for k in next(iter(feat.values())) if k != "tick"]
    area, key = {}, Keys()
    for r in csv.DictReader(open(f"{d}/p{route}.csv")):
        if int(r["draws"] or 0) > 0:
            lb, dr = float(r["list_bytes"]), float(r["draws"])
            # the list is 6 bytes of header and end plus 20 per draw command; the rest is graphics uploads
            area.setdefault(key(int(r["logic"])), (float(r["dest_vram_blocks"]), lb, dr, lb - 6 - 20 * dr))
    cn = counts(f"{d}/p{route}_probe.txt")
    T, X, y, h = [], [], [], []
    for (s, t), (c, rf) in sorted(cost.items()):
        k, prev, nxt = (s, t), (s, t - 1), (s, t + 1)
        if window and not (LO <= t < HI):
            continue
        if not window and t < 1:
            continue
        if k not in feat or nxt not in area or k not in cn or (lag and prev not in feat):
            continue
        T.append(t)
        row = [float(feat[k][n]) for n in names] + [cn[k].get("objects", 0), cn[k].get("pieces", 0), *area[nxt]]
        if lag:  # the previous update's state as well (routines see the table partway through the update)
            row += [float(feat[prev][n]) for n in names]
        X.append(row)
        y.append(c)
        h.append(rf > 1)
    return (np.array(T), np.array(X), np.array(y), np.array(h),
            names + ["objects", "pieces", "area", "list_bytes", "draws", "uploads"] + ([n + "@-1" for n in names] if lag else []))


def cad(path, tag, holds):
    with open(path, "w") as f:
        f.write("window,frame,tick\n")
        fr = 0
        for i, x in enumerate(holds):
            f.write(f"{tag},{fr},{i}\n")
            fr += 1
            if x:
                f.write(f"{tag},{fr},{i}\n")
                fr += 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("feat")
    ap.add_argument("routes", nargs="+")
    ap.add_argument("--lam", type=float, default=1.0)
    ap.add_argument("--drop", default="", help="comma-separated feature names to leave out")
    ap.add_argument("--keep", default="", help="comma-separated feature names to use alone (with their @-1 copies "
                    "under --lag); names ending in * match by prefix")
    ap.add_argument("--lag", action="store_true", help="add the previous update's features")
    ap.add_argument("--whole", default="", help="comma-separated routes used whole (not the Stage 6 window)")
    ap.add_argument("--split", default="", help="ROUTE:N,...: cut a whole route into N contiguous parts, each held out "
                    "on its own (a long run then tests stage against stage)")
    args = ap.parse_args()
    whole = set(args.whole.split(","))
    data = {r: load(args.dir, args.feat, r, args.lag, r not in whole) for r in args.routes}
    for item in filter(None, args.split.split(",")):
        r, n = item.split(":")
        T, X, y, h, nm = data.pop(r)
        args.routes.remove(r)
        for i, part in enumerate(np.array_split(np.arange(len(T)), int(n))):
            data[f"{r}{i}"] = (T[part], X[part], y[part], h[part], nm)
            args.routes.append(f"{r}{i}")
    names = data[args.routes[0]][4]
    keep = [i for i, n in enumerate(names) if n not in set(args.drop.split(","))]
    if args.keep:
        want = args.keep.split(",")
        keep = [i for i in keep if any(n.split("@")[0] == w or (w.endswith("*") and n.startswith(w[:-1]))
                                       for n in [names[i]] for w in want)]
        print(f"{len(keep)} features")
    tot = {"m": 0, "mi": 0, "x": 0}
    accs, errs, secs = [], [], []
    for test in args.routes:
        X = np.vstack([data[r][1][:, keep] for r in args.routes if r != test])
        y = np.concatenate([data[r][2] for r in args.routes if r != test])
        mu, sd = X.mean(0), X.std(0) + 1e-9
        A = np.c_[np.ones(len(X)), (X - mu) / sd]
        reg = args.lam * np.eye(A.shape[1])
        reg[0, 0] = 0
        c = np.linalg.solve(A.T @ A + reg, A.T @ y)
        T, Xt, yt, ht, _ = data[test]
        p = np.c_[np.ones(len(Xt)), (Xt[:, keep] - mu) / sd] @ c
        e = p - yt
        ph = p > DEAD
        cad(f"{args.dir}/{test}_refcv.cad", test, ht)
        cad(f"{args.dir}/{test}_predcv.cad", test, ph)
        r = json.loads(subprocess.run([sys.executable, "research/phase22/score_slowdown.py", f"{args.dir}/{test}_refcv.cad",
                                       f"{args.dir}/{test}_predcv.cad", "--reference-kind", "diagnostic"],
                                      capture_output=True, text=True).stdout)
        tot["m"] += r["matched_events"]
        tot["mi"] += r["missed_events"]
        tot["x"] += r["extra_events"]
        accs.append((ph == ht).mean())
        errs.append(e)
        ref = [int(ht[i:i + 60].sum()) for i in range(0, len(ht), 60)]
        pr = [int(ph[i:i + 60].sum()) for i in range(0, len(ph), 60)]
        sec = np.mean(np.abs(np.array(ref) - np.array(pr)))
        secs.append(sec)
        near = np.abs(yt - DEAD) < 1.0
        print(f"  {test:8} holds {ht.sum():3}  err sd {e.std():.2f} bias {e.mean():+.2f}  near-line err sd "
              f"{e[near].std():.2f}  accuracy {(ph == ht).mean() * 100:5.1f}%  events "
              f"{r['matched_events']}/{r['missed_events']}/{r['extra_events']}  per-second diff {sec:.1f}")
    n = tot["m"] + tot["mi"] + tot["x"]
    e = np.concatenate(errs)
    print(f"overall: err sd {e.std():.3f} ms, accuracy {np.mean(accs) * 100:.1f}%, events {tot['m']}/{tot['mi']}/"
          f"{tot['x']} -> score {100 * tot['m'] / max(n, 1):.1f}%, per-second diff {np.mean(secs):.1f} of 60")
    return 0


if __name__ == "__main__":
    sys.exit(main())
