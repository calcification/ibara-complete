#!/usr/bin/env python3
"""Export the per-update inputs of every replay on a PS2 memory card image, one file per replay.

    python3 tools/replay_inputs.py CARD.(ps2|mc2)|REPLAY.DAT OUT_DIR

CARD is an 8 MB PS2 card image (PCSX2 .ps2, or a MemCard PRO .mc2). Each replay save (BISLPM-66301R<A|R|N>...,
REPLAY.DAT, ps2/hooks/rpl.c) becomes OUT_DIR/<folder>.json:

  mode, practice, format, updates, fighters, start state (score 0, seed, stage tick), end checkpoint, checkpoints
  every 512 updates (format 10+), and "inputs": per player, the game's mapped input word (player record +0x24C, the
  buttons the game acted on) for each recorded update, as runs [count, value].

and OUT_DIR/<folder>.txt for tools/mame_replay.lua (Noir replays only, for MAME's ibarablk):

  side S / tick0 T (the stage tick at the replay's first update) / players P1 P2 / fighter F1 F2 / check UPDATE SCORE ... / then "R COUNT P1WORD P2WORD" runs

Inputs are per game update, not per video frame: a frame where the game did not update (slowdown, pause, CONTINUE)
has no entry, and the MAME script feeds one entry per Black Label game update, so slowdown never shifts them. The
input word's bits are the arcade's own (CV1000 PORT_D / PORT_L: up 0x01, down 0x02, left 0x04, right 0x08, shot
0x10, bomb 0x20, weapon change 0x40) plus Start 0x200.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mc_read import Card  # noqa: E402
from replay_check import MAGIC, adler  # noqa: E402

FIELDS = 19
HELD = (6, 11)  # fields: player 1 and 2 mapped held words (+0x24C)
MODES = {0: "arcade", 1: "arrange", 2: "noir"}
# struct rpl_head (rpl.c): magic, sum, version, head_size, length, updates, mode, stage, end_score, end_seed,
# end_tick, difficulty, arcade[8], fighter[2], seed0, frames0, ...
HEAD = struct.Struct("<12I8s2I2I")
TARGET_CURSOR0 = 1408  # struct rpl_head target_cursor, just before tick0
PLAYERS0, PLAYER_STRIDE, TICK0, START_SIDE, RANK0 = 96, 0x290, 1412, 2400, 88  # RANK0: stored rank 0x00338EB4  # struct rpl_head offsets: players0, start_side (format 5+)


CONTINUE_FRAMES = 30  # a gap of at least this many frames is a continue screen (mame_to_replay.py's own threshold)
PAD_TO_ARCADE = ((0x20, 0x10), (0x10, 0x20), (0x80, 0x40))  # pad block button bits -> the arcade's (mame_to_replay.py)


def arcade_word(cur: int) -> int:
    """A pad block's current word as the arcade's input word (directions, shot 0x10, bomb 0x20, 0x40, Start 0x200)."""
    w = cur & 0x0F
    for pad, arc in PAD_TO_ARCADE:
        if cur & pad:
            w |= arc
    return w | (0x200 if cur & 0x2000 else 0)


def decode(data: bytes, *, loader_gates=None, gaps=None):
    """(fields per update, checkpoints) from the stream after the header. gaps (a dict) collects the continue screens:
    entry -> [(frames, P1 word, P2 word)], the frames without an update recorded ahead of fields entry `entry`."""
    magic, _sum, version, head_size, length, updates = struct.unpack_from("<6I", data, 0)
    pos, end = head_size, head_size + length
    prev = [0] * FIELDS
    out, checks = [], []
    while len(out) < updates and pos < end:
        op = data[pos]
        pos += 1
        if op == 0x83:  # checkpoint at this update: score, seed, scene << 24 | tick
            checks.append(dict(update=len(out), score=struct.unpack_from("<I", data, pos)[0],
                               seed=struct.unpack_from("<I", data, pos + 4)[0],
                               tick=struct.unpack_from("<I", data, pos + 8)[0]))
            pos += 12
            continue
        if op == 0x82:  # frames without an update: runs of (frames, port 0 and port 1 pad block words)
            n = data[pos]
            runs_ = [struct.unpack_from("<7H", data, pos + 1 + 14 * k) for k in range(n)]
            if gaps is not None and sum(r[0] for r in runs_) >= CONTINUE_FRAMES:
                gaps[len(out)] = [(r[0], arcade_word(r[1]), arcade_word(r[4])) for r in runs_]
            pos += 1 + n * 14
            continue
        if op == 0x84:  # format 42: the arcade's texture events (u16 each): skipped here
            pos += 1 + data[pos] * 2
            continue
        if op == 0x81:  # loader gate answers
            n = data[pos]
            if loader_gates is not None:
                for gate in struct.unpack_from(f"<{n}H", data, pos + 1):
                    loader_gates.append((len(out), gate >> 12 & 7, (gate >> 1) & 0x7FF, gate & 1))  # bit 15: early (format 62)
            pos += 1 + n * 2
            continue
        if op < 0x80:
            out.extend([list(prev)] * (op + 1))
            continue
        if op == 0x80:
            mask = data[pos] | data[pos + 1] << 8 | data[pos + 2] << 16
            pos += 3
            for i in range(FIELDS):
                if mask >> i & 1:
                    prev[i] = struct.unpack_from("<H", data, pos)[0]
                    pos += 2
            out.append(list(prev))
            continue
        raise ValueError(f"bad stream op {op:#x} at {pos - 1}")
    # The stream writes an update's fields one update late (rpl.c emit): the first entry is the start point's.
    return out[:updates], checks, version


def runs(values):
    out = []
    for v in values:
        if out and out[-1][1] == v:
            out[-1][0] += 1
        else:
            out.append([1, v])
    return out


def export_one(name: str, data: bytes, out_dir: Path, check: bool = True):
    """Write OUT_DIR/<name>.json (and .txt) for one REPLAY.DAT; None when the file is damaged. check=False accepts a
    recording read from RAM before its game ended (its checksum is written at the end)."""
    h = HEAD.unpack_from(data, 0)
    if h[0] != MAGIC or (check and adler(data[8:]) != h[1]):
        print(f"{name}: damaged, skipped")
        return None
    if adler(data[8:]) != h[1]:
        print(f"{name}: checksum not final (read from RAM during a game?); exported anyway")
    version, updates, mode = h[2], h[5], h[6]
    gaps = {}
    fields, checks, _ = decode(data, gaps=gaps)
    rec = dict(folder=name, mode=MODES.get(mode & 3, mode & 3), practice=bool(mode & 0x100), format=version,
               updates=updates, decoded=len(fields), fighters=[h[13], h[14]],
               end=dict(score=h[8], seed=h[9], scene=h[10] >> 24, tick=h[10] & 0xFFFFFF),
               checkpoints=checks,
               inputs={f"p{p + 1}": runs([f[HELD[p]] for f in fields]) for p in range(2)})
    rec["tick0"] = struct.unpack_from("<I", data, TICK0)[0] if version >= 3 else 0  # stage tick at the start
    rec["start_side"] = struct.unpack_from("<I", data, START_SIDE)[0] if version >= 5 else 0
    rec["players"] = [int(struct.unpack_from("<I", data, PLAYERS0 + p * PLAYER_STRIDE)[0] != 0) for p in range(2)]
    if not rec["practice"]:  # Noir: tools/mame_replay.lua (ibarablk); Arcade: tools/arcade_sync.lua (ibara)
        me = PLAYERS0 + (rec["start_side"] & 1) * PLAYER_STRIDE  # the record of the side that started
        xy = struct.unpack_from("<2I", data, me + 0x10)
        lines = [f"mode {rec['mode']}", f"seed0 {h[15]}", f"frames0 {h[16]}", f"xy0 {xy[0]} {xy[1]}",
                 f"rank0 {struct.unpack_from('<I', data, RANK0)[0]}",
                 "fire0 " + " ".join(str(b) for b in data[me + 607:me + 614]),
                 f"side {rec['start_side']}", f"tick0 {rec['tick0']}", f"players {rec['players'][0]} {rec['players'][1]}",
                 f"fighter {h[13]} {h[14]}", f"updates {len(fields)}",
                 # each player's ship word at the start (side * 4 + type; 0 for an absent player): arcade_sync.lua
                 # holds that type's buttons at Start, as the arcade picks it (ps2/hooks/arcade_ship.c)
                 # both players' start positions (P1 x y P2 x y; an absent player's are 0)
                 "xyboth " + " ".join(str(v) for p in range(2)
                                      for v in struct.unpack_from("<2I", data, PLAYERS0 + p * PLAYER_STRIDE + 0x10)),
                 "ship " + " ".join(str(struct.unpack_from("<I", data, PLAYERS0 + p * PLAYER_STRIDE + 4)[0])
                                    for p in range(2)),
                 # the side that started: its speed words (+0x18, +0x1C) from the player set-up
                 "speed0 " + " ".join(str(v) for v in struct.unpack_from("<2I", data, me + 0x18)),
                 # the pods' round-robin enemy search cursor (0x00338B98; Black Label 0x0C17F75E), which no game
                 # start resets: the session before the game left it
                 f"cursor0 {struct.unpack_from('<I', data, TARGET_CURSOR0)[0] if version >= 4 else 0}"]
        lines += [f"check {c['update']} {c['score']}" for c in checks]
        # continue screens (tools/arcade_sync.lua feeds them frame by frame): "G entry frames P1word P2word" per run
        lines += [f"G {e} {n} {a} {b}" for e, g in sorted(gaps.items()) for n, a, b in g]
        lines += [f"R {n} {a} {b}" for n, (a, b) in runs([(f[HELD[0]], f[HELD[1]]) for f in fields])]
        (out_dir / f"{name}.txt").write_text("\n".join(lines) + "\n")
    path = out_dir / f"{name}.json"
    path.write_text(json.dumps(rec, separators=(",", ":")) + "\n")
    print(f"{name}: {rec['mode']}{' practice' if rec['practice'] else ''}, format {version}, "
          f"{len(fields)}/{updates} updates -> {path.name}")
    return path


def export(card: Card, out_dir: Path):
    out_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for full, size, cl, _ in card.walk():
        parts = full.split("/")
        if size is None or len(parts) != 2 or parts[1] != "REPLAY.DAT" or not parts[0].startswith("BISLPM-66301R"):
            continue
        path = export_one(parts[0], card.read(cl, size), out_dir)
        if path:
            made.append(path)
    return made


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("card", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    raw = args.card.read_bytes()
    if raw[:4] == struct.pack("<I", MAGIC):  # a bare REPLAY.DAT (e.g. read from RAM)
        args.out.mkdir(parents=True, exist_ok=True)
        return 0 if export_one(args.card.stem, raw, args.out, check=False) else 1
    if len(raw) == 8 * 1024 * 1024:  # MemCard PRO .mc2: no ECC
        from mc_read import add_ecc
        raw = add_ecc(raw)
    made = export(Card(raw), args.out)
    print(f"{len(made)} replay(s) exported")
    return 0 if made else 1


if __name__ == "__main__":
    sys.exit(main())
