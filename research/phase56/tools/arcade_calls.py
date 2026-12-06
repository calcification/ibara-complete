#!/usr/bin/env python3
"""Find the arcade's calls of a routine through a literal (mov.l @(disp,pc),Rn holding its address), with the small
constants loaded into r4 near each: the way to find the arcade's twin of a PS2 call site.

    python3 research/phase56/tools/arcade_calls.py IBARA_ROM [TARGET] [--r4 N]
    e.g. arcade_calls.py ibara.zip 0c050d70 --r4 15     (rand_n(15) calls; 0x0C050D70 is rand_n)

Each line: the literal load's address and the r4 constants (mov #imm,r4, and mov.w literals as ('w', value)) within
13 instructions before it and 5 after."""
import argparse

from arcade_program import BASE, load


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("rom")
    ap.add_argument("target", nargs="?", default="0c050d70")
    ap.add_argument("--r4", type=int, help="only calls with this r4 constant nearby")
    a = ap.parse_args()
    rom, target = load(a.rom), int(a.target, 16)
    w = lambda x: int.from_bytes(rom[x - BASE:x - BASE + 2], "big")  # noqa: E731
    lw = lambda x: int.from_bytes(rom[x - BASE:x - BASE + 4], "big")  # noqa: E731
    for pc in range(BASE, BASE + len(rom) - 2, 2):
        x = w(pc)
        if x >> 12 != 0xD:
            continue
        ea = ((pc + 4) & ~3) + (x & 0xFF) * 4
        if ea - BASE > len(rom) - 4 or lw(ea) != target:
            continue
        imms = []
        for k in list(range(-13, 0)) + list(range(0, 6)):
            y = w(pc + 2 * k)
            if y >> 8 == 0xE4:
                imms.append(y & 0xFF)
            elif k < 0 and y >> 12 == 0x9 and (y >> 8) & 0xF == 4:
                imms.append(("w", w(pc + 2 * k + 4 + (y & 0xFF) * 2)))
        if a.r4 is None or a.r4 in imms:
            print(f"{pc:08x} {imms}")


if __name__ == "__main__":
    main()
