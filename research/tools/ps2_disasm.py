#!/usr/bin/env python3
"""Disassemble EE RAM from a PCSX2 savestate, or find a 32-bit word in the game's code.

    python3 research/tools/ps2_disasm.py STATE.p2s 0x124310 40   # 40 instructions from 0x124310
    python3 research/tools/ps2_disasm.py STATE.p2s find 0C04DB70  # every word equal to it (here: jal 0x136DC0)
"""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from p2s_tools import load_ee  # noqa: E402

import capstone  # noqa: E402

ram = load_ee(Path(sys.argv[1]))
if sys.argv[2] == "find":
    want = int(sys.argv[3], 16)
    for a in range(0x100000, 0x400000, 4):
        if struct.unpack_from("<I", ram, a)[0] == want:
            print(f"{a:08x}")
else:
    md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS64 | capstone.CS_MODE_LITTLE_ENDIAN)
    md.skipdata = True
    a = int(sys.argv[2], 16)
    for ins in md.disasm(ram[a:a + int(sys.argv[3]) * 4], a):
        print(f"{ins.address:08X} {ins.mnemonic} {ins.op_str}")
