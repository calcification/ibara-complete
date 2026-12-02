#!/usr/bin/env python3
"""Turn a MAME per-frame control log into the PCB input player's file (pcb_player/, docs/PCB_INPUT_PLAYER.md).

    python3 tools/pcb_inputs.py PADLOG.txt inputs.bin [--force]

PADLOG comes from tools/arcade_sync.lua with PADLOG=path (and INJECT=0): one line per frame from the coin on,
"frame p1 p2 coin", p1/p2 in the replay's bits (up 0x01, down 0x02, left 0x04, right 0x08, buttons 0x10/0x20/0x40,
Start 0x200). inputs.bin holds two bytes per frame, frame 0 first (the coin):

  byte 0: player 1   bit 0 up, 1 down, 2 left, 3 right, 4 button 1, 5 button 2, 6 button 3, 7 Start
  byte 1: bit 0 coin 1 (player 2 is not wired yet)

Refuses a log from a MAME run that wrote into the game (start state, loader barriers, rank copies): the board cannot
do that, so it would not play the same game. --force overrides (for wiring tests only).
"""
import argparse
import sys
from pathlib import Path


def convert(text: str, force: bool = False) -> bytes:
    lines = text.splitlines()
    if not lines or not lines[0].startswith("# ibara arcade_sync padlog"):
        raise SystemExit("not an arcade_sync PADLOG file")
    if "pure=1" not in lines[0] and not force:
        raise SystemExit("this MAME run wrote into the game (INJECT or a diagnostic was on): rerun with INJECT=0 and "
                         "no LOADER_GATES / MATCH_RESIDENCY / RANK_TRACE / TYPE13_LANE_TRACE, or use --force for a test")
    out = bytearray()
    expect = 0
    for line in lines:
        if not line or line.startswith("#"):
            continue
        frame, p1, _p2, coin = (int(x) for x in line.split())
        if frame != expect:
            raise SystemExit(f"frames out of order at {frame} (expected {expect})")
        expect += 1
        out.append((p1 & 0x7F) | (0x80 if p1 & 0x200 else 0))
        out.append(coin & 1)
    return bytes(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("padlog", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    data = convert(args.padlog.read_text(), args.force)
    args.out.write_bytes(data)
    frames = len(data) // 2
    print(f"{frames} frames ({frames / 60:.1f} s) -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
