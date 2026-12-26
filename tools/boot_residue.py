#!/usr/bin/env python3
"""Write RNG ARCADE's start residue (the arcade's boot copy, as the patcher puts it on the disc) as a '# residue' line,
for tools/arcade_sync.lua START_ROWS when playing a PS2 recording in MAME:

    python3 tools/boot_residue.py ibara.zip OUT.txt

A replay recorded on the PS2 starts from this copy (rng_arcade.c), not from what MAME's attract demo left in the slots.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "patcher_src"))
import apply_kuro_patch as kp  # noqa: E402


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    residue = kp.grid_residue(kp.read_ibara_program(Path(sys.argv[1])))[256:]
    Path(sys.argv[2]).write_text("# residue " + residue.hex() + "\n")
    print(f"{len(residue)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
