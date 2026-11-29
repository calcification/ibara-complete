#!/usr/bin/env python3
"""Build a local Auto Bomb probe disc from the user's clean PS2 ISO."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import build_black_label_iso as disc
import build_ee_hooks as hooks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--symbols", type=Path, required=True)
    parser.add_argument("--bl-rom", type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.symbols.exists():
        parser.error("choose new output paths")
    if not hooks.have_toolchain():
        parser.error("the MIPS cross toolchain is required")

    profile = hooks.HOOKS["kuro"]
    profile["sources"] = [*profile["sources"], str(Path(__file__).with_name("auto_bomb_probe.c").resolve())]
    profile["sym_patches"] = [
        *profile["sym_patches"],
        (0x0012A8E4, 0x0C04E5D4, "jal", "auto_bomb_probe_entry"),
        (0x0012AB7C, 0x0C04E5D4, "jal", "auto_bomb_probe_entry"),
    ]
    argv = [str(args.source), "--output", str(args.output)]
    if args.bl_rom:
        argv += ["--bl-rom", str(args.bl_rom)]
    status = disc.main(argv)
    if status == 0:
        built, _ = hooks._load_hook("kuro")
        args.symbols.write_text(json.dumps(built["syms"], indent=2) + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main())
