#!/usr/bin/env python3
"""Export a whole Arcade run, stage by stage, from savestates of one playback on a ring-trace disc.

    python3 research/phase55/run_export.py OUT STATE.p2s [STATE.p2s ...] [--recorded-version N]

The trace disc is research/phase53/build_trace_disc.py with --define RPL_XTRACE_RING (and --define SLOWDOWN_TRACE
for the slowdown comparison), no --sync-stage. RPL_XTRACE_RING keeps the per-update rows (RPL_XTRACE_LOADER, 48
bytes at 0x01900000) as a ring of 21,000: update u at u % 21000, its marker u + 1. SLOWDOWN_TRACE's predictions are a
ring too (the count keeps counting). The stage entries (stages 2-6, slot stage - 2 at 0x01A80000) stay. Play the
replay with tools/replay_check.py --keep (a savestate every --poll seconds, under 21,000 updates apart) and pass all
the savestates, the last one after the playback ended.

Writes:
  OUT/run/ps2.txt, inputs.json, inputs.txt, gates.tsv   the whole run (tools/arcade_trace_ps2.py's format)
  OUT/run/slowdown.txt                                  every SLOWDOWN ARCADE prediction: scene tick hold cost_us
  OUT/run/pools.txt                                     RPL_XTRACE_POOLS's pool fingerprints (tools/pool_state.py)
  OUT/stage1/                                           Stage 1: ps2.txt, gates.tsv, inputs (from update 0)
  OUT/stageN/ (N = 2..6)                                research/phase53/export_stage.py's fixture for the stage
"""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools"), str(ROOT / "research/phase53")]
from p2s_tools import load_ee  # noqa: E402
from replay_inputs import HELD, decode, export_one  # noqa: E402
import export_stage  # noqa: E402

TRACE, RING, ROW = 0x01900000, 21000, struct.Struct("<12I")
REPLAY = 0x01D00000
SLOW, SLOW_SIG = 0x01C80000, 0x31544453
SLOW_ROWS = (0x01CEFE00 - SLOW - 16) // 8
ENTRY = 0x01A80000
POOLS, POOLS_RING, POOLS_ROW = 0x01A00000, 8192, struct.Struct("<16I")  # rpl.c RPL_XTRACE_POOLS


def row_text(n, r):
    seed, st, xy, score, en, bu, types, rank, cursor, scroll, wait, _ = r
    signed = scroll if scroll < 0x80000000 else scroll - 0x100000000
    return (f"{n} {seed:08x} {st >> 24} {st & 0xffffff} {xy >> 16} {xy & 0xffff} "
            f"{score} {en} {bu} {types} {rank:x} {cursor:08x} {signed >> 16} {scroll:08x} {wait}\n")


