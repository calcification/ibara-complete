#!/usr/bin/env python3
"""Disassemble the arcade's SH-3 code (capstone), resolving PC-relative literals.

    python3 research/phase56/tools/shdis.py IBARA_ROM ADDRESS COUNT
    e.g. shdis.py ibara.zip 0c0900c0 90

Each line: address, word, instruction, and for mov.l / mov.w / mova from a literal the value (";=...")."""
import sys

import capstone

from arcade_program import BASE, load


def main():
    rom, a, n = load(sys.argv[1]), int(sys.argv[2], 16), int(sys.argv[3])
    md = capstone.Cs(capstone.CS_ARCH_SH, capstone.CS_MODE_BIG_ENDIAN | capstone.CS_MODE_SH4)
    for i in range(n):
        pc = a + 2 * i
        w = rom[pc - BASE:pc - BASE + 2]
        ins = list(md.disasm(w, pc))
        txt = f"{ins[0].mnemonic} {ins[0].op_str}" if ins else "?"
        if ins and ins[0].mnemonic in ("mov.l", "mova") and ins[0].op_str.startswith("0x"):
            ea = int(ins[0].op_str.split(",")[0], 16)
            txt += f"   ; ={int.from_bytes(rom[ea - BASE:ea - BASE + 4], 'big'):08x}"
        if ins and ins[0].mnemonic == "mov.w" and ins[0].op_str.startswith("0x"):
            ea = int(ins[0].op_str.split(",")[0], 16)
            txt += f"   ; ={int.from_bytes(rom[ea - BASE:ea - BASE + 2], 'big'):04x}"
        print(f"{pc:08x} {int.from_bytes(w, 'big'):04x} {txt}")


if __name__ == "__main__":
    main()
