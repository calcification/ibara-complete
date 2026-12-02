#!/usr/bin/env python3
"""Test slowdown using workload from completed gameplay updates only."""

import argparse
import json
from pathlib import Path

import numpy as np

from assess_draw_deadline import COST_FEATURES, IRQ_PERIOD_MS, linear_fit, read_route, score

OBJECTS = ("active_enemies", "rose_pods", "hostile_bullets", "player_shots")
HISTORY = 2


def features(route, family):
    rows = route.updates
    draw = np.asarray([[row[name] for name in COST_FEATURES["command_mix"]] for row in rows], dtype=float)
    counts = np.asarray([[row[name] for name in OBJECTS] for row in rows], dtype=float)
    if family == "draw":
        return draw
    if family == "objects":
        return counts
    # Shot/enemy and shot/bullet pairs proxy the upper bound on collision checks.
    pairs = counts[:, :1] * counts[:, -1:], counts[:, 2:3] * counts[:, -1:]
    return np.concatenate((draw, counts, *pairs), axis=1)


def past_work(route, family, trend):
    work = features(route, family)
    previous = work[HISTORY - 1:-1]
    if trend:
        return np.column_stack((previous, previous - work[:-HISTORY]))
    return previous


def calibrate_cutoff(estimates, truth):
    """Choose a cutoff on training ticks by hold F1, with a tie favoring the video period."""
    candidates = np.append(np.unique(estimates[estimates > 0]), IRQ_PERIOD_MS)
    expected = int(truth.sum())

    def quality(cutoff):
        held = estimates >= cutoff
        denominator = expected + int(held.sum())
        hits = int((held & truth).sum())
        return (hits / denominator if denominator else 0, -abs(cutoff - IRQ_PERIOD_MS))

    return float(max(candidates, key=quality))


def assess(train, test, family, trend):
    inputs = np.concatenate([past_work(route, family, trend) for route in train])
    targets = np.concatenate([np.asarray([row["elapsed_ms"] for row in route.updates[HISTORY:]])
                              for route in train])
    weights, offset = linear_fit(inputs, targets)
    training_holds = np.asarray([row["hold"] for route in train for row in route.updates[HISTORY:]], dtype=bool)
    cutoff = calibrate_cutoff(inputs @ weights + offset, training_holds)
    results = {}
    for route in test:
        # Keep the first two ticks full speed, then use only the work available at t-1 and t-2.
        estimates = np.concatenate((np.zeros(HISTORY), past_work(route, family, trend) @ weights + offset))
        measured = np.asarray([row["elapsed_ms"] for row in route.updates[HISTORY:]])
        results[route.name] = {
            "elapsed_mae_ms": round(float(np.mean(abs(estimates[HISTORY:] - measured))), 3),
            "reference_holds": sum(row["hold"] for row in route.updates),
            "video_period": score(route, estimates),
            "training_cutoff": score(route, estimates - cutoff + IRQ_PERIOD_MS),
        }
    return {"cutoff_ms": round(cutoff, 4), "routes": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", nargs=2, action="append", required=True, metavar=("NAME", "TRACE"))
    parser.add_argument("--test", nargs=2, action="append", required=True, metavar=("NAME", "TRACE"))
    args = parser.parse_args()
    paths = [(name, Path(path).resolve()) for name, path in args.train + args.test]
    if len({name for name, _ in paths}) != len(paths) or len({path for _, path in paths}) != len(paths):
        parser.error("training and test traces must have distinct names and files")
    try:
        routes = [read_route(path, name, extra_fields=OBJECTS) for name, path in paths]
        if any(len(route.updates) <= HISTORY for route in routes):
            raise ValueError("each trace needs at least three gameplay updates")
        train, test = routes[:len(args.train)], routes[len(args.train):]
        models = (("draw", False), ("objects", False), ("combined", False), ("combined", True))
        report = {
            "training": [route.name for route in train],
            "models": {family + ("_trend" if trend else ""): assess(train, test, family, trend)
                       for family, trend in models},
        }
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
