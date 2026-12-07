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

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "research/phase51"))

DEAD = 16.57
PS2 = ["hitboxes", "hitboxes_next", "subrects", "subrects_next", "matched", "matched_next", "pairrects",
       "pairrects_next", "enemies", "enemy_rects", "bullets", "bullet_rects", "groups", "group_rects", "shots",
       *[f"g{i}" for i in range(8)], *[f"{p}{k}_{s}" for p in ("s1", "s2", "h4") for s in "ab" for k in "rpq"],
       "fx", *[f"fx{i}" for i in range(12)]]


def load(d, name):
    """Each file keyed by (pass, tick) as research/phase51/cost_cv.py keys them: the tick restarts between stages in
    INVINCIBLE runs, so each tick value counts its passes; t - 1, t and t + 1 of one stretch share the pass."""
    from cost_cv import Keys
    feat, last, key = {}, None, Keys()
    for r in csv.DictReader(open(f"{d}/q{name}_feat.csv")):
        feat[key(int(r["tick"]))] = r
        last = r
    cols = [k for k in last if k != "tick"]
    area, key = {}, Keys()
    for r in csv.DictReader(open(f"{d}/p{name}.csv")):
        if int(r["draws"] or 0) > 0:
            k = key(int(r["logic"]))
            lb, dr = float(r["list_bytes"]), float(r["draws"])
            area.setdefault(k, (dr, float(r["visible_draws"]), float(r["dest_vram_blocks"]), lb, lb - 6 - 20 * dr))
    cost, key = {}, Keys()
    for r in csv.DictReader(open(f"{d}/p{name}_costs.csv")):
        k = key(int(r["tick"]))
        if r["refreshes"]:
            cost[k] = (float(r["total_ms"]), int(r["refreshes"]) > 1)
    ticks = [k for k in sorted(cost) if k in feat and (k[0], k[1] - 1) in feat and (k[0], k[1] + 1) in area]
    return cols, feat, area, cost, ticks


def design(run, names, draws):
    cols, feat, area, cost, ticks = run
    X = []
    for t in ticks:
        prev, nxt = (t[0], t[1] - 1), (t[0], t[1] + 1)
        row = [float(feat[t][n] or 0) for n in names] + [float(feat[prev][n] or 0) for n in names]
        a = area[nxt]
        row.append(a[4])  # uploads (the list's bytes beyond its draw commands)
        if draws:
            row += list(a[:4])
        X.append(row)
    return np.array(X), np.array([cost[t][0] for t in ticks]), np.array([cost[t][1] for t in ticks])


def current_weights(names):
    """The current model's weight of each design column (this update's counts, the previous update's, uploads)."""
    import re
    from pathlib import Path
    text = (Path(__file__).resolve().parents[2] / "ps2/hooks/arcade_cost_model.h").read_text()
    ps2_name = {"groups": "items", "group_rects": "item_rects", "fx": "effects"}
    w = {}
    for n, prev, ns in re.findall(r"\{COST_(\w+), (\d), (-?\d+)\}", text):
        w[(n.lower(), int(prev))] = int(ns) / 1e6
    out = [w.get((ps2_name.get(n, n), 0), 0.0) for n in names] + [w.get((ps2_name.get(n, n), 1), 0.0) for n in names]
    out.append(w.get(("uploads", 0), 0.0))
    return np.array(out)


def header_base():
    import re
    from pathlib import Path
    text = (Path(__file__).resolve().parents[2] / "ps2/hooks/arcade_cost_model.h").read_text()
    return int(re.search(r"COST_BASE_NS (-?\d+)", text).group(1)) / 1e6


def holds(c):
    """Each update over the deadline is held one refresh (the PS2's next pass runs the waiting update; the one after
    predicts again, so consecutive updates can each be held, as on the arcade)."""
    return np.asarray(c) > DEAD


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
    ap.add_argument("--window", default="", help="NAME:LO:HI,...: only those runs' ticks LO..HI-1 (the Stage 6 fixture "
                    "routes: 12814:13414, the 600 updates from the Hadou release, as research/phase51)")
    ap.add_argument("--toward", action="store_true", help="ps2 set only: ridge toward the current model's weights "
                    "(ps2/hooks/arcade_cost_model.h) instead of toward zero")
    args = ap.parse_args()
    runs = {n: load(args.dir, n) for n in set(args.train.split(",")) | set(args.test.split(","))}
    for item in filter(None, args.window.split(",")):
        n, lo, hi = item.split(":")
        if n in runs:
            runs[n] = runs[n][:4] + ([k for k in runs[n][4] if int(lo) <= k[1] < int(hi)],)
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
        prior = np.zeros(A.shape[1])
        if args.toward and s == "ps2":
            w0 = current_weights(names)[keep]  # ms per count; the standardised weight is w * sd
            prior[1:] = w0 * sd
        c = np.linalg.solve(A.T @ A + reg, A.T @ y + reg @ prior)
        print(f"{s}: {int(keep.sum())} counts, trained on {args.train} ({len(y)} updates)")
        for n in args.test.split(","):
            Xt, yt, ht = design(runs[n], names, s == "draws")
            p = c[0] + ((Xt[:, keep] - mu) / sd) @ c[1:]
            print(f" test {n}:")
            score(s, p, yt, ht)
            if s == "ps2":  # the current model on the arcade's own counts (uploads from the list, not the schedule)
                score("header", header_base() + Xt @ current_weights(names), yt, ht)
            if n in base:
                ticks = runs[n][4]
                last = {}  # the game's pass of each tick is the last (the attract demo's comes first)
                for k in ticks:
                    last[k[1]] = max(last.get(k[1], 0), k[0])
                sel = np.array([t[1] in base[n] and t[0] == last[t[1]] for t in ticks])
                pb = np.array([base[n].get(t[1], 0.0) for t in ticks])
                score("current", pb[sel], yt[sel], ht[sel])
                score(s + "*", p[sel], yt[sel], ht[sel])
    return 0


if __name__ == "__main__":
    sys.exit(main())
