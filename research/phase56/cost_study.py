#!/usr/bin/env python3
"""Which counts explain the arcade's update cost across runs (research/phase56): train on some runs, test on others.

    python3 research/phase56/cost_study.py DIR --train run4 --test run1 [--sets ps2,bits,draws] [--lam 3]
        [--baseline run4:SLOW_CSV,run1:SLOW_CSV]

DIR holds, per run NAME, the files of research/phase51/features2.lua run over tools/arcade_sync.lua with the probe
(FEATURES=DIR/qNAME_feat.csv, AREA=DIR/pNAME.csv, IBARA_PROBE=DIR/pNAME_probe.txt) and probe_costs.py's
DIR/pNAME_costs.csv. Each update's cost is fitted (ridge on standardised counts, this update's and the previous
one's) from a set of counts:

  ps2    the counts SLOWDOWN ARCADE reads now (arcade_cost.h), uploads from the draw list's size
  bits   ps2 plus every table's entries by flag bit (features2.lua's <table>_b0..b31): readable on the PS2
  draws  bits plus the draw list's draw count and size: not readable on the PS2 as such

Reports the cost error and the held refreshes (one at most in a row, as the PS2 holds) on each test run; --baseline
adds the current model's own predictions (slowdown_compare.py --csv) for the same updates.
"""
import argparse
import csv
import sys

import numpy as np

DEAD = 16.57
PS2 = ["hitboxes", "hitboxes_next", "subrects", "subrects_next", "matched", "matched_next", "pairrects",
       "pairrects_next", "enemies", "enemy_rects", "bullets", "bullet_rects", "groups", "group_rects", "shots",
       *[f"g{i}" for i in range(8)], *[f"{p}{k}_{s}" for p in ("s1", "s2", "h4") for s in "ab" for k in "rpq"],
       "fx", *[f"fx{i}" for i in range(12)]]


def load(d, name):
    feat, last = {}, None
    for r in csv.DictReader(open(f"{d}/q{name}_feat.csv")):
        feat[int(r["tick"])] = r  # whole runs here: the tick never repeats (MATCH_TICK, continues hold it)
        last = r
    cols = [k for k in last if k != "tick"]
    area = {}
    for r in csv.DictReader(open(f"{d}/p{name}.csv")):
        if int(r["draws"] or 0) > 0:
            t = int(r["logic"])
            lb, dr = float(r["list_bytes"]), float(r["draws"])
            area.setdefault(t, (dr, float(r["visible_draws"]), float(r["dest_vram_blocks"]), lb, lb - 6 - 20 * dr))
    cost = {}
    for r in csv.DictReader(open(f"{d}/p{name}_costs.csv")):
        if r["refreshes"]:
            cost[int(r["tick"])] = (float(r["total_ms"]), int(r["refreshes"]) > 1)
    ticks = [t for t in sorted(cost) if t in feat and t - 1 in feat and t + 1 in area]
    return cols, feat, area, cost, ticks


def design(run, names, draws):
    cols, feat, area, cost, ticks = run
    X = []
    for t in ticks:
        row = [float(feat[t][n] or 0) for n in names] + [float(feat[t - 1][n] or 0) for n in names]
        a = area[t + 1]
        row.append(a[4])  # uploads (the list's bytes beyond its draw commands)
        if draws:
            row += list(a[:4])
        X.append(row)
    return np.array(X), np.array([cost[t][0] for t in ticks]), np.array([cost[t][1] for t in ticks])


def holds(c):
    out, was = [], False
    for x in c:
        h = not was and x > DEAD
        out.append(h)
        was = h
    return np.array(out)


def score(label, p, y, h):
    e = p - y
    ph = holds(p)
    print(f"  {label:9} cost error {np.mean(np.abs(e)):.3f} ms, bias {np.mean(e):+.3f}; held {ph.sum():5d} / arcade "
          f"{h.sum():5d}, both {(ph & h).sum():5d}; agreement {np.mean(ph == h) * 100:.2f}%")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("dir")
    ap.add_argument("--train", required=True)
    ap.add_argument("--test", required=True)
    ap.add_argument("--sets", default="ps2,bits,draws")
    ap.add_argument("--lam", type=float, default=3.0)
    ap.add_argument("--baseline", default="")
    args = ap.parse_args()
    runs = {n: load(args.dir, n) for n in set(args.train.split(",")) | set(args.test.split(","))}
    base = {}
    for item in filter(None, args.baseline.split(",")):
        n, path = item.split(":")
        base[n] = {int(r["tick"]): float(r["ps2_ms"]) for r in csv.DictReader(open(path))}
    bits = sorted({c for r in runs.values() for c in r[0] if "_b" in c})
    for s in args.sets.split(","):
        names = PS2 + (bits if s in ("bits", "draws") else [])
        names = [n for n in names if all(n in r[0] for r in runs.values())]
        tr = [design(runs[n], names, s == "draws") for n in args.train.split(",")]
        X = np.vstack([m[0] for m in tr])
        y = np.concatenate([m[1] for m in tr])
        keep = X.std(0) > 0
        mu, sd = X[:, keep].mean(0), X[:, keep].std(0)
        A = np.c_[np.ones(len(X)), (X[:, keep] - mu) / sd]
        reg = args.lam * np.eye(A.shape[1])
        reg[0, 0] = 0
        c = np.linalg.solve(A.T @ A + reg, A.T @ y)
        print(f"{s}: {int(keep.sum())} counts, trained on {args.train} ({len(y)} updates)")
        for n in args.test.split(","):
            Xt, yt, ht = design(runs[n], names, s == "draws")
            p = c[0] + ((Xt[:, keep] - mu) / sd) @ c[1:]
            print(f" test {n}:")
            score(s, p, yt, ht)
            if n in base:
                ticks = runs[n][4]
                sel = np.array([t in base[n] for t in ticks])
                pb = np.array([base[n].get(t, 0.0) for t in ticks])
                score("current", pb[sel], yt[sel], ht[sel])
                score(s + "*", p[sel], yt[sel], ht[sel])
    return 0


if __name__ == "__main__":
    sys.exit(main())
