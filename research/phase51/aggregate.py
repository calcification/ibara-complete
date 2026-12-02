#!/usr/bin/env python3
"""Per-update CPU time by function from a sampled probe log (research/phase51).

    python3 research/phase51/aggregate.py probe.txt entries.pkl out.csv [--period 512]

For every update (frame interrupt before its setup write to its draw list published) the PC samples (IBARA_PROBE_SAMPLE)
are assigned to the function containing them (entries.pkl: sorted function entry addresses from the ROM) and written
as milliseconds: tick, busy_ms, then one column per function averaging at least --min-ms per update (0.0005: a
routine busy only in a short stretch of a long run must not be dropped). The idle wait
(0x0C04A098) is left out of busy_ms.
"""
import argparse
import bisect
import csv
import pickle
import sys
from collections import defaultdict

CLOCK = 102_400_000
PUBLISHED = 0x19671010
IDLE = 0x0C04A098


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("probe")
    ap.add_argument("entries")
    ap.add_argument("out")
    ap.add_argument("--period", type=int, default=512)
    ap.add_argument("--min-ms", type=float, default=0.0005, help="drop functions averaging less (ms per update)")
    args = ap.parse_args()
    entries = pickle.load(open(args.entries, "rb"))
    ms = args.period * 1000.0 / CLOCK
    ups, cur, tick, cache = [], None, None, {}
    with open(args.probe) as f:
        for line in f:
            if line[0] == "S":
                if cur is not None:
                    pc = int(line.split()[2], 16)
                    fn = cache.get(pc)
                    if fn is None:
                        i = bisect.bisect_right(entries, pc) - 1
                        fn = cache[pc] = entries[i] if i >= 0 else 0
                    if fn != IDLE:
                        cur[fn] += 1
            elif line[0] == "E":
                _, name, _cyc, val = line.split()
                if name == "setup":
                    cur = defaultdict(int)
                elif name == "tick":
                    tick = int(val)
                elif name == "list" and int(val) == PUBLISHED and cur is not None:
                    cur["tick"] = tick
                    ups.append(cur)
                    cur = None
    total = defaultdict(int)
    for u in ups:
        for k, v in u.items():
            if k != "tick":
                total[k] += v
    cols = sorted(k for k, v in total.items() if v * ms / max(len(ups), 1) >= args.min_ms)
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tick", "busy_ms"] + [f"{c:08X}" for c in cols])
        for u in ups:
            busy = sum(v for k, v in u.items() if k != "tick") * ms
            w.writerow([u["tick"], f"{busy:.3f}"] + [f"{u.get(c, 0) * ms:.3f}" for c in cols])
    print(f"{len(ups)} updates, {len(cols)} functions")
    return 0


if __name__ == "__main__":
    sys.exit(main())
