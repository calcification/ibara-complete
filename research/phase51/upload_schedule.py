#!/usr/bin/env python3
"""The arcade's graphics uploads per stage, as a schedule the PS2 can replay (research/phase51, step 3).

    python3 research/phase51/upload_schedule.py LONG_ARC LONG_AREA STAGE6_AREA OUT.json [--gated ARC AREA] [--header OUT.h]

The arcade streams each stage's graphics into the blitter list (loader 0x0C04FE40, upload command 2): 131,904 bytes
every 7 updates from the stage's start, and 8-update bursts of 16,496 bytes later in the stage. A blitter list is
6 bytes plus 20 per draw command; the rest of list_bytes is upload data. The schedule follows the stage clock, not the
play: Stage 1 is identical update for update in three different replays. The PS2 streams from disc instead, so the
hook adds the arcade's upload work back from this table.

LONG_ARC / LONG_AREA: arcade_sync.lua OUT and features2.lua AREA of a whole-game run (stages are scene 2.. in OUT
column 3; offsets count from the scene's first update). STAGE6_AREA: the AREA log of research/phase22/cv1000_stage6.lua
(Garden from the game start); its stage stream starts after the game-start stream (ticks 8..365), so it is shifted to
start 7 updates into the stage as the other stages' streams do.

--gated ARC AREA: a run made with the PS2's loader gates (tools/arcade_sync.lua LOADER_GATES: the arcade waits where the
PS2 loads), which puts the arcade's uploads on the PS2's timeline. Its 131,904-byte stream is the same as the long
run's, but the bursts move: Stage 1's 16-update burst comes at 602 instead of 259 (after the stream, not inside it), and
the 8-update bursts ~245 updates later. The gated run replaces the long run in every scene it covers, up to its last
update; the long run's later uploads follow, shifted by the gap between the two runs' last 8-update bursts.
"""
import argparse
import csv
import json

STAGE6_SHIFT = 365  # fixture tick of Garden's stream start (372) minus 7
# Stage 1's opening run (the 131,904-byte uploads of the game start): features2.lua's logic tick runs 4 behind the
# update there (its cost spike comes 3 updates after the logged tick, not 1 before as everywhere else), in every run
GAME_START_LAG = 4


def uploads(area):
    out = {}
    for r in csv.DictReader(open(area)):
        if int(r["draws"] or 0) > 0:
            t = int(r["logic"])
            u = int(r["list_bytes"]) - 6 - 20 * int(r["draws"])
            if u > 48:  # small commands (palette, 8-48 bytes) cost nothing measurable
                out[t] = u
    return out


def stage_uploads(arc, area, last=False):
    """{scene: [(offset from the scene's first update, bytes)]} (and each scene's last offset)"""
    first, stage_of, end = {}, {}, {}
    for line in open(arc):
        f = line.split()
        scene, tick = int(f[2]), int(f[3])
        if scene >= 2:
            first.setdefault(scene, tick)
            stage_of[tick] = scene
            end[scene] = tick - first[scene]
    sched = {}
    for t, u in sorted(uploads(area).items()):
        s = stage_of.get(t)
        if s is not None and t - first[s] >= 0:
            lag = GAME_START_LAG if s == 2 and u == 131904 else 0
            sched.setdefault(s, []).append((t - first[s] + lag, u))
    return (sched, end) if last else sched


def runs(events):
    """(offset, bytes) sorted -> [offset, period, count, bytes] runs of equal size at a fixed period"""
    out = []
    for t, u in events:
        if out:
            s, p, n, b = out[-1]
            last = s + p * (n - 1)
            if b == u and t > last and (n == 1 or t - last == p) and t - last <= 8:
                out[-1] = [s, t - last if n == 1 else p, n + 1, b]
                continue
        out.append([t, 1, 1, u])
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("long_arc")
    ap.add_argument("long_area")
    ap.add_argument("stage6_area")
    ap.add_argument("out")
    ap.add_argument("--gated", nargs=2, metavar=("ARC", "AREA"))
    ap.add_argument("--header")
    args = ap.parse_args()
    sched = stage_uploads(args.long_arc, args.long_area)
    if args.gated:
        g, last = stage_uploads(*args.gated, last=True)
        for s, ev in g.items():
            old = sched.get(s, [])
            burst = lambda e: [o for o, u in e if u < 20000 and (o - 1, u) not in e]  # starts of the small bursts
            gb, ob = [o for o in burst(ev) if o <= last[s]], burst(old)
            shift = gb[-1] - ob[len(gb) - 1] if gb and len(ob) >= len(gb) else 0
            sched[s] = ev + [(o + shift, u) for o, u in old if o + shift > last[s]]
    sched[7] = [(t - STAGE6_SHIFT, u) for t, u in sorted(uploads(args.stage6_area).items()) if t > 365]
    table = {str(s): runs(v) for s, v in sorted(sched.items())}
    json.dump(table, open(args.out, "w"), indent=1)
    for s, rr in table.items():
        print(f"scene {s}: {len(rr)} runs, {sum(r[2] for r in rr)} uploads, {sum(r[2] * r[3] for r in rr)} bytes")
    if args.header:
        lines = ["/* Generated by research/phase51/upload_schedule.py: the arcade's graphics uploads per stage. */",
                 "/* {scene, first update after the scene starts, period, count, bytes per upload} */",
                 "static const struct upload_run upload_runs[] = {"]
        for s, rr in table.items():
            for o, p, n, b in rr:
                lines.append(f"\t{{{s}, {o}, {p}, {n}, {b}}},")
        lines.append("};")
        open(args.header, "w").write("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
