#!/usr/bin/env python3
"""Make a new Ibara ISO with shorter large disc commands for the MMCE hardware test."""

import argparse
import hashlib
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "research" / "phase03"))
import ibara_complete_bootstrap as disc

MODULE_SIZE = 16880
MODULE_SHA256 = "541b8f40e21cbd372714f31d868cb5c0ee295f378bda6ca2ddbcb86fafa18d33"
TEXT = 0xA0
START = 0x9A8
END = 0xAE4
REL_TEXT = 0x33B0
REL_SIZE = 0xD80

# Assembled from research/mmce_iso_read_test/cdvd_paced.s, one MIPS I opcode per word.
PACED_WORDS = """
27bdffd0 afbf0024 afb50028 afb40020 afb3001c afb20018 afb10014 afb00010
00808821 24d007ff 001082c2 02058021 24f307ff 00139ac2 0c000046 27a4002c
3c010000 8c323174 8fa4002c 0c000048 00000000 0c000060 2e750029 16a00004
00000000 2e680009 11000002 24140008 0260a021 02002021 02802821 02203021
0c0000c7 02403821 24080001 14480015 00000000 0c0000cd 00002021 14400014
24080002 0c000123 00000000 304200ff 24080001 14480012 24080003 16a00007
02749823 0c00008f 240407d0 02148021 001442c0 1660ffe3 02288821 1000000d
00008021 0c00008f 24042710 24080001 01008021 0c00018d 24040008 02004021
01008021 3c010000 8c243134 0c0000a0 00000000 02001021 8fbf0024 8fb50028
8fb40020 8fb3001c 8fb20018 8fb10014 8fb00010 03e00008 27bd0030
"""


def patch_module(original):
    if hashlib.sha256(original).hexdigest() != MODULE_SHA256:
        raise ValueError("CDVDACCS.IRX does not match the stock SLPM-66301 module")

    words = [int(word, 16) for word in PACED_WORDS.split()]
    code = struct.pack(f"<{len(words)}I", *words)
    if len(code) != END - START:
        raise ValueError("Unexpected paced routine size")
    relocated_data = {0x3C010000: 5, 0x8C323174: 6, 0x8C243134: 6}
    new_relocations = []
    for address, word in enumerate(words, START // 4):
        relocation = 4 if word >> 26 == 3 else relocated_data.get(word)
        if relocation is not None:
            new_relocations.append((address * 4, relocation))

    patched = bytearray(original)
    patched[TEXT + START:TEXT + END] = code
    old_relocations = [
        pos for pos in range(REL_TEXT, REL_TEXT + REL_SIZE, 8)
        if START <= disc.uint32(original, pos) < END
    ]
    if len(old_relocations) != len(new_relocations):
        raise ValueError("Unexpected number of CDVDACCS relocations")
    for pos, entry in zip(old_relocations, new_relocations):
        struct.pack_into("<II", patched, pos, *entry)
    return patched


def build(source, output):
    with source.open("rb") as original:
        original.seek(0, 2)
        if original.tell() != disc.EXPECTED_ISO_LEN:
            raise ValueError("Expected a full-size Japanese retail or Ibara Complete ISO")
        _, _, root = disc.read_root(original)
        iop = next((rec for rec in root if rec["name"] == b"IOP" and rec["flags"] & 2), None)
        if not iop or not 0 < iop["size"] <= disc.SECTOR:
            raise ValueError("Unexpected IOP directory")
        directory = disc.read_at(original, iop["lba"] * disc.SECTOR, iop["size"])
        pos = 0
        while pos < len(directory) and directory[pos]:
            rec = disc.parse_record(directory, pos)
            if rec["name"] == b"CDVDACCS.IRX;1" and not rec["flags"] & 2:
                break
            pos += rec["record_bytes"]
        else:
            raise ValueError("IOP/CDVDACCS.IRX was not found")
        if rec["size"] != MODULE_SIZE:
            raise ValueError("Unexpected CDVDACCS.IRX file size")
        offset = rec["lba"] * disc.SECTOR
        module = patch_module(disc.read_at(original, offset, MODULE_SIZE))

        original.seek(0)
        zeros = bytes(4 * 1024 * 1024)
        with output.open("x+b") as target:
            try:
                for block in iter(lambda: original.read(len(zeros)), b""):
                    if block == zeros:
                        target.seek(len(block), 1)
                    else:
                        target.write(block)
                target.truncate()
                target.seek(offset)
                target.write(module)
                if disc.read_at(target, offset, len(module)) != module:
                    raise OSError("Could not verify the patched CDVDACCS.IRX")
            except BaseException:
                target.close()
                output.unlink(missing_ok=True)
                raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Japanese retail or patched Ibara ISO")
    parser.add_argument("--output", type=Path, required=True, help="new ISO to create")
    args = parser.parse_args()
    try:
        build(args.source, args.output)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Created {args.output}")


if __name__ == "__main__":
    main()
