#!/usr/bin/env python3
"""First per-update difference between a PS2 trace savestate and an arcade_sync.lua run.

    python3 research/phase49/lockstep_compare.py ps2.p2s arc.txt

ps2.p2s: a PCSX2 savestate of a trace disc (build_trace_disc.py) after the replay played; its rows (12 words per
update at 0x01900000: seed, tick, x|y, score, enemies, bullets, ...) come from rpl.c RPL_XTRACE_LOADER/_PLAY.
arc.txt: tools/arcade_sync.lua's OUT (update, seed, scene, tick, x, y, score, enemies, bullets, ...).
The seed is the key: both sides run the same generator, so equal seeds mean an equal number of draws so far."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from p2s_tools import load_ee  # noqa: E402

ram = load_ee(Path(sys.argv[1]))
arc = [line.split() for line in open(sys.argv[2])]
first, n = None, 0
for u in range(len(arc)):
    c = struct.unpack_from("<12I", ram, 0x01900000 + u * 48)
    if c[11] == 0:
        break
    n += 1
    if first is None and "%08x" % c[0] != arc[u][1]:
        first = u
print("rows", n, "first seed mismatch", first)
if first is not None:
    for u in range(max(0, first - 2), min(n, first + 3)):
        c = struct.unpack_from("<12I", ram, 0x01900000 + u * 48)
        print(u, "ps2 %08x tick %d xy %d,%d score %d en %d bu %d" % (c[0], c[1] & 0xFFFFFF, c[2] >> 16, c[2] & 0xFFFF,
                                                                    c[3], c[4], c[5]), "| arc", " ".join(arc[u][:9]))
