#!/usr/bin/env python3
"""Export an Arcade run from a local savestate made with RPL_XTRACE_LOADER."""
import argparse
import struct
import sys
from pathlib import Path

from replay_inputs import decode, export_one

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from p2s_tools import load_ee  # noqa: E402

TRACE = 0x01900000
REPLAY = 0x01D00000
REPLAY_LIMIT = 0x180000
ROW = struct.Struct("<12I")
LIMIT = 13000


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path, help="savestate after the recording has ended")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()

    ram = load_ee(args.state)
    header, length, updates, mode = struct.unpack_from("<4I", ram, REPLAY + 12)
    size = header + length
    if mode != 0 or not 0 < updates or not 0 < length or size > REPLAY_LIMIT:
        parser.error("expected a finished Arcade replay")
    data = ram[REPLAY:REPLAY + size]
    trace = []
    for n in range(min(updates, LIMIT)):
        seed, st, xy, score, en, bu, types, rank, cursor, scroll, wait, marker = ROW.unpack_from(ram, TRACE + n * ROW.size)
        if marker != n + 1:
            parser.error(f"missing RPL_XTRACE_LOADER row {n}")
        signed_scroll = scroll if scroll < 0x80000000 else scroll - 0x100000000
        trace.append(f"{n} {seed:08x} {st >> 24} {st & 0xffffff} {xy >> 16} {xy & 0xffff} "
                     f"{score} {en} {bu} {types} {rank:x} {cursor:08x} {signed_scroll >> 16} {scroll:08x} {wait}\n")

    args.out.mkdir(parents=True, exist_ok=True)
    if export_one("inputs", data, args.out) is None:
        parser.error("replay checksum did not match")
    gates = []
    decode(data, loader_gates=gates)
    (args.out / "ps2.txt").write_text("".join(trace))
    with (args.out / "gates.tsv").open("w") as out:
        out.write("update\tkind\targ\tready\n")
        for gate in gates:
            out.write("\t".join(map(str, gate)) + "\n")


if __name__ == "__main__":
    main()
