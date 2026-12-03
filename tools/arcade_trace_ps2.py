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
LIMIT = 21000
COMBAT = 0x01A00000
COMBAT_START, COMBAT_ROWS, COMBAT_SLOTS = 600, 200, 32
COMBAT_HEADER = struct.Struct("<3I")
ENEMY = struct.Struct("<5I2iI")
BULLET = struct.Struct("<3I2i")
COMBAT_STRIDE = COMBAT_HEADER.size + COMBAT_SLOTS * (ENEMY.size + BULLET.size)
OPENING = 0x01A00000
RNG_CALLS = 0x01B00000
RNG_ROW = struct.Struct("<6I")


def combat_rows(ram, populations):
    for n in range(COMBAT_START, min(len(populations), COMBAT_START + COMBAT_ROWS)):
        offset = COMBAT + (n - COMBAT_START) * COMBAT_STRIDE
        marker, enemies, bullets = COMBAT_HEADER.unpack_from(ram, offset)
        if marker != n + 1:
            raise ValueError(f"missing RPL_XTRACE_COMBAT row {n}")
        if (enemies, bullets) != populations[n] or max(enemies, bullets) > COMBAT_SLOTS:
            raise ValueError(f"combat trace count mismatch at update {n}")
        first_enemy = offset + COMBAT_HEADER.size
        first_bullet = first_enemy + ENEMY.size * COMBAT_SLOTS
        for label, count, record, base in (("E", enemies, ENEMY, first_enemy), ("B", bullets, BULLET, first_bullet)):
            for i in range(count):
                fields = " ".join(map(str, record.unpack_from(ram, base + record.size * i)))
                yield f"{n} {label} {fields}\n"


def opening_rows(ram):
    count, = struct.unpack_from("<I", ram, OPENING)
    if not 0 < count <= 1024:
        raise ValueError("missing RANK_OPENING_TRACE rows")
    entry = False
    for n in range(count):
        tick, scene, rank, step, wait, cursor, flags, buttons, *fire = ROW.unpack_from(ram, OPENING + 4 + n * ROW.size)
        yield f"{tick} {scene} {rank:08x} {step} {wait} {cursor:08x} {flags:08x} {buttons:04x} {' '.join(map(str, fire))}\n"
        if scene == 2:
            entry = True
            break
    if not entry:
        raise ValueError("rank opening trace ended before Stage 1")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("state", type=Path, help="savestate after the recording has ended")
    parser.add_argument("out", type=Path)
    extra = parser.add_mutually_exclusive_group()
    extra.add_argument("--combat", action="store_true", help="export the extra RPL_XTRACE_COMBAT records")
    extra.add_argument("--opening", action="store_true", help="export the extra RANK_OPENING_TRACE records")
    parser.add_argument("--rng-calls", action="store_true", help="export the extra ARCADE_TRACE_RNG records")
    parser.add_argument("--partial", action="store_true",
                        help="a playback that stopped early (e.g. relabelled to a newer format): export to the first missing row")
    args = parser.parse_args()

    ram = load_ee(args.state)
    header, length, updates, mode = struct.unpack_from("<4I", ram, REPLAY + 12)
    size = header + length
    if mode != 0 or not 0 < updates or not 0 < length or size > REPLAY_LIMIT:
        parser.error("expected a finished Arcade replay")
    data = ram[REPLAY:REPLAY + size]
    trace, populations = [], []
    for n in range(min(updates, LIMIT)):
        seed, st, xy, score, en, bu, types, rank, cursor, scroll, wait, marker = ROW.unpack_from(ram, TRACE + n * ROW.size)
        if marker != n + 1:
            if args.partial and n:
                break
            parser.error(f"missing RPL_XTRACE_LOADER row {n}")
        signed_scroll = scroll if scroll < 0x80000000 else scroll - 0x100000000
        trace.append(f"{n} {seed:08x} {st >> 24} {st & 0xffffff} {xy >> 16} {xy & 0xffff} "
                     f"{score} {en} {bu} {types} {rank:x} {cursor:08x} {signed_scroll >> 16} {scroll:08x} {wait}\n")
        populations.append((en, bu))

    if args.combat:
        if len(populations) <= COMBAT_START:
            parser.error("recording ended before the combat window")
        try:
            detail = "".join(combat_rows(ram, populations))
        except ValueError as exc:
            parser.error(str(exc))
    if args.opening:
        try:
            opening = "".join(opening_rows(ram))
        except ValueError as exc:
            parser.error(str(exc))

    if args.rng_calls:
        count, = struct.unpack_from("<I", ram, RNG_CALLS)
        if not 0 < count < 2048:
            parser.error("missing or full ARCADE_TRACE_RNG buffer")
        rng = ["tick kind caller game_seed argument library_seed_low\n"]
        for i in range(count):
            tick, kind, caller, seed, arg, library = RNG_ROW.unpack_from(ram, RNG_CALLS + 4 + i * RNG_ROW.size)
            if not 1240 <= tick <= 1300 or kind > 2:
                parser.error(f"invalid ARCADE_TRACE_RNG row {i}")
            rng.append(f"{tick} {kind} {caller:08x} {seed:08x} {arg:08x} {library:08x}\n")

    args.out.mkdir(parents=True, exist_ok=True)
    if export_one("inputs", data, args.out) is None:
        parser.error("replay checksum did not match")
    gates = []
    decode(data, loader_gates=gates)
    (args.out / "ps2.txt").write_text("".join(trace))
    if args.combat:
        (args.out / "combat.txt").write_text(detail)
    if args.opening:
        (args.out / "opening.txt").write_text(opening)
    if args.rng_calls:
        (args.out / "rng-calls.txt").write_text("".join(rng))
    with (args.out / "gates.tsv").open("w") as out:
        out.write("update\tkind\targ\tready\n")
        for gate in gates:
            out.write("\t".join(map(str, gate)) + "\n")


if __name__ == "__main__":
    main()
