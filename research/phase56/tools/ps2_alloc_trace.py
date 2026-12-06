#!/usr/bin/env python3
"""Read the test-only effect-allocation trace (ps2/hooks/rng_arcade.c trace_alloc, a disc built with
RNG_ARCADE_TRACE=<tick>u) from a PCSX2 savestate taken after that tick.

    python3 research/phase56/tools/ps2_alloc_trace.py STATE.p2s TICK

Each line: allocator (A<which>), tick, its return address, count, ok, first slot, and the first two return addresses
above it on the stack that follow a jal (the callers: the spawner's caller and the one above)."""
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))
from p2s_tools import load_ee  # noqa: E402


def main():
    ram, tick = load_ee(Path(sys.argv[1])), int(sys.argv[2])
    n = struct.unpack_from("<I", ram, 0x01AD0000)[0]
    for i in range(n):
        t, ra, w, f, c1, c2, _, _ = struct.unpack_from("<8I", ram, 0x01AD0010 + 32 * i)
        if t == tick:
            print(f"A{w >> 16} {t} ra {ra:08x} n {w & 0xFFFF} ok {f >> 31} first {f & 0xFFFF} up {c1:x} {c2:x}")


if __name__ == "__main__":
    main()
