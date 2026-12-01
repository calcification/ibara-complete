#!/usr/bin/env python3
"""Check cross-emulator inputs and compare Stage 1 state on advancing frames."""
import argparse
import csv
from pathlib import Path

from route_to_plan import read_route


def read_csv(path):
    with path.open(newline="") as source:
        return list(csv.DictReader(source))


def pad_mask(row):
    raw = int(row["raw_pad_buttons"])
    # PS2 Cross is shot and Circle is bomb in the default configuration.
    return (raw & 15) | ((raw & 16) << 1) | ((raw & 32) >> 1)


def compare(mame_path, ps2_path):
    expected = read_route(mame_path)
    mame = read_csv(mame_path)
    ps2 = read_csv(ps2_path)
    actual = [pad_mask(row) for row in ps2]
    offsets = [
        i for i in range(len(actual) - len(expected) + 1)
        if actual[i:i + len(expected)] == expected
    ]
    if len(offsets) != 1:
        raise ValueError(f"expected one exact input alignment, found {len(offsets)}")

    start = offsets[0]
    print(f"Inputs: {len(expected)}/{len(expected)} matched at PS2 row offset {start}")
    if any(int(b["tick"]) - int(a["tick"]) != 1 for a, b in zip(mame, mame[1:])):
        raise ValueError("MAME has a held refresh; this comparison needs advancing frames")
    aligned = ps2[start:start + len(expected) + 1]
    if len(aligned) != len(expected) + 1:
        raise ValueError("capture one trailing PS2 sample to compare post-update state")
    for field in ("outer_loop", "gameplay_tick"):
        if any(int(b[field]) - int(a[field]) != 1 for a, b in zip(aligned, aligned[1:])):
            raise ValueError(f"non-consecutive PS2 {field}; check cadence before comparing state")

    # MAME reads state after its update. The PS2 row with the same input is
    # sampled before that update, so compare state against the following row.
    updated = aligned[1:]
    comparisons = {
        "position": (("player_x", "player_x_16_16"), ("player_y", "player_y_16_16")),
        "score": (("score", "score"),),
        "hostile bullets": (("hostile_bullets", "hostile_bullets"),),
    }
    for label, fields in comparisons.items():
        first = next((
            i for i, (arcade, port) in enumerate(zip(mame, updated))
            if any(int(arcade[left]) != int(port[right]) for left, right in fields)
        ), None)
        result = "all match" if first is None else f"first difference at frame {first}"
        print(f"{label}: {result}")
    print(f"Final score: MAME {mame[-1]['score']}, PS2 {updated[-1]['score']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mame", type=Path)
    parser.add_argument("ps2", type=Path)
    args = parser.parse_args()
    try:
        compare(args.mame, args.ps2)
    except (OSError, KeyError, TypeError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
