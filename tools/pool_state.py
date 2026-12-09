#!/usr/bin/env python3
"""Per-update fingerprints of the game's object pools, PS2 against arcade, and the first update each pool parts.

The lockstep rows (rpl.c RPL_XTRACE_LOADER, tools/mame_rows.lua) carry a few globals, so a split shows there late
and far from its cause (research/phase56: an enemy turned an update early at 22,981; the rows parted at 22,862 by
way of a spark's lifetime and the effect pool). These fingerprints cover every live record of six pools in both
machines, each update:

  pool      PS2 base    arcade base  records  (stride PS2 / arcade)
  players   0x0044C380  0x0C283794   2        0x290 / 0x280
  shotsb    0x0044D6C0  0x0C21F8A0   96       0x34
  enemies   0x0045A840  0x0C26CD40   192      0xB4
  bullets   0x00462F40  0x0C27E0FC   256      0x54
  items     0x00453A40  0x0C38C064   320      0x58 / 0x54
  effects   0x00468340  0x0C275E1C   576      0x3C / 0x38

A record is live when bit 31 of its first word is set (both machines). Its fingerprint mixes its slot and the
fields of FIELDS, the words that held the same value on both machines in every live record of run 1's in-sync
savestates (Stages 1-3, research/phase56): each a PS2 offset, the arcade's offset and how the arcade's word is
laid out against the PS2's (w: the same 32-bit value; b: bytes swapped; h: halfwords swapped). The PS2 is
little-endian, the SH-3 big-endian, so packed bytes and halves read differently. A pool's row is its live count
and the sum of its records' fingerprints (mod 2^32).

Only the fields a record's own code writes are fingerprinted. A freed slot keeps its last values on the arcade and is
cleared on the PS2, so a field its new kind never writes differs from the slot's first reuse without changing play
(run 1: enemy +0x40, +0x44, +0x50, and +0x2C / +0x30 of kinds that do not move by velocity; bullet +0x48; effect
+0x34's middle bytes; item +0x44's low byte; enemy and bullet +0x0C, which some kinds count up without setting:
run 1 enemy 103 from 25,822, 0 + n on the PS2 and 4 + n on the arcade). The player's +0x230..+0x248 differ for
three updates at each death and stage change and are left out as well, and so are an effect's velocity and +0x2C
(+0x1C, +0x20: types that do not move keep the arcade's boot bytes there, run 1 slot 77 at update 377). `detail` compares every field of the discovery (ALL_FIELDS).

Writers (the tables there must match FIELDS; tests/test_pool_state.py checks them):
  PS2:    rpl.c RPL_XTRACE_POOLS (with RPL_XTRACE_LOADER): 16 words an update at 0x01A00000, a ring of 8192 (update
          u at u % 8192, its marker u + 1 in word 12), read from savestates by research/phase55/run_export.py into
          OUT/run/pools.txt.
  arcade: tools/mame_rows.lua with POOLS=FILE: the same rows, update n in its rows' numbering.

    python3 tools/pool_state.py diff PS2_POOLS.txt ARCADE_POOLS.txt [--from N]
        per pool, the first update where it differs and the stretches; and the first pool to part
    python3 tools/pool_state.py detail STATE.p2s ARCADE_DUMP.txt
        the records that differ, field by field, in the four updates a disc built with RPL_XTRACE_POOLS_AT=u copied
        whole (0x01B00000, 0x1EA00 apart: update, tick, two spare words, the pools in POOLS order), against
        mame_rows.lua's POOLS_DUMP lines ("tick pool words...") of the same ticks
"""
import argparse
import struct
import sys
from pathlib import Path

