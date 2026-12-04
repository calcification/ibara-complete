#!/usr/bin/env python3
"""List the stretches where a PS2 trace and a MAME trace differ, per field group, and where they match again.

    python3 research/phase55/sync_spans.py PS2.txt ARCADE.txt [--fields seed,x,y,score,enemies,bullets,types,rank]

Both files have one row per update: update seed scene tick x y score enemies bullets types rank ... (tools/arcade_sync.py
and research/phase53/compare_stage.py inputs). Ticks are not compared (the openings differ in length). A stretch is
a run of differing updates; a game that stays apart prints one stretch to the end.
"""
import argparse

COL = {"seed": 1, "x": 4, "y": 5, "score": 6, "enemies": 7, "bullets": 8, "types": 9, "rank": 10}


def load(path):
    rows = {}
    for line in open(path):
        w = line.split()
        if len(w) < 11:
            continue
        n = int(w[0])
        if n in rows:
            break
        rows[n] = w
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ps2")
    ap.add_argument("arcade")
    ap.add_argument("--fields", default=",".join(COL))
    ap.add_argument("--show", type=int, default=30)
    a = ap.parse_args()
    p, r = load(a.ps2), load(a.arcade)
    common = sorted(set(p) & set(r))
    fields = a.fields.split(",")
    print(f"{len(common)} common updates ({common[0]}..{common[-1]}); PS2 {len(p)}, arcade {len(r)}")
    spans, cur = [], None
    for n in common:
        bad = [f for f in fields if p[n][COL[f]] != r[n][COL[f]]]
        if bad:
            if cur and n == cur[1] + 1:
                cur[1] = n
                cur[2].update(bad)
            else:
                cur = [n, n, set(bad)]
                spans.append(cur)
    total = sum(b - a_ + 1 for a_, b, _ in spans)
    print(f"{len(spans)} stretches, {total} differing updates")
    for s, e, f in spans[: a.show]:
        print(f"  {s:6d}..{e:6d} ({e - s + 1:5d})  {','.join(x for x in COL if x in f)}")
    if spans and spans[-1][1] == common[-1]:
        print(f"apart from {spans[-1][0]} to the end")


if __name__ == "__main__":
    main()
