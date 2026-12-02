#!/usr/bin/env python3
"""Build a local Noir boss-clear rose probe from a clean Japanese Ibara ISO."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import build_black_label_iso as disc
import build_ee_hooks as hooks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--symbols", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.symbols.exists():
        parser.error("choose new output paths")
    if not hooks.have_toolchain():
        parser.error("the MIPS cross toolchain is required")

    profile = hooks.HOOKS["kuro"]
    profile["defines"] = [*profile["defines"], "BL_BOSS_ROSE_PROBE"]
    profile["sources"] = [*profile["sources"], str(Path(__file__).with_name("boss_rose_probe.c").resolve())]
    dynamic = profile["dynamic"]
    dynamic["sym_patches"] = [
        *dynamic["sym_patches"],
        (0x0012EB68, 0xADC00000, "j", "boss_rose_probe_merge_entry"),
        (0x001307B0, 0x0C04C228, "jal", "boss_rose_probe_init"),
        (0x0020BF1C, 0x00132BC0, "word", "boss_rose_probe_update"),
        (0x0020BF7C, 0x0012F680, "word", "boss_rose_probe_pickup"),
    ]
    status = disc.main([str(args.source), "--output", str(args.output)])
    if status == 0:
        built, _ = hooks._load_hook("kuro")
        args.symbols.write_text(json.dumps(built["syms"], indent=2) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