M = 0xFFFFFFFF
POOLS = [  # name, PS2 base, PS2 stride, arcade base, arcade stride, records
    ("players", 0x0044C380, 0x290, 0x0C283794, 0x280, 2),
    ("shotsb", 0x0044D6C0, 0x34, 0x0C21F8A0, 0x34, 96),
    ("enemies", 0x0045A840, 0xB4, 0x0C26CD40, 0xB4, 192),
    ("bullets", 0x00462F40, 0x54, 0x0C27E0FC, 0x54, 256),
    ("items", 0x00453A40, 0x58, 0x0C38C064, 0x54, 320),  # both games loop 320 (0x13F)
    ("effects", 0x00468340, 0x3C, 0x0C275E1C, 0x38, 576),
    ("shotsc", 0x0044EA40, 0x50, 0x0C217A04, 0x50, 256),  # the 0x50 shots of 0x0012AF90 (arcade 0x0C068F68 spawns)
]
AT_POOLS = 6  # the pools a RPL_XTRACE_POOLS_AT block copies (not shotsc)
KINDS = "wbhm"  # the word; bytes in memory order; halves swapped; the first half's bytes swapped, the second's not
FIELDS = {  # PS2 offset:arcade offset:layout
    "players": "8:8:w 10:10:w 14:14:w 22c:22c:w 268:260:m 26c:264:b 280:270:w",
    "shotsb": "0:0:w 4:4:w 8:8:w c:c:w 10:10:w 14:14:w 18:18:w 1c:1c:w 20:20:w 2c:2c:h",
    "enemies": "4:4:w 8:8:w 24:24:w 28:28:w 98:98:b 9c:9c:b",
    "bullets": "0:0:w 4:4:w 8:8:w 10:10:w 28:28:w 2c:2c:w 30:30:w 34:34:w",
    "items": "0:0:w 4:4:w 8:8:w c:c:w 28:28:w 2c:2c:w 30:30:w 34:34:w 38:38:w 3c:3c:w 40:40:w",
    "effects": "0:0:w 4:4:w 8:8:w c:c:w 14:10:w 18:14:w",
    "shotsc": "0:0:w",
}
ALL_FIELDS = {  # every field that held the same value on both machines in the discovery samples
    "players": "8:8:w 10:10:w 14:14:w 22c:22c:w 230:230:w 234:234:w 238:238:w 23c:23c:w 240:240:w 244:244:w "
               "248:248:w 268:260:m 26c:264:b 280:270:w",
    "shotsb": FIELDS["shotsb"],
    "enemies": "4:4:w 8:8:w c:c:w 24:24:w 28:28:w 2c:2c:w 30:30:w 38:38:w 40:40:w 44:44:w 48:48:w 50:50:w "
               "98:98:b 9c:9c:b",
    "bullets": "0:0:w 4:4:w 8:8:w c:c:w 10:10:w 28:28:w 2c:2c:w 30:30:w 34:34:w 48:48:w",
    "items": FIELDS["items"] + " 44:44:b",
    "effects": "0:0:w 4:4:w 8:8:w c:c:w 14:10:w 18:14:w 1c:18:w 20:1c:w 2c:28:w 34:30:b",
    "shotsc": FIELDS["shotsc"],
}
NAMES = [p[0] for p in POOLS]


def fields(pool, full=False):
    """[(PS2 offset, arcade offset, layout index)]"""
    out = []
    for f in (ALL_FIELDS if full else FIELDS)[pool].split():
        p, a, k = f.split(":")
        out.append((int(p, 16), int(a, 16), KINDS.index(k)))
    return out


def bswap(v):
    return struct.unpack("<I", struct.pack(">I", v))[0]


def hswap(v):
    return ((v & 0xFFFF) << 16) | (v >> 16)


def canon(v, kind):
    """a PS2 word in the arcade's layout"""
    if kind == 3:  # PS2 bytes b0..b3 in memory, the arcade's b1 b0 b2 b3
        return (v >> 8 & 0xFF) << 24 | (v & 0xFF) << 16 | (v >> 16 & 0xFF) << 8 | v >> 24
    return v if kind == 0 else bswap(v) if kind == 1 else hswap(v)


def record_hash(slot, values):
    x = ((slot + 1) * 0x9E3779B1) & M
    for v in values:
        x = ((x ^ v) * 0x01000193) & M
        x ^= x >> 15
    return x


DUMP_AT, DUMP_STRIDE = 0x01B00000, 0x1EA00
SHOTSC_AT, SHOTSC_STRIDE = 0x01B7B000, 0x5010  # RPL_XTRACE_POOLS_SHOTSC_AT


def dump_bases(block):
    """the PS2 address each pool starts at in a RPL_XTRACE_POOLS_AT block"""
    out, a = {}, block + 16
    for name, _, stride, _, _, n in POOLS[:AT_POOLS]:
        out[name] = a
        a += stride * n
    return out


def ps2_records(ram, pool, base=None, full=False):
    """{slot: [field values in the arcade's layout]} of the live records in a PS2 RAM image (or a copy at base)"""
    _, home, stride, _, _, n = POOLS[NAMES.index(pool)]
    base = home if base is None else base
    out = {}
    for s in range(n):
        a = base + s * stride
        if struct.unpack_from("<I", ram, a)[0] >> 31:
            out[s] = [canon(struct.unpack_from("<I", ram, a + p)[0], k) for p, _, k in fields(pool, full)]
    return out


