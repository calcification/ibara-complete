#!/usr/bin/env python3
"""Per-update CPU cost of the original Ibara from the MAME probe log (research/phase51).

    python3 research/phase51/probe_costs.py probe.txt costs.csv [--from-tick N --count M]

probe.txt comes from the patched CV1000 driver (IBARA_PROBE=path, unfiltered events): "E name cycles value" lines
for irq (0x0C392964), setup (0x0C27DC4C), update (0x0C392E04), list (0x0C283C94; 0x19671010 = published),
submit (0x18000004) and tick (0x0C21F880), cycles at 102.4 MHz. Each update starts at the frame interrupt before
its setup write; it ends when its draw list is published. Output per update:

  tick, start_cycle, sim_ms (interrupt -> update done), build_ms (update done -> list published),
  total_ms (interrupt -> list published), refreshes (frame interrupts until the next update's interrupt)
"""
import argparse
import csv
import sys

CLOCK = 102_400_000
PUBLISHED = 0x19671010


def ms(c):
    return c * 1000.0 / CLOCK


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("probe")
    ap.add_argument("out")
    ap.add_argument("--from-tick", type=int, default=0)
    ap.add_argument("--count", type=int, default=10 ** 9)
    args = ap.parse_args()
    ev = []
    for line in open(args.probe):
        if line.startswith("E "):
            _, name, cyc, val = line.split()
            ev.append((name, int(cyc), int(val)))
    irqs = [c for n, c, v in ev if n == "irq"]
    import bisect
    rows = []
    pending = None  # (start irq cycle, setup cycle)
    sim_end = None
    for name, cyc, val in ev:
        if name == "setup":
            k = bisect.bisect_right(irqs, cyc) - 1
            pending = irqs[k] if k >= 0 else None
            sim_end = None
        elif name == "update" and pending is not None:
            sim_end = cyc
        elif name == "tick" and pending is not None:
            tick = val
        elif name == "list" and val == PUBLISHED and pending is not None and sim_end is not None:
            rows.append(dict(tick=tick, start=pending, sim=ms(sim_end - pending), build=ms(cyc - sim_end),
                             total=ms(cyc - pending)))
            pending = None
    for i, r in enumerate(rows):
        nxt = rows[i + 1]["start"] if i + 1 < len(rows) else None
        r["refreshes"] = (bisect.bisect_left(irqs, nxt) - bisect.bisect_left(irqs, r["start"])) if nxt else ""
    rows = [r for r in rows if r["tick"] >= args.from_tick][: args.count]
    with open(args.out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["tick", "start_cycle", "sim_ms", "build_ms", "total_ms", "refreshes"])
        for r in rows:
            w.writerow([r["tick"], r["start"], f"{r['sim']:.4f}", f"{r['build']:.4f}", f"{r['total']:.4f}", r["refreshes"]])
    held = [r for r in rows if r["refreshes"] not in ("", 1)]
    print(f"{len(rows)} updates, {sum((r['refreshes'] or 1) - 1 for r in rows)} held refreshes")
    if rows:
        one = [r["total"] for r in rows if r["refreshes"] == 1]
        two = [r["total"] for r in rows if r["refreshes"] == 2]
        if one:
            print(f"  1 refresh: total {min(one):.3f} .. {max(one):.3f} ms ({len(one)})")
        if two:
            print(f"  2 refreshes: total {min(two):.3f} .. {max(two):.3f} ms ({len(two)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
