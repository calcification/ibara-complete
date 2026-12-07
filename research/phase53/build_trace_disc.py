#!/usr/bin/env python3
"""Build a local Arcade trace disc with an optional later-stage RNG switch."""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_black_label_iso as disc
import build_ee_hooks as hooks


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("iso")
    cli.add_argument("output")
    cli.add_argument("symbols", type=Path)
    cli.add_argument("--bl-rom", required=True)
    cli.add_argument("--ibara-rom", required=True)
    cli.add_argument("--sync-stage", type=int, choices=(2, 4, 6))
    cli.add_argument("--rng-tick", type=int)
    cli.add_argument("--no-even-trace", action="store_true", help="leave out RPL_EVEN_STAGE_TRACE (no --sync-stage; "
                     "frees about 2 KB for a kuro image that would not fit)")
    cli.add_argument("--small", action="store_true", help="compile the hooks with -O1, not -O2 (a trace image that "
                     "would not fit; the release keeps -O2)")
    cli.add_argument("--define", action="append", default=[], help="an extra hook define (repeatable), e.g. RPL_TEST_FREE_RANK")
    args = cli.parse_args()
    scene = args.sync_stage + 1 if args.sync_stage else 0
    profile = hooks.HOOKS["kuro"]
    if args.small:
        hooks.CFLAGS[:] = ["-O1" if f == "-O2" else f for f in hooks.CFLAGS]
    if args.no_even_trace and args.sync_stage:
        cli.error("--no-even-trace leaves out what --sync-stage needs")
    profile["defines"] = [
        *profile["defines"], "RPL_XTRACE_LOADER", "RPL_XTRACE_PLAY",
        *([] if args.no_even_trace else ["RPL_EVEN_STAGE_TRACE", f"RPL_EVEN_SYNC_SCENE={scene}u"]),
    ]
    if args.rng_tick is not None:
        profile["defines"].append(f"RNG_ARCADE_TRACE={args.rng_tick}u")
    profile["defines"].extend(args.define)
    result = disc.main([
        args.iso, "--output", args.output,
        "--bl-rom", args.bl_rom, "--ibara-rom", args.ibara_rom,
    ])
    if result == 0:
        built, _ = hooks._load_hook("kuro")
        args.symbols.write_text(json.dumps({"syms": {key: f"{value:08X}" for key, value in built["syms"].items()}}))
    return result


if __name__ == "__main__":
    sys.exit(main())
