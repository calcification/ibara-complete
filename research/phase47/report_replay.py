#!/usr/bin/env python3
"""Compare the release recorder's optional RPL_TRACE checkpoints."""
import argparse
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from p2s_tools import load_ee

HEADERS = (0x01D00000, 0x01700000)
HEADER_SIZES = {2: 1408, 3: 1416, 4: 2396, 5: 2408, 6: 2412, 7: 2412, 8: 2412}
RECORD = 0x01EA0000
PLAYBACK = 0x01EB0000
CHECKPOINT = struct.Struct("<4I")


def checkpoints(memory, base, count):
    return [CHECKPOINT.unpack_from(memory, base + i * CHECKPOINT.size) for i in range(count)]


def scene_changes(samples):
    changes = []
    for update, _, _, tick in samples:
        scene = tick >> 24
        if not changes or changes[-1]["scene"] != scene:
            changes.append(dict(update=update, scene=scene))
    return changes


def replay(memory):
    for base in HEADERS:
        magic, checksum, version, head_size, size, updates = struct.unpack_from("<6I", memory, base)
        if magic == 0x42464249 and updates and HEADER_SIZES.get(version) == head_size and size:
            return version, checksum, updates, memory[base:base + head_size + size]
    raise ValueError("expected a complete format 2–7 replay")


def compare(record, playback, symbols, interval=30, pool_hashes=False):
    version, checksum, updates, recorded_file = replay(record)
    if replay(playback)[3] != recorded_file:
        raise ValueError("recording and playback contain different replay files")
    played, end_flags, errors = struct.unpack_from("<3I", playback, symbols["rpl_stat"])
    if played != updates:
        raise ValueError(f"incomplete playback ({played} of {updates} updates)")
    count = min((updates + interval - 1) // interval, 1000 if version < 4 else 4000)
    before = checkpoints(record, RECORD, count)
    after = checkpoints(playback, PLAYBACK, count)
    if any(x[0] != i * interval or y[0] != i * interval for i, (x, y) in enumerate(zip(before, after))):
        raise ValueError("expected complete RPL_TRACE checkpoints")
    mismatches = [(x, y) for x, y in zip(before, after) if x != y]
    first = mismatches[0] if mismatches else None
    first_pool_difference = None
    if pool_hashes:
        for i in range(min(updates, 1600)):
            start = 32 * i
            if record[0x01650000 + start:0x01650020 + start] != playback[0x01660000 + start:0x01660020 + start]:
                first_pool_difference = i
                break
    return dict(format=version, updates=updates, checksum=f"{checksum:08x}",
                target_cursor=struct.unpack_from("<I", recorded_file, 1408)[0] if version >= 3 else None,
                first_pool_difference=first_pool_difference,
                compared=count, mismatches=len(mismatches), first_checkpoint=first,
                record_scenes=scene_changes(before), playback_scenes=scene_changes(after),
                end_mismatch=[name for i, name in enumerate(("score", "rng", "scene_tick", "p2_score")) if end_flags & 1 << i],
                stream_errors=errors)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("record", type=Path)
    parser.add_argument("playback", type=Path)
    parser.add_argument("symbols", type=Path)
    parser.add_argument("--interval", type=int, default=30, help="RPL_CK_EVERY value in the build")
    parser.add_argument("--pool-hashes", action="store_true", help="compare RPL_HASH_TRACE as well")
    args = parser.parse_args()
    if args.interval < 1:
        parser.error("--interval must be positive")
    try:
        symbols = json.loads(args.symbols.read_text())
        report = compare(load_ee(args.record), load_ee(args.playback), symbols, args.interval, args.pool_hashes)
    except (ValueError, KeyError, struct.error) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))
    return int(bool(report["mismatches"] or report["end_mismatch"] or report["stream_errors"] or report["first_pool_difference"] is not None))


if __name__ == "__main__":
    sys.exit(main())
