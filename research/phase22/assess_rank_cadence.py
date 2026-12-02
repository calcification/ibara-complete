#!/usr/bin/env python3
"""Summarize inverse-rank changes on held and advancing arcade refreshes."""

import argparse
import csv
from collections import Counter
from pathlib import Path


def read_samples(path, start):
    with path.open(newline="") as source:
        reader = csv.DictReader(source)
        tick_key = "relative" if "relative" in (reader.fieldnames or ()) else "tick"
        samples = {}
        for row in reader:
            tick = int(row[tick_key])
            if tick < start:
                continue
            frame, rank = int(row["frame"]), int(row["rank"])
            sample = tick, rank
            if frame in samples and samples[frame] != sample:
                raise ValueError(f"conflicting samples at refresh {frame}")
            samples[frame] = sample
    return list(samples.items())


def rank_intervals(samples, step):
    changes = {0: Counter(), 1: Counter()}
    near_floor = Counter()
    for (frame, (tick, rank)), (next_frame, (next_tick, next_rank)) in zip(samples, samples[1:]):
        advanced = next_tick - tick
        if next_frame != frame + 1 or advanced not in changes:
            raise ValueError(f"nonconsecutive samples at refreshes {frame} and {next_frame}")
        if min(rank, next_rank) <= step:
            near_floor[advanced] += 1
        else:
            changes[advanced][rank - next_rank] += 1
    return changes, near_floor


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", nargs="+", type=Path)
    parser.add_argument("--step", type=int, default=16, help="the observed arcade time-creep amount")
    parser.add_argument("--start-tick", type=int, default=0)
    parser.add_argument("--event-residue", action="append", type=int,
                        help="known non-creep rank cost modulo 256, repeat for each residue")
    args = parser.parse_args()
    if args.step < 1:
        parser.error("--step must be positive")
    events = set(args.event_residue or [])
    if any(not 0 <= event < 256 for event in events):
        parser.error("event residues must lie in 0..255")
    creep_by_residue = {}
    for charges in range(3):  # a refresh can sample up to two neighboring updates' charges
        for event in events:
            residue = (event + charges * args.step) % 256
            if residue in creep_by_residue:
                parser.error("event residues overlap after accounting for up to two creep charges")
            creep_by_residue[residue] = charges
    for path in args.trace:
        try:
            samples = read_samples(path, args.start_tick)
            if len(samples) < 2:
                raise ValueError("need at least two samples")
            changes, near_floor = rank_intervals(samples, args.step)
            if events:
                unexpected = {delta % 256 for counts in changes.values() for delta in counts} - creep_by_residue.keys()
                if unexpected:
                    raise ValueError(f"unexpected rank cost residues {sorted(unexpected)}")
        except (OSError, ValueError, KeyError) as exc:
            parser.error(f"{path}: {exc}")
        print(path)
        creep_count = 0
        for advanced, label in ((0, "held"), (1, "advanced")):
            deltas = sorted(changes[advanced].items())
            histogram = ", ".join(f"{delta:+d} × {count}" for delta, count in deltas)
            print(f"  {label}: {sum(changes[advanced].values())} above floor, "
                  f"{near_floor[advanced]} excluded near floor")
            print(f"    rank decrements: {histogram or 'none'}")
            if events:
                inferred = sum(count * creep_by_residue[delta % 256] for delta, count in deltas)
                creep_count += inferred
                print(f"    inferred creep charges: {inferred}")
        if events:
            print(f"  total creep charges: {creep_count}, advanced above floor: {sum(changes[1].values())}")


if __name__ == "__main__":
    main()