def main() -> int:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    args = sys.argv[1:]
    recorded = None
    if "--recorded-version" in args:  # a disc built with RPL_TEST_FORMAT_STAGE rewrites the version in RAM
        i = args.index("--recorded-version")
        recorded = int(args[i + 1])
        del args[i:i + 2]
    out = Path(args[0])
    rows, slow, pools, last = {}, {}, {}, None
    for path in args[1:]:
        ram = load_ee(Path(path))
        last = ram
        for i in range(RING):
            r = ROW.unpack_from(ram, TRACE + i * ROW.size)
            u = r[11] - 1
            if r[11] and u % RING == i:
                rows[u] = r
        for i in range(POOLS_RING):
            r = POOLS_ROW.unpack_from(ram, POOLS + i * POOLS_ROW.size)
            u = r[12] - 1
            if r[12] and u % POOLS_RING == i and u in rows:  # rows: a disc without the pool trace has no marker here
                pools[u] = r
        n, sig = struct.unpack_from("<2I", ram, SLOW)
        if sig == SLOW_SIG:
            for k in range(max(0, n - SLOW_ROWS), n):
                slow[k] = struct.unpack_from("<2I", ram, SLOW + 16 + 8 * (k % SLOW_ROWS))
    ram = last
    header, length, updates, mode = struct.unpack_from("<4I", ram, REPLAY + 12)
    data = bytearray(ram[REPLAY:REPLAY + header + length])
    if recorded is not None:
        struct.pack_into("<I", data, 8, recorded)
    data = bytes(data)
    missing = [u for u in range(updates) if u not in rows]
    print(f"{updates} updates recorded, {len(rows)} rows ({len(missing)} missing"
          + (f", first {missing[0]}" if missing else "") + f"), {len(slow)} slowdown predictions"
          + (f" (indices {min(slow)}..{max(slow)} of {max(slow) + 1})" if slow else ""))
    run = out / "run"
    run.mkdir(parents=True, exist_ok=True)
    full = [u for u in range(updates) if u in rows]
    (run / "ps2.txt").write_text("".join(row_text(u, rows[u]) for u in full))
    if export_one("inputs", data, run) is None:
        sys.exit("replay checksum did not match")
    gates = []
    decode(data, loader_gates=gates)
    with (run / "gates.tsv").open("w") as f:
        f.write("update\tkind\targ\tready\n")
        for g in gates:
            f.write("\t".join(map(str, g)) + "\n")
    if pools:
        lost = sum(1 for u in full if u not in pools)
        print(f"pool fingerprints for {len(pools)} updates" + (f" ({lost} missing: poll more often)" if lost else ""))
        (run / "pools.txt").write_text("".join(
            f"{u} " + " ".join(f"{pools[u][2 * i]} {pools[u][2 * i + 1]:08x}" for i in range(6))
            + f" {pools[u][13]} {pools[u][14]:08x}\n"  # shotsc (words 13, 14; 0 0 on a disc from before it)
            for u in sorted(pools)))
    if slow:
        if len(slow) != max(slow) + 1:
            print(f"warning: slowdown predictions missing ({max(slow) + 1 - len(slow)}): poll more often")
        (run / "slowdown.txt").write_text("".join(
            f"{w0 >> 24} {w0 & 0xFFFFFF} {w1 >> 31} {w1 & 0x7FFFFFFF}\n" for k, (w0, w1) in sorted(slow.items())))

    # stage boundaries from the rows' scene
    first = {}
    for u in full:
        first.setdefault(rows[u][1] >> 24, u)
    print("first update per scene:", {s: first[s] for s in sorted(first)})
    s1 = out / "stage1"
    s1.mkdir(parents=True, exist_ok=True)
    end1 = first.get(3, updates)
    (s1 / "ps2.txt").write_text("".join(row_text(u, rows[u]) for u in range(end1) if u in rows))
    export_one("inputs", data, s1)
    (s1 / "gates.tsv").write_text((run / "gates.tsv").read_text())
    fields, _, _ = decode(data)
    with (s1 / "taps.tsv").open("w") as f:  # as export_stage.py's: presses between two updates, for MAME's TAPS
        f.write("update\tside\tbits\ttick\n")
        for u in range(1, end1):
            for p in range(2):
                bits = fields[u][HELD[p] + 1] & fields[u - 1][HELD[p]] & 0xFF
                if bits and u in rows:
                    f.write(f"{u}\t{p}\t{bits}\t{rows[u][1] & 0xFFFFFF}\n")
    for stage in range(2, 7):
        scene = stage + 1
        magic, upd = struct.unpack_from("<2I", ram, ENTRY + (stage - 2) * 0x800)
        if magic != 0x45535431:
            print(f"Stage {stage}: no entry")
            continue
        end = first.get(scene + 1, updates)
        count = end - upd
        while count > 0 and upd + count - 1 not in rows:
            count -= 1
        try:
            export_stage.export_stage(None, stage, count, out / f"stage{stage}", recorded, ram=ram,
                                      row_at=lambda u: rows.get(u), slot=stage - 2)
        except ValueError as exc:
            print(f"Stage {stage}: {exc}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
