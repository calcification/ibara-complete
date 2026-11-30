#!/usr/bin/env python3
"""Make a new Ibara ISO with shorter large disc commands for the MMCE hardware test."""

import argparse
import hashlib
from pathlib import Path
import struct

SECTOR = 2048
ISO_SIZE = 3932848128
ROOT_LBA = 261
ROOT_SIZE = 570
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


def read_at(file, offset, size):
    file.seek(offset)
    data = file.read(size)
    if len(data) != size:
        raise ValueError(f"Short ISO read at 0x{offset:X}")
    return data


def read_extent(record):
    lba, size = struct.unpack_from("<I4xI", record, 2)
    if (lba, size) != struct.unpack_from(">I4xI", record, 6):
        raise ValueError("ISO directory extent does not match in both byte orders")
    return lba, size


def find_record(data, name, *, directory):
    pos = 0
    while pos < len(data) and data[pos]:
        length = data[pos]
        record = data[pos:pos + length]
        if len(record) != length or length < 34 or 33 + record[32] > length:
            raise ValueError("Invalid ISO directory record")
        if bool(record[25] & 2) == directory and record[33:33 + record[32]] == name:
            return read_extent(record)
        pos += length
    raise ValueError(f"ISO directory entry {name.decode('ascii')} was not found")


def module_offset(file):
    pvd = read_at(file, 16 * SECTOR, SECTOR)
    if pvd[:7] != b"\x01CD001\x01" or struct.unpack_from("<I", pvd, 80)[0] * SECTOR != ISO_SIZE:
        raise ValueError("Unexpected ISO9660 volume")
    if read_extent(pvd[156:190]) != (ROOT_LBA, ROOT_SIZE):
        raise ValueError("Unexpected ISO root directory")
    root = read_at(file, ROOT_LBA * SECTOR, SECTOR)
    if any(root[ROOT_SIZE:]):
        raise ValueError("Unexpected data after the ISO root directory")
    iop_lba, iop_size = find_record(root[:ROOT_SIZE], b"IOP", directory=True)
    if not 0 < iop_size <= SECTOR:
        raise ValueError("Unexpected IOP directory size")
    iop = read_at(file, iop_lba * SECTOR, iop_size)
    lba, size = find_record(iop, b"CDVDACCS.IRX;1", directory=False)
    if size != MODULE_SIZE:
        raise ValueError("Unexpected CDVDACCS.IRX file size")
    return lba * SECTOR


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
        if START <= struct.unpack_from("<I", original, pos)[0] < END
    ]
    if len(old_relocations) != len(new_relocations):
        raise ValueError("Unexpected number of CDVDACCS relocations")
    for pos, entry in zip(old_relocations, new_relocations):
        struct.pack_into("<II", patched, pos, *entry)
    return patched


def build(source, output):
    with source.open("rb") as original:
        original.seek(0, 2)
        if original.tell() != ISO_SIZE:
            raise ValueError("Expected a full-size Japanese retail or Ibara Complete ISO")
        offset = module_offset(original)
        module = patch_module(read_at(original, offset, MODULE_SIZE))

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
                if read_at(target, offset, len(module)) != module:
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
