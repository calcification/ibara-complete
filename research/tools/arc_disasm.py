#!/usr/bin/env python3
"""Disassemble the original Ibara's SH-3 program from the user's own ROM set, or read its literal words.

    python3 research/tools/arc_disasm.py ibara.zip dis OUT.txt          # whole program, one line per word
    python3 research/tools/arc_disasm.py ibara.zip lit 0C0A82F4 0C0A833C  # 32-bit literals in a range

The program ROM is ibara_u4 (2 MB) in the zip (not ibarao/ibarao_u4, the older revision). Read as little-endian 16-bit words it is the SH-3 program at 0x0C000000; a
32-bit literal is two such words, high half first. Output stays outside the repository (it is read out of the ROM).
"""
import sys
import zipfile
from pathlib import Path


def program(rom_path):
    path = Path(rom_path)
    if path.is_dir():
        return (path / "ibara_u4").read_bytes()
    with zipfile.ZipFile(path) as z:
        return z.read("ibara_u4")


def literal(rom, address):
    o = address - 0x0C000000
    return int.from_bytes(rom[o:o + 2], "little") << 16 | int.from_bytes(rom[o + 2:o + 4], "little")


def main():
    rom = program(sys.argv[1])
    if sys.argv[2] == "dis":
        import capstone
        md = capstone.Cs(capstone.CS_ARCH_SH, capstone.CS_MODE_SH3 | capstone.CS_MODE_LITTLE_ENDIAN)
        md.skipdata = True
        with open(sys.argv[3], "w") as out:
            for ins in md.disasm(rom[:0x200000], 0x0C000000):
                out.write(f"{ins.address:08X}: {ins.mnemonic} {ins.op_str}\n")
    elif sys.argv[2] == "lit":
        first, last = int(sys.argv[3], 16), int(sys.argv[4], 16)
        for a in range(first, last, 4):
            print(f"{a:08X} {literal(rom, a):08X}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
