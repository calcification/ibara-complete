#!/usr/bin/env python3
"""Refit SLOWDOWN ARCADE's cost model on a lockstep run, pulled toward the current model (research/phase56).

    python3 research/phase56/slowdown_refit.py PS2_ROWS PS2_STATE ARC_ROWS ARC_COSTS [--lam 30] [--blocks 8]
        [--out ps2/hooks/arcade_cost_model.h] [--routes NAME]

PS2_STATE  a PCSX2 savestate of the playback on a trace disc built with --define SLOWDOWN_TRACE --define
           SLOWDOWN_TRACE_COUNTS (ps2/hooks/arcade_slowdown.c): each prediction's tick and cost at 0x01C80000, and
           the counts it used at 0x01A00000 (one row of COST_WORDS halfwords; the uploads word in 16-byte units).
The other arguments are research/phase54/slowdown_compare.py's. Each update's counts (and the previous prediction's,
for the terms on the previous update) are joined to the arcade's measured cost by tick, as there.

The fit is the model's own form (the constant and one weight per term of ps2/hooks/arcade_cost_model.h), by ridge
regression toward the current weights: each weight's change is penalised by --lam on the standardised count, so
terms this run hardly exercises keep their old value (the original training data, research/phase51, is not kept).
--blocks N: leave-one-block-out over N contiguous stretches, the current model against the refit, on the cost error
and on the held refreshes (one hold at most in a row, as on the PS2). --out writes the refit on the whole run.
"""
import argparse
import re
import struct
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "research/phase54")]
import slowdown_compare as sc  # noqa: E402
from p2s_tools import load_ee  # noqa: E402

COUNTS = 0x01A00000
HEADER = ROOT / "ps2/hooks/arcade_cost_model.h"


def enum_words():
    text = (ROOT / "ps2/hooks/arcade_cost.h").read_text()
    body = text[text.index("enum {") + 6:text.index("COST_WORDS")]
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    return [w.strip() for w in body.split(",") if w.strip()]


def model(path):
    text = Path(path).read_text()
    base = int(re.search(r"COST_BASE_NS (-?\d+)", text).group(1))
    dead = int(re.search(r"COST_DEADLINE_NS (\d+)", text).group(1))
    terms = [(n, int(p), int(w)) for n, p, w in re.findall(r"\{(COST_\w+), (\d), (-?\d+)\}", text)]
    return base, dead, terms


