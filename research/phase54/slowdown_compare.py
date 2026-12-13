#!/usr/bin/env python3
"""Compare SLOWDOWN ARCADE's holds on the PS2 with the original arcade's in MAME, update by update, on a lockstep run.

    python3 research/phase54/slowdown_compare.py PS2_ROWS PS2_STATE ARC_ROWS ARC_COSTS [--csv OUT] [--gap 10] [--show 20]

PS2_ROWS   ps2.txt of the lockstep export (tools/arcade_trace_ps2.py or research/phase53/export_stage.py): one row per
           update, column 3 the scene, column 4 the gameplay tick.
PS2_STATE  a PCSX2 savestate of the playback on a trace disc built with --define SLOWDOWN_TRACE: SLOWDOWN ARCADE's
           prediction for every update (ps2/hooks/arcade_slowdown.c, 0x01C80000); or research/phase55/run_export.py's
           run/slowdown.txt (a whole run from a ring-trace disc).
ARC_ROWS   the MAME rows of the same run under the recompiler (tools/arcade_sync.lua's OUT; column 4 the gameplay
           tick), made with the probed MAME (research/phase51/mame_cv1k_probe.patch + research/phase54) and
           IBARA_DRC_VERIFY=1, so the run is the lockstep game.
ARC_COSTS  research/phase51/probe_costs.py's CSV of that run's probe log: each update's measured cost and refreshes.

Each side's per-update record is joined to its rows by (scene,) tick, walking both lists from the end (the probe log
starts with the attract, whose ticks repeat the game's). Update u's prediction and the arcade's measurement are of the
same update: a hold is the refresh after it. Rows where either side has no record (the opening's loader holds, where
the PS2 model does not run) are left out of the scores and counted.

Reports: the first differing holds, per-update agreement, held refreshes on each side, hold events (runs of holds no
more than --gap updates apart; an event matches when it overlaps one on the other side), held refreshes per 60
updates (mean difference), and the cost error (PS2 prediction - arcade measurement), per scene and overall.
"""
import argparse
import csv
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from p2s_tools import load_ee  # noqa: E402

TRACE = 0x01C80000
SIGNATURE = 0x31544453  # SDT1


def read_rows(path, scene_col):
    rows = []
    for line in open(path):
        w = line.split()
        if len(w) < 5:
            continue
        u = int(w[0])
        if rows and u <= rows[-1][0]:  # the arcade log runs on after the replay ends
            break
        rows.append((u, int(w[2]) if scene_col else None, int(w[3])))
    return rows


def second_loop(out):
    """SLOWDOWN ARCADE records Extended's second loop (scenes 8-13) as Stages 1-6 (scenes 2-7, format 1020's
    ps2/hooks/arcade_scene.h); the rows keep the game's own scene. Once the predictions go back from scene 7 to a
    lower scene, number them as the rows do (+6)."""
    loop, last = 0, 0
    for i, ((scene, tick), hold, cost) in enumerate(out):
        if not loop and last == 7 and 2 <= scene < 7:
            loop = 6
        last = scene
        if loop and 2 <= scene <= 7:
            out[i] = ((scene + loop, tick), hold, cost)
    return out


def ps2_predictions(state):
    return second_loop(_ps2_predictions(state))


def _ps2_predictions(state):
    if str(state).endswith(".txt"):  # research/phase55/run_export.py's slowdown.txt: scene tick hold cost_us
        out = []
        for line in open(state):
            scene, tick, hold, cost = map(int, line.split())
            out.append(((scene, tick), hold, cost / 1000.0))
        return out
    ram = load_ee(Path(state))
    n, sig = struct.unpack_from("<2I", ram, TRACE)
    if sig != SIGNATURE:
        sys.exit(f"{state}: no SLOWDOWN_TRACE rows (build the trace disc with --define SLOWDOWN_TRACE)")
    out = []
    for i in range(n):
        w0, w1 = struct.unpack_from("<2I", ram, TRACE + 16 + 8 * i)
        out.append(((w0 >> 24, w0 & 0xFFFFFF), w1 >> 31, (w1 & 0x7FFFFFFF) / 1000.0))
    return out


def arcade_measurements(path):
    out = []
    for r in csv.DictReader(open(path)):
        if r["refreshes"] == "":
            continue
        out.append(((None, int(r["tick"])), int(r["refreshes"]) > 1, float(r["total_ms"])))
    return out


def join(rows, records, key):
    """{update: (hold, cost)}, matching from the end; and how many records repeated a tick already taken."""
    got, j, repeats = {}, len(records) - 1, 0
    for u, scene, tick in reversed(rows):
        want = key(scene, tick)
        k = j
        while k >= 0 and records[k][0] != want:
            k -= 1
        if k < 0:  # no record for this update (the opening's loader holds, the run's last update): skip it
            continue
        j = k
        got[u] = records[j][1:]
        j -= 1
        while j >= 0 and records[j][0] == want:  # the same update evaluated again (a loader hold): keep the last
            repeats += 1
            j -= 1
    return got, repeats


