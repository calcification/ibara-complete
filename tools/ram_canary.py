#!/usr/bin/env python3
"""Report which RAM_CANARY marks a PCSX2 savestate shows overwritten (address-keyed pattern 0x5A17C0DE ^ address)."""
import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from p2s_tools import load_ee  # noqa: E402

RANGES = [(0x01740000, 0x01D00000), (0x01D80000, 0x01E80000), (0x01EA0000, 0x01F00000)]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("states", type=Path, nargs="+")
    ap.add_argument("--block", type=lambda v: int(v, 0), default=0x1000)
    args = ap.parse_args()
    for path in args.states:
        ram = load_ee(path)
        print(path.name)
        for lo, hi in RANGES:
            hit = []
            for a in range(lo, hi, args.block):
                words = struct.unpack_from(f"<{args.block // 4}I", ram, a)
                if any(w != (0x5A17C0DE ^ (a + 4 * i)) for i, w in enumerate(words)):
                    hit.append(a)
            if not hit:
                print(f"  {lo:08X}-{hi:08X}: untouched")
                continue
            runs, start, prev = [], hit[0], hit[0]
            for a in hit[1:] + [None]:
                if a != (prev + args.block if prev is not None else None):
                    runs.append((start, prev + args.block))
                    start = a
                prev = a
            print(f"  {lo:08X}-{hi:08X}: written " + ", ".join(f"{s:08X}-{e:08X}" for s, e in runs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
