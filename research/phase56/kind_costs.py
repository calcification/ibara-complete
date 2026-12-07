#!/usr/bin/env python3
"""Per-kind enemy and bullet costs for SLOWDOWN ARCADE, fitted on lockstep runs (research/phase56).

    python3 research/phase56/kind_costs.py RUN... [--lam 3] [--min 200] [--blocks 10] [--lag 0] [--test RUN...]
        [--out ps2/hooks/arcade_kind_costs.h]

RUN is NAME:SLOW_CSV:KINDS: research/phase54/slowdown_compare.py's --csv of the run (each update's PS2 prediction
and the arcade's measured cost) and tools/arcade_sync.lua's KINDS_OUT log of the same arcade run (per update, the
live enemies and enemy bullets by kind). The current model counts enemies and bullets alike whatever their kind; the
fit is the arcade's cost minus the PS2's prediction against the count of each kind (ridge, --lam per 1,000 updates),
so each kind gets the cost it has beyond the model's average. Kinds seen on fewer than --min updates keep 0.

Scores: leave-one-block-out over --blocks contiguous stretches of all RUNs (cost error, and held refreshes with at
most one in a row, as the PS2 holds), and each --test run predicted by the fit on the RUNs (a run never fitted).
--out writes the per-kind table, in nanoseconds, as a C header for arcade_cost.c.
"""
import argparse
import csv
import sys
from pathlib import Path

import numpy as np

DEAD = 16.57


def load(spec, lag):
    name, slow, kinds = spec.split(":")
    rows = {int(r["update"]): r for r in csv.DictReader(open(slow))}
    hist = {}
    for line in open(kinds):
        w = line.split()
        n, e, b, f, part = int(w[0]), {}, {}, {}, None
        for t in w[1:]:
            if t in ("E", "B", "F"):
                part = {"E": e, "B": b, "F": f}[t]
            else:
                k, c = t.split(":")
                part[int(k)] = int(c)
        hist[n] = (e, b, f)
    us = [u for u in sorted(rows) if u + lag in hist]
    return name, us, rows, hist


def holds(cost):
    """Each update over the deadline is held one refresh (the PS2's next pass runs the waiting update; the one after
    predicts again, so consecutive updates can each be held, as on the arcade)."""
    return np.asarray(cost) > DEAD


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--test", nargs="*", default=[])
    ap.add_argument("--lam", type=float, default=3.0)
    ap.add_argument("--no-constant", action="store_true", help="fit no constant (only the counts move the cost)")
    ap.add_argument("--min", type=int, default=200)
    ap.add_argument("--blocks", type=int, default=10)
    ap.add_argument("--lag", type=int, default=0, help="kinds of update u + LAG against update u's cost")
    ap.add_argument("--use", default="E,B", help="which counts: E (enemy kinds), B (bullet kinds), F (enemy flag "
                    "bits; KINDS_OUT logs from this version on)")
    ap.add_argument("--out")
    args = ap.parse_args()

    train = [load(s, args.lag) for s in args.runs]
    test = [load(s, args.lag) for s in args.test]
    use = args.use.split(",")
    seen = {}
    for _, us, _, hist in train:
        for u in us:
            for t, part in zip("EBF", hist[u + args.lag]):
                if t in use:
                    for k in part:
                        seen[(t, k)] = seen.get((t, k), 0) + 1
    cols = sorted(c for c, n in seen.items() if n >= args.min)
    print(f"{len(cols)} counts ({', '.join(f'{t} {sum(c[0] == t for c in cols)}' for t in use)}) on at least "
          f"{args.min} updates")

    def matrix(run):
        _, us, rows, hist = run
        X = np.zeros((len(us), len(cols)))
        index = {c: i for i, c in enumerate(cols)}
        for j, u in enumerate(us):
            for t, part in zip("EBF", hist[u + args.lag]):
                for k, c in part.items():
                    if (t, k) in index:
                        X[j, index[(t, k)]] = c
        p = np.array([float(rows[u]["ps2_ms"]) for u in us])
        y = np.array([float(rows[u]["arcade_ms"]) for u in us])
        h = np.array([rows[u]["arcade_hold"] == "1" for u in us])
        return X, p, y, h

    def fit(X, r):
        A = np.c_[np.ones(len(X)), X]
        reg = args.lam * len(X) / 1000.0 * np.eye(A.shape[1])
        reg[0, 0] = 1e12 if args.no_constant else 0
        c = np.linalg.solve(A.T @ A + reg, A.T @ r)
        return c[0], c[1:]

    def score(label, p, y, h):
        e = p - y
        ph = holds(p)
        print(f"  {label:8} cost error {np.mean(np.abs(e)):.3f} ms, bias {np.mean(e):+.3f}; held PS2 {ph.sum():5d} "
              f"arcade {h.sum():5d} both {(ph & h).sum():5d}; agreement {np.mean(ph == h) * 100:.2f}%")

    mats = [matrix(r) for r in train]
    X = np.vstack([m[0] for m in mats])
    p = np.concatenate([m[1] for m in mats])
    y = np.concatenate([m[2] for m in mats])
    h = np.concatenate([m[3] for m in mats])
    # the model's own prediction, held refreshes recomputed one at most in a row (as the PS2 holds)
    pcv = np.empty(len(y))
    for b in np.array_split(np.arange(len(y)), args.blocks):
        tr = np.setdiff1d(np.arange(len(y)), b)
        c0, w = fit(X[tr], y[tr] - p[tr])
        pcv[b] = p[b] + c0 + X[b] @ w
    print("training runs, leave-one-block-out:")
    score("current", p, y, h)
    score("kinds", pcv, y, h)
    c0, w = fit(X, y - p)
    for (name, *_), (Xt, pt, yt, ht) in zip(test, [matrix(r) for r in test]):
        print(f"test run {name}:")
        score("current", pt, yt, ht)
        score("kinds", pt + c0 + Xt @ w, yt, ht)
    order = np.argsort(-np.abs(w))
    print(f"constant {c0 * 1000:+.0f} us; largest kind costs (us each):",
          ", ".join(f"{cols[i][0]}{cols[i][1]} {w[i] * 1000:+.0f}" for i in order[:16]))
    if args.out:
        lines = ["/* Generated by research/phase56/kind_costs.py: each enemy and enemy bullet kind's cost beyond the model's",
                 f" * average for its table, in nanoseconds (runs: {' '.join(r[0] for r in train)}; ridge {args.lam:g}"
                 f"; lag {args.lag}). */",
                 f"#define KIND_COST_BASE_NS {int(round(c0 * 1e6))}",
                 "static const struct kind_cost { u16 kind; s32 ns; } enemy_kind_costs[] = {"]
        lines += [f"\t{{{k}, {int(round(w[i] * 1e6))}}}," for i, (t, k) in enumerate(cols) if t == "E"]
        lines += ["};", "static const struct kind_cost bullet_kind_costs[] = {"]
        lines += [f"\t{{{k}, {int(round(w[i] * 1e6))}}}," for i, (t, k) in enumerate(cols) if t == "B"]
        lines += ["};", ""]
        Path(args.out).write_text("\n".join(lines))
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
