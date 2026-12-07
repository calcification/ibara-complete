#!/usr/bin/env python3
"""Compare a PS2 Arcade run with the same inputs in MAME's original Ibara, update by update.

    python3 tools/arcade_sync.py PS2_TRACE.txt ARCADE.txt [--show 20]

PS2_TRACE: "update seed scene tick x y score enemies bullets enemy_type_sum rank" per recorded update (rpl.c
RPL_XTRACE, read from a savestate). ARCADE: tools/arcade_sync.lua's output, the same columns and then lives. Prints the first update where each
value differs (the tick is compared relative to the start, as the PS2's opening waits for the disc) and the rows
around the first difference of any kind. The RNG seed is the sharpest test: both games use the same generator, so the
seed sequences match exactly while the games are in step.
"""
import argparse
import sys


def load(path, cols):
    rows = {}
    for line in open(path):
        w = line.split()
        if len(w) < cols or w[0].startswith("#"):  # header lines (mame_rows.lua: # start, # p1start)
            continue
        n = int(w[0])
        if n in rows:  # the arcade log runs on after the game ends; keep the replay's rows
            break
        rows[n] = w
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ps2", type=str)
    ap.add_argument("arcade", type=str)
    ap.add_argument("--show", type=int, default=12)
    args = ap.parse_args()
    ps2, arc = load(args.ps2, 11), load(args.arcade, 12)
    common = sorted(set(ps2) & set(arc))
    if not common:
        print("no common updates")
        return 1
    t0p, t0a = int(ps2[common[0]][3]), int(arc[common[0]][3])
    names = ("seed", "scene", "tick", "x", "y", "score", "enemies", "bullets", "types", "rank")
    compare_clock = all(len(ps2[n]) >= 15 and len(arc[n]) >= 15 for n in common)
    if compare_clock:
        names += ("scroll",)
    first = {}
    for n in common:
        p, a = ps2[n], arc[n]
        vals = (p[1] == a[1], p[2] == a[2], int(p[3]) - t0p == int(a[3]) - t0a) + tuple(p[k] == a[k] for k in range(4, 11))
        if compare_clock:
            vals += (int(p[12]) == int(a[13]),)
        for name, ok in zip(names, vals):
            if not ok and name not in first:
                first[name] = n
    print(f"{len(common)} common updates (PS2 {len(ps2)}, arcade {len(arc)})")
    for name in names:
        print(f"  {name:6} {'first differs at update ' + str(first[name]) if name in first else 'matches throughout'}")
    if first:
        n0 = min(first.values())
        print(f"\nupdate  PS2: seed scene tick x y score en bu types rank  |  arcade: the same, lives")
        for n in range(max(0, n0 - 3), n0 + args.show):
            if n in ps2 and n in arc:
                print(f"{n:6}  {' '.join(ps2[n][1:11]):56} | {' '.join(arc[n][1:12])}")
    return 0 if not first else 1


if __name__ == "__main__":
    sys.exit(main())
