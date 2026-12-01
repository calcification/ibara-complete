#!/usr/bin/env python3
"""Convert a base Ibara MAME route CSV from cv1000_input_route.lua to shared input JSON."""
import argparse
import csv
from itertools import groupby
import json
from pathlib import Path

CONTROLS = ("up", "down", "left", "right", "shot", "bomb")


def read_route(path):
    with path.open(newline="") as source:
        masks = []
        for frame, row in enumerate(csv.DictReader(source)):
            if int(row["frame"]) != frame:
                raise ValueError(f"expected consecutive refresh {frame}")
            mask = int(row["observed_input"])
            if not 0 <= mask < (1 << len(CONTROLS)):
                raise ValueError(f"unexpected controls on refresh {frame}: {mask}")
            masks.append(mask)
    if not masks:
        raise ValueError("no observed input rows")
    return masks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        masks = read_route(args.trace)
        segments = [
            [sum(1 for _ in run), [name for i, name in enumerate(CONTROLS) if mask & (1 << i)]]
            for mask, run in groupby(masks)
        ]
        plan = {"version": 1, "name": "ibara_arcade_stage1",
                "anchor": "stage1_first_live_hostile_shot", "segments": segments}
        with args.output.open("x") as output:
            json.dump(plan, output, indent=2)
            output.write("\n")
    except (OSError, KeyError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