def dump_stride(words, stride, n):
    """the arcade's record length as the dump holds it: Black Label's items are 0x60 bytes and its players 0x2A0
    (mame_rows.lua dumps BL's own records), ibara's as POOLS"""
    return len(words) * 4 // n if len(words) * 4 % n == 0 and len(words) * 4 // n > stride else stride


def arcade_records(words, pool, full=False):
    """the same from an arcade dump of the pool (32-bit words as read by MAME)"""
    _, _, _, _, stride, n = POOLS[NAMES.index(pool)]
    stride = dump_stride(words, stride, n)
    out = {}
    for s in range(n):
        o = s * stride // 4
        if o < len(words) and words[o] >> 31:
            out[s] = [words[o + a // 4] for _, a, _ in fields(pool, full)]
    return out


def pool_row(records):
    h = 0
    for s, vals in records.items():
        h = (h + record_hash(s, vals)) & M
    return len(records), h


def load_rows(path):
    rows = {}
    for line in open(path):
        w = line.split()
        if not w or w[0].startswith("#"):
            continue
        n = int(w[0])
        if n in rows:
            break
        k = min(len(POOLS), (len(w) - 1) // 2)  # rows from before shotsc have six pools: theirs reads as empty
        rows[n] = ([int(w[1 + 2 * i]) for i in range(k)] + [0] * (len(POOLS) - k),
                   [int(w[2 + 2 * i], 16) for i in range(k)] + [0] * (len(POOLS) - k))
    return rows


def diff(a):
    p, r = load_rows(a.ps2), load_rows(a.arcade)
    common = sorted(n for n in set(p) & set(r) if n >= a.start)
    if not common:
        sys.exit("no common updates")
    print(f"{len(common)} common updates ({common[0]}..{common[-1]})")
    first = {}
    for i, name in enumerate(NAMES):
        spans, cur = [], None
        for n in common:
            if p[n][0][i] != r[n][0][i] or p[n][1][i] != r[n][1][i]:
                if cur and n == cur[1] + 1:
                    cur[1] = n
                else:
                    cur = [n, n]
                    spans.append(cur)
        if not spans:
            print(f"  {name:8s} the same throughout")
            continue
        first[name] = spans[0][0]
        s = ", ".join(f"{x}..{y}" if x != y else f"{x}" for x, y in spans[:a.show])
        n0 = spans[0][0]
        print(f"  {name:8s} first {n0} (live {p[n0][0][i]} / arcade {r[n0][0][i]}); {len(spans)} stretches: {s}"
              + (" ..." if len(spans) > a.show else "") + (" (to the end)" if spans[-1][1] == common[-1] else ""))
    if first:
        n = min(first.values())
        print(f"first split: update {n}, {', '.join(k for k in NAMES if first.get(k) == n)}")
    return 0


def detail(a):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from p2s_tools import load_ee
    ram = load_ee(Path(a.state))
    dump = {}
    for line in open(a.dump):
        w = line.split()
        dump.setdefault(int(w[0]), {})[w[1]] = [int(x, 16) for x in w[2:]]
    for k in range(4):
        block = DUMP_AT + k * DUMP_STRIDE
        u, tick = struct.unpack_from("<2I", ram, block)
        if not u and not tick:
            continue
        if tick not in dump:
            print(f"update {u} (tick {tick}): not in the arcade dump")
            continue
        print(f"update {u} (tick {tick})")
        bases = dump_bases(block)
        for name in NAMES[:AT_POOLS]:
            if name not in dump[tick]:
                continue
            ps, ar = ps2_records(ram, name, bases[name], True), arcade_records(dump[tick][name], name, True)
            fl = fields(name, True)
            core = {p for p, _, _ in fields(name)}
            bad = []
            for s in sorted(set(ps) | set(ar)):
                if s not in ps or s not in ar:
                    bad.append(f"    slot {s}: live on {'the PS2' if s in ps else 'the arcade'} only")
                elif ps[s] != ar[s]:
                    d = [f"{'+' if fl[i][0] in core else '~'}{fl[i][0]:x} {ps[s][i]:08x}/{ar[s][i]:08x}"
                         for i in range(len(fl)) if ps[s][i] != ar[s][i]]
                    bad.append(f"    slot {s}{'' if any(x[0] == '+' for x in d) else ' (outside the fingerprint)'}: "
                               + "  ".join(d))
            if bad:
                print(f"  {name}: {len(ps)} / {len(ar)} live, {len(bad)} differ (PS2/arcade at the PS2's offsets; ~ a field"
                      " outside the fingerprint)")
                print("\n".join(bad[:a.show]))
    for k in range(2):  # RPL_XTRACE_POOLS_SHOTSC_AT: shotsc whole at two updates
        block = SHOTSC_AT + k * SHOTSC_STRIDE
        u, tick = struct.unpack_from("<2I", ram, block)
        if not u and not tick:
            continue
        if tick not in dump or "shotsc" not in dump[tick]:
            print(f"update {u} (tick {tick}): shotsc not in the arcade dump")
            continue
        ps, ar = ps2_records(ram, "shotsc", block + 16, True), arcade_records(dump[tick]["shotsc"], "shotsc", True)
        print(f"update {u} (tick {tick})")
        bad = []
        for s in sorted(set(ps) | set(ar)):
            if s not in ps or s not in ar:
                bad.append(f"    slot {s}: live on {'the PS2' if s in ps else 'the arcade'} only")
        print(f"  shotsc: {len(ps)} / {len(ar)} live" + ("" if bad else ", the same slots"))
        print("\n".join(bad[:a.show]))
    return 0


def raw(a):
    """one record's words side by side, PS2 (little-endian words at the PS2's offsets) against the arcade dump (MAME's
    32-bit reads), '<' where they differ as words: a byte or halfword field shows its layout, not a difference"""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from p2s_tools import load_ee
    ram = load_ee(Path(a.state))
    _, _, ps_stride, _, ar_stride, _ = POOLS[NAMES.index(a.pool)]
    dump = {}
    for line in open(a.dump):
        w = line.split()
        if w[1] == a.pool:
            dump[int(w[0])] = [int(x, 16) for x in w[2:]]
    blocks = [(DUMP_AT + k * DUMP_STRIDE, dump_bases(DUMP_AT + k * DUMP_STRIDE).get(a.pool)) for k in range(4)]
    blocks += [(SHOTSC_AT + k * SHOTSC_STRIDE, SHOTSC_AT + k * SHOTSC_STRIDE + 16) for k in range(2)]
    for block, base in blocks:
        u, tick = struct.unpack_from("<2I", ram, block)
        if (not u and not tick) or u != a.update or base is None:
            continue
        if (a.pool == "shotsc") != (block >= SHOTSC_AT):
            continue
        if tick not in dump:
            print(f"update {u} (tick {tick}): not in the arcade dump")
            continue
        ar_stride = dump_stride(dump[tick], ar_stride, POOLS[NAMES.index(a.pool)][5])
        print(f"update {u} (tick {tick}) {a.pool} slot {a.slot}: offset PS2 arcade")
        rec = base + a.slot * ps_stride
        for o in range(0, max(ps_stride, ar_stride), 4):
            p = f"{struct.unpack_from('<I', ram, rec + o)[0]:08x}" if o < ps_stride else "--------"
            i = (a.slot * ar_stride + o) // 4
            r = f"{dump[tick][i]:08x}" if o < ar_stride and i < len(dump[tick]) else "--------"
            print(f"  {o:03x} {p} {r}{'' if p == r else ' <'}")
        return 0
    print(f"update {a.update}: no PS2 copy of {a.pool} (RPL_XTRACE_POOLS_AT / _SHOTSC_AT)")
    return 1


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("diff")
    d.add_argument("ps2")
    d.add_argument("arcade")
    d.add_argument("--from", dest="start", type=int, default=0)
    d.add_argument("--show", type=int, default=8)
    t = sub.add_parser("detail")
    t.add_argument("state")
    t.add_argument("dump")
    t.add_argument("--show", type=int, default=20)
    r = sub.add_parser("raw", help="one record's words side by side")
    r.add_argument("state")
    r.add_argument("dump")
    r.add_argument("pool", choices=NAMES)
    r.add_argument("update", type=int)
    r.add_argument("slot", type=int)
    a = ap.parse_args()
    return diff(a) if a.cmd == "diff" else detail(a) if a.cmd == "detail" else raw(a)


if __name__ == "__main__":
    sys.exit(main())
