#!/usr/bin/env python3
"""Report the first mismatch by field in stage-relative PS2 and MAME traces."""
import argparse
import csv
import sys
from pathlib import Path

FIELDS = {
    "seed": 1, "scene": 2, "x": 4, "y": 5, "score": 6, "enemies": 7,
    "bullets": 8, "enemy_type_sum": 9, "rank": 10,
}


def read_rows(path):
    rows = [line.split() for line in path.read_text().splitlines()]
    if not rows:
        raise ValueError(f"{path}: trace is empty")
    for update, row in enumerate(rows):
        if len(row) != 15 or int(row[0]) != update:
            raise ValueError(f"{path}: invalid or missing row at relative update {update}")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ps2", type=Path)
    parser.add_argument("arcade", type=Path)
    args = parser.parse_args()
    try:
        ps2, arcade = read_rows(args.ps2), read_rows(args.arcade)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(f"Compared {min(len(ps2), len(arcade))} updates (PS2 {len(ps2)}, arcade {len(arcade)})")
    out = csv.writer(sys.stdout)
    out.writerow(("field", "first_different_update", "ps2", "arcade"))
    for field, col in FIELDS.items():
        mismatch = next(((p[0], p[col], a[col]) for p, a in zip(ps2, arcade) if p[col] != a[col]), None)
        out.writerow((field, *(mismatch or ("", "", ""))))


if __name__ == "__main__":
    main()
