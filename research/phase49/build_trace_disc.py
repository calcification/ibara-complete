#!/usr/bin/env python3
"""A KURO trace disc for lockstep work (test defines; never a release disc).

    python3 research/phase49/build_trace_disc.py 'Ibara (Japan).iso' trace.iso syms.json ibarablk.zip ibara.zip [TICK]

Defines RPL_XTRACE_LOADER and RPL_XTRACE_PLAY (rpl.c: per-update rows at 0x01900000, also during playback, and an
order-free bullet hash per update at 0x01C00000: sums of x, y, subtype, +0x08, +0x0C of the live bullets, 5 words) and
RNG_ARCADE_TRACE=TICK (rng_arcade.c, by stage tick T):
  0x01B40000  draws in T..T+15: count, then (tick, caller, seed after, n) from 0x01B40010 (the last pass: the attract
              may reach these ticks first)
  0x01EE0000  enemy table, cover grid, layers (+0xA800) and players (+0xB000) at T+6 and T+7 (0xC000 apart)
  0x01A00000  shots and hitboxes at T+6/T+7; 0x01B00000 the bullet pool at T+6/T+7 (0x8000 apart)
  0x01B10000  bullets +0, +8, +0xC, +0x50 per tick in T..T+23 (0x1000 per tick)
  0x01B50000  per frame in T-40..T+87: tick, RNG ARCADE switch state, traced-draw count, seed
  0x01B60000  enemies +0, +4, +0x84, +0x88 per tick in T-96..T+31 (0xC00 per tick)
  0x01AA0000  effect pool (16 bytes of each of 512 slots) and cursors per tick in T..T+15 (0x2010 per tick)
  0x01AD0000  effect allocations in T..T+15: count, then (tick, caller, n | allocator << 16, ok << 31 | first slot)
  0x01C20000  items 0-7 (index, then 0x58 bytes; 0xFFFFFFFF ends) per tick in T..T+511 (0x300 per tick)
Keep test buffers out of 0x01D00000-0x01E80000 (rpl.c's replay buffer: writing there turns the replay's options off)
and 0x01EC0000-0x01EDFFFF (rpl.c's own traces). syms.json is for tools/replay_check.py --syms. Afterwards run
`git checkout ps2/prebuilt/kuro.json` if the build touched it."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_black_label_iso as disc  # noqa: E402
import build_ee_hooks as hooks  # noqa: E402

src, out, sym, rom, ibara = sys.argv[1:6]
tick = sys.argv[6] if len(sys.argv) > 6 else "1676"
p = hooks.HOOKS["kuro"]
p["defines"] = [*p["defines"], f"RNG_ARCADE_TRACE={tick}u", "RPL_XTRACE_LOADER", "RPL_XTRACE_PLAY"]
st = disc.main([src, "--output", out, "--bl-rom", rom, "--ibara-rom", ibara])
if st == 0:
    built, _ = hooks._load_hook("kuro")
    Path(sym).write_text(json.dumps({"syms": {k: "%08X" % v for k, v in built["syms"].items()}}))
sys.exit(st)