def holds(cost_ms, dead_ms):
    """Each update over the deadline is held one refresh (the PS2's next pass runs the waiting update; the one after
    predicts again, so consecutive updates can each be held, as on the arcade)."""
    return np.asarray(cost_ms) > dead_ms


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ("ps2_rows", "ps2_state", "arc_rows", "arc_costs"):
        ap.add_argument(a)
    ap.add_argument("--lam", type=float, default=30.0)
    ap.add_argument("--blocks", type=int, default=8)
    ap.add_argument("--out")
    ap.add_argument("--only", default="", help="comma-separated term name prefixes (e.g. COST_H4,COST_HITBOXES): "
                    "refit only these and the constant; the rest keep their weights")
    ap.add_argument("--routes", default="", help="added to the header's list of training routes")
    args = ap.parse_args()

    words = enum_words()
    nw = len(words)
    base, dead, terms = model(HEADER)
    # PS2_STATE may be several states of the same playback, "path@FROM": built with SLOWDOWN_TRACE_COUNTS_FROM=FROM
    states = [(p.split("@")[0], int(p.split("@")[1]) if "@" in p else 0) for p in args.ps2_state.split(",")]
    rows = 0x00200000 // (nw * 2)
    w_old = np.array([w for _, _, w in terms], float) / 1e6  # ms per count
    ps2_rows = sc.read_rows(args.ps2_rows, True)
    arc_rows = sc.read_rows(args.arc_rows, False)
    arc, _ = sc.join(arc_rows, sc.arcade_measurements(args.arc_costs), lambda s, t: (None, t))
    # each state is joined to the rows on its own (two playbacks can differ by a prediction repeated in a loader hold)
    got = {}  # update: (counts of the terms, traced cost)
    saturated = 0
    for path, first in states:
        ram = load_ee(Path(path))
        n, sig = struct.unpack_from("<2I", ram, sc.TRACE)
        if sig != sc.SIGNATURE:
            sys.exit(f"{path}: no SLOWDOWN_TRACE rows")
        recs = []
        for i in range(n):
            w0, w1 = struct.unpack_from("<2I", ram, sc.TRACE + 16 + 8 * i)
            recs.append(((w0 >> 24, w0 & 0xFFFFFF), w1 >> 31, (w1 & 0x7FFFFFFF) / 1000.0, i))
        cnt = np.full((n, nw), np.nan)
        k = max(0, min(rows, n - first))
        cnt[first:first + k] = np.frombuffer(bytes(ram[COUNTS:COUNTS + k * nw * 2]), dtype="<u2").reshape(k, nw)
        saturated += int((cnt == 0xFFFF).sum())
        cnt[:, words.index("COST_UPLOADS")] *= 16
        ps2, _ = sc.join(ps2_rows, recs, lambda s, t: (s, t))
        for u, (_, cost, i) in ps2.items():
            if u in got or u not in arc or i < 1:
                continue
            x = np.array([min(cnt[i - 1 if prev else i, words.index(name)], 0x01000000) for name, prev, _ in terms])
            # a row whose counts do not give back its traced prediction was overwritten (or saturated): left out
            if not np.isnan(x).any() and abs(base / 1e6 + x @ w_old - cost) < 0.05:
                got[u] = (x, cost)
    if saturated:
        print(f"warning: {saturated} saturated counts", file=sys.stderr)
    us = sorted(got)
    print(f"{len(us)} updates with counts that give back their traced prediction")
    X = np.array([got[u][0] for u in us])
    y = np.array([arc[u][1] for u in us])
    y_hold = np.array([arc[u][0] for u in us])
    only = [o for o in args.only.split(",") if o]
    free = np.array([not only or any(t[0].startswith(o) for o in only) for t in terms])
    p_old = base / 1e6 + X @ w_old

    def fit(Xt, yt):
        sd = Xt.std(0) + 1e-9
        r = yt - Xt @ w_old  # fit the change from the current weights
        A = np.c_[np.ones(len(Xt)), (Xt / sd)[:, free]]
        reg = args.lam * len(Xt) / 1000.0 * np.eye(A.shape[1])
        reg[0, 0] = 0
        c = np.linalg.solve(A.T @ A + reg, A.T @ r)
        w = w_old.copy()
        w[free] += c[1:] / sd[free]
        return c[0], w

    def score(label, p, sel):
        e = p[sel] - y[sel]
        ph, ah = holds(p[sel], dead / 1e6), y_hold[sel]
        print(f"  {label:8} cost error {np.mean(np.abs(e)):.3f} ms, bias {np.mean(e):+.3f}; held PS2 {ph.sum():4d} "
              f"arcade {ah.sum():4d} both {(ph & ah).sum():4d}; agreement {np.mean(ph == ah) * 100:.2f}%")

    blocks = np.array_split(np.arange(len(us)), args.blocks)
    p_cv = np.empty(len(us))
    for b in blocks:
        tr = np.setdiff1d(np.arange(len(us)), b)
        b0, w = fit(X[tr], y[tr])
        p_cv[b] = b0 + X[b] @ w
    for k, b in enumerate(blocks):
        print(f"block {k} (updates {us[b[0]]}..{us[b[-1]]})")
        score("current", p_old, b)
        score("refit", p_cv, b)
    print("all")
    allb = np.arange(len(us))
    score("current", p_old, allb)
    score("refit", p_cv, allb)

    b0, w = fit(X, y)
    if args.out:
        text = HEADER.read_text()
        new_base = int(round(base + b0 * 1e6))
        text = re.sub(r"COST_BASE_NS -?\d+", f"COST_BASE_NS {new_base}", text)
        for (name, prev, _), wi in zip(terms, w):
            text = re.sub(rf"\{{{name}, {prev}, -?\d+\}}", f"{{{name}, {prev}, {int(round(wi * 1e6))}}}", text, count=1)
        if args.routes:
            text = re.sub(r"(Routes: [^;]*)", rf"\1 {args.routes}", text, count=1)
            text = text.replace("ridge lambda 3.0. */", f"ridge lambda 3.0; then {args.routes} by\n * "
                                f"research/phase56/slowdown_refit.py, lambda {args.lam:g} toward those weights. */")
        bound = np.abs(X.max(0) * 4 * w * 1e6).max()
        if bound >= 2 ** 30:
            sys.exit(f"a term reaches {bound:.0f} ns at four times this run's counts: over 32 bits")
        Path(args.out).write_text(text)
        print(f"wrote {args.out}: constant {new_base} ns")
    return 0


if __name__ == "__main__":
    sys.exit(main())