def events(held, gap):
    out, start, last = [], None, None
    for u in held:
        if start is None or u - last > gap:
            if start is not None:
                out.append((start, last))
            start = u
        last = u
    if start is not None:
        out.append((start, last))
    return out


def overlaps(e, others):
    return any(a <= e[1] + 0 and e[0] <= b for a, b in others)


def summary(label, us, ps2, arc, gap):
    p_held = [u for u in us if ps2[u][0]]
    a_held = [u for u in us if arc[u][0]]
    agree = sum(ps2[u][0] == arc[u][0] for u in us)
    pe, ae = events(p_held, gap), events(a_held, gap)
    pm = sum(overlaps(e, ae) for e in pe)
    am = sum(overlaps(e, pe) for e in ae)
    buckets = {}
    for u in us:
        b = buckets.setdefault(u // 60, [0, 0])
        b[0] += ps2[u][0]
        b[1] += arc[u][0]
    per_sec = sum(abs(p - a) for p, a in buckets.values()) / max(1, len(buckets))
    err = [ps2[u][1] - arc[u][1] for u in us]
    mae = sum(abs(e) for e in err) / max(1, len(err))
    bias = sum(err) / max(1, len(err))
    print(f"{label:>8} {len(us):7d} {agree / max(1, len(us)) * 100:7.2f}% {len(p_held):6d} {len(a_held):6d} "
          f"{len(set(p_held) & set(a_held)):6d} {len(ae):5d} {am:5d} {len(pe):5d} {len(pe) - pm:5d} {per_sec:7.2f} "
          f"{mae:7.3f} {bias:+7.3f}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ps2_rows")
    ap.add_argument("ps2_state")
    ap.add_argument("arc_rows")
    ap.add_argument("arc_costs")
    ap.add_argument("--csv", help="write every update: u, scene, tick, PS2 hold and cost, arcade hold and cost")
    ap.add_argument("--gap", type=int, default=10, help="updates between holds of one event (default 10)")
    ap.add_argument("--show", type=int, default=20, help="differing holds to list (default 20)")
    args = ap.parse_args()

    prow = read_rows(args.ps2_rows, True)
    arow = read_rows(args.arc_rows, False)
    ps2, p_rep = join(prow, ps2_predictions(args.ps2_state), lambda s, t: (s, t))
    arc, _ = join(arow, arcade_measurements(args.arc_costs), lambda s, t: (None, t))
    scene = {u: s for u, s, _ in prow}
    tick = {u: t for u, _, t in prow}
    us = sorted(set(ps2) & set(arc))
    print(f"{len(prow)} PS2 rows, {len(arow)} arcade rows; compared {len(us)} updates "
          f"({us[0] if us else '-'}..{us[-1] if us else '-'}); no PS2 prediction {len(prow) - len(ps2)}, "
          f"no arcade measurement {len(arow) - len(arc)}; PS2 updates predicted again after a loader hold {p_rep}")
    if not us:
        return 1
    print(f"\n{'scene':>8} {'updates':>7} {'agree':>8} {'PS2':>6} {'arcade':>6} {'both':>6} "
          f"{'a.ev':>5} {'match':>5} {'p.ev':>5} {'extra':>5} {'per60':>7} {'cost':>7} {'bias':>7}")
    for s in sorted({scene[u] for u in us}):
        summary(str(s), [u for u in us if scene[u] == s], ps2, arc, args.gap)
    summary("all", us, ps2, arc, args.gap)
    print("  agree: updates where both hold or both do not; PS2 / arcade / both: held refreshes; a.ev / match: arcade"
          f" hold events (gap {args.gap}) and how many a PS2 event overlaps; p.ev / extra: PS2 events and those no arcade"
          " event overlaps; per60: mean |PS2 - arcade| held refreshes per 60 updates; cost / bias: mean |error| and mean"
          " error of the PS2 prediction (ms)")

    diff = [u for u in us if ps2[u][0] != arc[u][0]]
    if diff:
        print(f"\nfirst differing holds ({len(diff)} in all): update scene tick  PS2 hold cost  |  arcade hold cost")
        for u in diff[: args.show]:
            print(f"  {u:6d} {scene[u]} {tick[u]:6d}   {int(ps2[u][0])} {ps2[u][1]:7.3f}  |  {int(arc[u][0])} {arc[u][1]:7.3f}")
    if args.csv:
        with open(args.csv, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["update", "scene", "tick", "ps2_hold", "ps2_ms", "arcade_hold", "arcade_ms"])
            for u in us:
                w.writerow([u, scene[u], tick[u], int(ps2[u][0]), f"{ps2[u][1]:.3f}", int(arc[u][0]), f"{arc[u][1]:.3f}"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
