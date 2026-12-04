#!/usr/bin/env python3
"""Compare the PS2's per-tick object dumps (rng_arcade.c RNG_ARCADE_DUMP_LIST, read from a savestate) with MAME's
(research/phase55/mame_dump.lua), slot by slot.

    python3 research/phase55/compare_dump.py STATE.p2s WINDOW PS2_TICK0 ARCADE_DUMP ARC_TICK0 [--part enemies]

WINDOW is the index of the window in RNG_ARCADE_DUMP_LIST; PS2_TICK0 its first PS2 tick and ARC_TICK0 the arcade
tick of the same update. A word matches if equal as a 32-bit value, byte-swapped (four bytes) or halfword-swapped
(two halves): the PS2 is little-endian, the SH-3 big-endian. Words that are code or data pointers on both sides
(0x001xxxxx-0x004xxxxx on the PS2, 0x0Cxxxxxx on the arcade) are skipped. Prints, per tick, the live slots that
differ and their differing words.
"""
import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from p2s_tools import load_ee  # noqa: E402

BASE, STRIDE = 0x01650000, 0x18000
# name: (PS2 offset in the dump, size, record size)
PARTS = {"enemies": (0, 0x8700, 0xB4), "shotsb": (0x9600, 0x1380, 0x34), "bullets": (0xAA00, 0x5400, 0x54),
         "items": (0x10000, 0x5400, 0x58), "players": (0x15800, 0x500, 0x290)}
ARC_STRIDE = {"items": 0x54, "players": 0x280}
# rng_arcade.c RNG_ARCADE_DUMP_SMALL: one window at 0x01AA0000, 0xA200 a tick
SMALL_BASE, SMALL_STRIDE, SMALL_TICK = 0x01AA0000, 0xA200, 0xA1FC
SMALL_PARTS = {"enemies": (0, 0x8700, 0xB4), "shotsb": (0x8800, 0x1380, 0x34), "players": (0x9C00, 0x500, 0x290)}
# rng_arcade.c RNG_ARCADE_DUMP_EFFECTS (Stage 1): the effect pool (512 x 0x3C; the arcade's 0x38) at 0x016E0000, 0x8000 a
# tick, then the PS2 allocator's cursors (0x00338EE0-0x00338EFF at +0x7800, 0x00494920 at +0x7820). MAME: DUMP_EXTRA
# "effects:0c275e1c:7000,effcur:0c2755bc:810"
EFFECTS_BASE, EFFECTS_STRIDE = 0x016E0000, 0x8000
ARC_STRIDE["effects"] = 0x38


def bswap(v):
    return struct.unpack("<I", struct.pack(">I", v))[0]


def hswap(v):
    return ((v & 0xFFFF) << 16) | (v >> 16)


def same(p, a):
    return p == a or bswap(p) == a or hswap(p) == a


def pointer(p, a):
    return 0x00100000 <= p < 0x00500000 and (a >> 24) == 0x0C


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("state")
    ap.add_argument("window", type=int)
    ap.add_argument("ps2_tick0", type=int)
    ap.add_argument("arcade")
    ap.add_argument("arc_tick0", type=int)
    ap.add_argument("--part", default="enemies")
    ap.add_argument("--all", action="store_true", help="every differing slot, not only live ones")
    ap.add_argument("--small", action="store_true", help="a RNG_ARCADE_DUMP_SMALL dump (window 0 only)")
    ap.add_argument("--base", type=lambda v: int(v, 0), default=BASE,
                    help="the disc's RNG_ARCADE_DUMP_BASE (default 0x01650000; 0x01B00000 for Stages 4-5)")
    a = ap.parse_args()
    ram = load_ee(Path(a.state))
    arc = {}
    for line in open(a.arcade):
        t, name, *words = line.split()
        if name == a.part:
            arc[int(t)] = [int(w, 16) for w in words]  # the last pass wins
    effects = a.part == "effects"
    off, size, rec = (0, 0x7800, 0x3C) if effects else (SMALL_PARTS if a.small else PARTS)[a.part]
    arec = ARC_STRIDE.get(a.part, rec)
    for k in range(6):
        d = SMALL_BASE + k * SMALL_STRIDE if a.small else a.base + (a.window * 6 + k) * STRIDE
        t, = struct.unpack_from("<I", ram, d + (SMALL_TICK if a.small else 0x17FFC))
        at = a.arc_tick0 + (t - a.ps2_tick0)
        if t != a.ps2_tick0 + k:
            print(f"window slot {k}: PS2 tick {t} (expected {a.ps2_tick0 + k})")
        if at not in arc:
            print(f"PS2 tick {t}: no arcade dump for tick {at}")
            continue
        words = arc[at]
        if effects:
            d = EFFECTS_BASE + (a.window * 6 + k) * EFFECTS_STRIDE
            live_ps2 = sum(struct.unpack_from("<I", ram, d + s * 0x3C)[0] >> 31 for s in range(512))
            live_arc = sum(words[s * 0x38 // 4] >> 31 for s in range(512))
            cur = struct.unpack_from("<8I", ram, d + 0x7800)
            print(f"tick {t}: live effects PS2 {live_ps2}, arcade {live_arc}; PS2 cursors 0x00338EE4 "
                  f"{cur[1] & 0xFFFF:#x}, 0x00338EF0 {cur[4] & 0xFFFF:#x}, 0x00494920 "
                  f"{struct.unpack_from('<I', ram, d + 0x7820)[0] & 0xFFFF:#x}")
        n = min(size // rec, len(words) * 4 // arec)
        lines = []
        for s in range(n):
            pw = struct.unpack_from(f"<{rec // 4}I", ram, d + off + s * rec)
            aw = words[s * arec // 4:(s + 1) * arec // 4]
            live_p, live_a = pw[0] >> 31, aw[0] >> 31
            if not (live_p or live_a or a.all):
                continue
            diff = [(i * 4, pw[i], aw[i]) for i in range(min(len(pw), len(aw)))
                    if not same(pw[i], aw[i]) and not pointer(pw[i], aw[i])]
            if diff or live_p != live_a:
                lines.append(f"  slot {s} live {live_p}/{live_a}: " +
                             " ".join(f"+{o:02x} {p:08x}/{q:08x}" for o, p, q in diff[:12]))
        print(f"PS2 tick {t} / arcade {at}: {len(lines)} differing slots")
        print("\n".join(lines[:20]))


if __name__ == "__main__":
    main()
