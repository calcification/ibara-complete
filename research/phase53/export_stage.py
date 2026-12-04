#!/usr/bin/env python3
"""Export one stage's PS2 entry state, input slice and per-update trace."""
import argparse
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "tools")]
from p2s_tools import load_ee
from replay_check import MAGIC, adler
from replay_inputs import HEAD, HELD, decode, runs

REPLAY = 0x01D00000
ENTRY = 0x01A80000
ROWS = 0x01A10000
TRACE = 0x01900000
ROW = struct.Struct("<12I")
PLAYER_STRIDE = 0x290


def export_stage(state, stage, count, out, recorded_version, ram=None, row_at=None, slot=None):
    """ram, row_at, slot: research/phase55 (a whole-run ring trace): the RAM to read the entry and replay from, the
    row of an absolute update (12 words), and the entry slot (stage - 2 there; (stage - 2) // 2 for the even-stage
    trace)."""
    if ram is None:
        ram = load_ee(state)
    header = HEAD.unpack_from(ram, REPLAY)
    if header[0] != MAGIC or header[6] != 0 or header[11] != 0:
        raise ValueError("expected an Arcade Normal replay")
    replay = bytearray(ram[REPLAY:REPLAY + header[3] + header[4]])
    if recorded_version is not None:
        struct.pack_into("<I", replay, 8, recorded_version)
    if adler(replay[8:]) != header[1]:
        raise ValueError("use the original recorded version for an in-RAM stage-boundary override")
    gates = []
    fields, _, _ = decode(replay, loader_gates=gates)
    if len(fields) != header[5]:
        raise ValueError("incomplete input stream")

    if slot is None:
        slot = (stage - 2) // 2
    entry = ENTRY + slot * 0x800
    magic, update, scene, tick, seed, rank, script, scroll = struct.unpack_from("<8I", ram, entry)
    if magic != 0x45535431 or scene != stage + 1:
        raise ValueError("the trace has no requested stage entry")
    if update + count > len(fields):
        raise ValueError("requested stage window extends past the input recording")
    players = [entry + 32 + i * PLAYER_STRIDE for i in range(2)]
    active = [i for i, addr in enumerate(players) if struct.unpack_from("<I", ram, addr)[0] & 0x80000000]
    if len(active) != 1:
        raise ValueError(f"expected one active ship at entry, got {active}")
    side = active[0]
    player = players[side]
    x, y = struct.unpack_from("<2I", ram, player + 0x10)
    score, = struct.unpack_from("<I", ram, player + 0x280)
    data = {
        "stage": (stage,), "update": (update,), "side": (side + 1,), "tick": (tick,),
        "seed": (seed,), "rank": (rank,), "xy": (x, y), "score": (score,),
        "fighter": struct.unpack_from("<3I", ram, player + 4),
        "stock": tuple(ram[player + 0x25A:player + 0x25F]),
        "fire": tuple(ram[player + 0x25F:player + 0x266]),
        "pod_count": (ram[player + 0x27B],),
        "weapon": tuple(ram[player + 0x26D:player + 0x270]),
        "pod_code": tuple(ram[player + 0x26A:player + 0x26D]),  # each pod's formation code (the pod handler 0x00134250)
        "invincible": (ram[player + 0x27A],),
        # the spawn count (arcade +0x26B): a death drops count / 3 + 1 item sets, each with its draws (N1 Stage 6 3239)
        "spawns": (ram[player + 0x27C],),
        "script": (script,), "scroll": (scroll,),
    }

    if 0x00100000 <= script <= len(ram) - 96:
        for address in range(script + 2, script + 88, 2):
            if struct.unpack_from("<H", ram, address)[0] == 0xFF0F:
                data["layers"] = struct.unpack_from("<2H", ram, address + 2)
                break
    camera, camera_mark = struct.unpack_from("<2I", ram, entry + 0x7F0)
    if camera_mark in (0x43414D31, 0x43414D32, 0x43414D33, 0x43414D34):  # stage_entry_trace.h EVEN_STAGE_CAMERA
        data["camera"] = (camera,)
    if camera_mark in (0x43414D32, 0x43414D33, 0x43414D34):  # in play and in the attract demo (0x00338E7C)
        data["drop_count"] = tuple(ram[entry + 0x7F8:entry + 0x7FA])
    if camera_mark in (0x43414D33, 0x43414D34):
        data["drop_kind"] = tuple(ram[entry + 0x7FC:entry + 0x7FE])
    if camera_mark == 0x43414D34:  # the kind-3 item level: each pickup of the last one on screen raises it (phase 55)
        data["item_level"] = tuple(ram[entry + 0x7E0:entry + 0x7E1])
    residue = 0x01A70000 + slot * 0x200
    data["counter"] = tuple(ram[residue:residue + 192])
    data["counter2"] = tuple(ram[residue + 192:residue + 384])
    table = 0x01A90000 + slot * 0x8800  # the whole enemy table at entry (stage_entry_trace.h, phase 55)
    if any(ram[table:table + 192 * 0xB4]):
        # type 75's event counter +0x98: its factory leaves it too (N1 Stage 5 slot 1: PS2 28, arcade 19 at 1679)
        data["counter3"] = tuple(ram[table + i * 0xB4 + 0x98] for i in range(192))
        # the turret aim +0x86: type 50 keeps the slot's old one until its first turn (N1 Stage 3 slot 2: PS2 0x4000,
        # arcade 0x2F40, so the first shot at update 790 left on the arcade and was refused off screen on the PS2)
        data["aim"] = tuple(struct.unpack_from("<H", ram, table + i * 0xB4 + 0x86)[0] for i in range(192))
        # the word +0x50: kind 33's subtype 0 adds its speed to the slot's old one (no write at its spawn 0x0C0713A0), and its
        # children's phase +0xC is (+0x50 >> 16) & 3 (N1 Stage 5 slot 54: PS2 0, arcade 0x20000, so the children's type-30
        # bursts at 0x0C0730A0 fell two ticks apart and the seed split at update 2836)
        data["word50"] = tuple(struct.unpack_from("<I", ram, table + i * 0xB4 + 0x50)[0] for i in range(192))
    pod_base = entry + 32 + 2 * PLAYER_STRIDE + side * 0x90
    for pod in range(3):
        address = pod_base + pod * 0x30
        data[f"pod{pod}"] = struct.unpack_from("<9I4HI", ram, address)

    trace = []
    start_scroll = None
    for offset in range(count):
        # the stage slot holds 2,400 rows; later ones come from the whole-run trace (RPL_XTRACE_LOADER, 0x01900000)
        if row_at is not None:
            record = row_at(update + offset)
            if record is None:
                raise ValueError(f"missing Stage {stage} trace at route update {update + offset}")
        else:
            record = ROW.unpack_from(ram, ROWS + slot * 0x20000 + offset * ROW.size if offset < 2400
                                     else TRACE + (update + offset) * ROW.size)
        rand, st, xy, pts, en, bu, types, rk, cursor, clock, waiting, marker = record
        if st >> 24 != scene or marker != update + offset + 1:
            raise ValueError(f"missing Stage {stage} trace at route update {update + offset}")
        if start_scroll is None and cursor + 4 <= len(ram) and struct.unpack_from("<H", ram, cursor + 2)[0] == 0xFF06:
            start_scroll = offset
        trace.append(f"{offset} {rand:08x} {scene} {st & 0xffffff} {xy >> 16} {xy & 0xffff} "
                     f"{pts} {en} {bu} {types} {rk:x} {cursor:08x} {clock >> 16} {clock:08x} {waiting}\n")

    if start_scroll is not None:
        data["scroll_command"] = (start_scroll,)
    out.mkdir(parents=True, exist_ok=True)
    (out / "stage.state").write_text("".join(f"{key} {' '.join(map(str, values))}\n" for key, values in data.items()))
    (out / "ps2.txt").write_text("".join(trace))
    with (out / "gates.tsv").open("w") as stream:
        stream.write("update\tkind\targ\tready\n")
        for gate_update, kind, arg, ready in gates:
            if update <= gate_update < update + count:
                stream.write(f"{gate_update - update}\t{kind}\t{arg}\t{ready}\n")
    if stage == 2 and row_at is None:
        size, = struct.unpack_from("<I", ram, 0x01A78000)
        if 0 < size <= 128:
            with (out / "residency.tsv").open("w") as stream:
                stream.write("update\ttype\tcaller\tready\n")
                for index in range(size):
                    gate_update, kind, ra, ready = struct.unpack_from("<4I", ram, 0x01A78004 + index * 16)
                    stream.write(f"{gate_update - update}\t{kind}\t{ra - 8:08x}\t{ready}\n")
    draws, = struct.unpack_from("<I", ram, 0x01B40000)
    if 0 < draws <= 4000 and row_at is None:
        with (out / "rng.tsv").open("w") as stream:
            stream.write("native_tick\tcaller\tseed_after\targument\n")
            for index in range(draws):
                draw_tick, ra, after, arg = struct.unpack_from("<4I", ram, 0x01B40010 + index * 16)
                stream.write(f"{draw_tick}\t{ra - 8:08x}\t{after:08x}\t{arg:08x}\n")
    words = [(row[HELD[0]], row[HELD[1]]) for row in fields[update:update + count]]
    (out / "inputs.txt").write_text(f"mode arcade\nupdates {count}\n" + "".join(f"R {n} {a} {b}\n" for n, (a, b) in runs(words)))
    # presses with no change in the per-update held word (let go and pressed again between two updates): the PS2
    # playback writes the recorded edge word (+0x24E, the field after the held word), MAME gets them through TAPS.
    # "update side bits tick": the PS2 row's tick, the arcade's 0x0C21F880 in that update
    with (out / "taps.tsv").open("w") as stream:
        stream.write("update\tside\tbits\ttick\n")
        for offset in range(1, count):
            for p in range(2):
                bits = fields[update + offset][HELD[p] + 1] & fields[update + offset - 1][HELD[p]] & 0xFF
                if bits:
                    stream.write(f"{offset}\t{p}\t{bits}\t{int(trace[offset].split()[3])}\n")
    print(f"Stage {stage}, P{side + 1}, route update {update}, native tick {tick}, {count} inputs, {data['pod_count'][0]} pods")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("state", type=Path)
    cli.add_argument("stage", type=int, choices=(2, 4, 6))
    cli.add_argument("out", type=Path)
    cli.add_argument("--count", type=int, default=1200, choices=range(1, 21001), metavar="N")
    cli.add_argument("--recorded-version", type=int)
    args = cli.parse_args()
    try:
        export_stage(args.state, args.stage, args.count, args.out, args.recorded_version)
    except (OSError, ValueError, struct.error) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
