#!/usr/bin/env python3
"""Build a local Arcade rank probe. Add --normalize-opening to test Stage 1 rank."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_black_label_iso as disc  # noqa: E402


RANK_WORDS = (
    (0x0012E478, 0x8F829250, 0x0000102D),  # time creep: move v0,zero
    (0x00129DC0, 0x8F839250, 0x0000182D),  # easier events: move v1,zero
    (0x00129DF0, 0x8F839250, 0x0000182D),  # harder events: move v1,zero
    (0x0012CCBC, 0x8F829250, 0x0000102D),  # start offset: move v0,zero
    (0x0012CD08, 0x00621821, 0x00000000),  # keep base creep step, still consume the RNG call
)


def main():
    hooks = disc.build_ee_hooks
    if not hooks.have_toolchain():
        raise SystemExit("install the EE cross toolchain to build this source-only diagnostic")
    profile = hooks.HOOKS["kuro"]
    profile["defines"].extend(("RPL_XTRACE_LOADER", "RPL_TRACE", "RANK_OPENING_TRACE"))
    args = sys.argv[1:]
    if "--normalize-opening" in args and "--arcade-lane-rng" in args:
        raise SystemExit("the opening and lane RNG probes use the same trace buffer")
    if "--normalize-opening" in args:
        args.remove("--normalize-opening")
        profile["defines"].append("RANK_OPENING_NORMALIZE")
    if "--arcade-lane-rng" in args:
        args.remove("--arcade-lane-rng")
        profile["sources"].append(str(Path(__file__).with_name("arcade_lane_rng_probe.c")))
        profile["sym_patches"].append((0x00115A6C, 0x0C05708A, "jal", "arcade_lane_rng_probe"))
        profile["defines"].append("RPL_XTRACE_COMBAT")
        profile["defines"].remove("RANK_OPENING_TRACE")
    if "--trace-rng" in args:
        args.remove("--trace-rng")
        if "RPL_XTRACE_COMBAT" not in profile["defines"]:
            raise SystemExit("--trace-rng requires --arcade-lane-rng")
        profile["defines"].append("ARCADE_TRACE_RNG")
        profile["sym_patches"].extend((
            (0x00111050, 0x0C0580C4, "jal", "arcade_game_rng_entry"),
            (0x0015C254, 0x0C057F00, "jal", "arcade_library_rng_entry"),
        ))
    if "--arcade-hit-rng" in args:
        args.remove("--arcade-hit-rng")
        if "RPL_XTRACE_COMBAT" not in profile["defines"]:
            raise SystemExit("--arcade-hit-rng requires --arcade-lane-rng")
        profile["sym_patches"].extend(
            (site, 0x0C05708A, "jal", "arcade_raw_game_rng")
            for site in (0x0011F9AC, 0x0011FA60, 0x0011FA74, 0x0011FA98, 0x0012BA50)
        )
    profile["patches"].extend(RANK_WORDS)
    built, _ = hooks._load_hook("kuro")
    print(f"Test finish symbol {built['syms']['rpl_test_finish']:#x}", flush=True)
    return disc.main([*args, "--no-noir"])


if __name__ == "__main__":
    sys.exit(main())
