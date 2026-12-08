#!/usr/bin/env python3
"""The coin and Start presses of an arcade run's log (tools/mame_record.lua, MAME 0.289) as a CONTINUES file for
tools/arcade_sync.lua: one line "scene tick coin|start offset length" per press, offset in refreshes from the first
refresh of that scene and gameplay tick, length in refreshes.

    python3 research/phase56/continues_from_log.py RUN_LOG [--scenes 3-7] > continues.txt

Port C (the log's tenth column): coin is bit 0x04, Start bit 0x10, both active low. The game's own first coin and
Start (attract and title, scenes below 3) and the presses after the last stage (scene 8: the ending, name entry)
are left out by --scenes. Checked against run 4's hand-made file (research/phase56/STATUS.md): the same eight lines.
"""
import argparse

COIN, START = 0x04, 0x10


def presses(path):
    rows = []
    for line in open(path):
        if line.startswith("#"):
            continue
        w = line.split()
        if len(w) < 13:
            continue
        rows.append((int(w[0]), int(w[1]), int(w[2]), int(w[9], 16)))
    first = {}
    for f, scene, tick, _ in rows:
        first.setdefault((scene, tick), f)
    out = []
    for bit, name in ((COIN, "coin"), (START, "start")):
        i = 0
        while i < len(rows):
            if not rows[i][3] & bit and (i == 0 or rows[i - 1][3] & bit):
                j = i
                while j < len(rows) and not rows[j][3] & bit:
                    j += 1
                f, scene, tick, _ = rows[i]
                out.append((f, scene, tick, name, f - first[(scene, tick)], j - i))
                i = j
            else:
                i += 1
    return sorted(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log")
    ap.add_argument("--scenes", default="3-7", help="first-last scene kept (default 3-7)")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.scenes.split("-"))
    for _, scene, tick, name, off, length in presses(a.log):
        if lo <= scene <= hi:
            print(scene, tick, name, off, length)


if __name__ == "__main__":
    main()
