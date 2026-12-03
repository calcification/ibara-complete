#!/usr/bin/env python3
"""A KURO trace disc for lockstep work (test defines; never a release disc).

    python3 research/phase49/build_trace_disc.py 'Ibara (Japan).iso' trace.iso syms.json ibarablk.zip ibara.zip [TICK]

Defines RPL_XTRACE_LOADER and RPL_XTRACE_PLAY (rpl.c: per-update rows at 0x01900000, also during playback) and
RNG_ARCADE_TRACE=TICK (rng_arcade.c: every draw in stage ticks TICK..TICK+15 at 0x01ED0010, the enemy table, cover
grid and layers at TICK+6/+7 from 0x01EE0000). syms.json is for tools/replay_check.py --syms. Afterwards run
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
