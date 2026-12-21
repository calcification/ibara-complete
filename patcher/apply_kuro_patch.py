#!/usr/bin/env python3
"""Ibara KURO patcher: turns your own 'Ibara (Japan).iso' (SLPM-66301) into the Ibara KURO disc.

    python3 apply_kuro_patch.py "Ibara (Japan).iso" "Ibara KURO.iso" --ibara-rom ibara.zip [--bl-rom ibarablk.zip]

--ibara-rom (required): your own complete Ibara arcade ROM set (MAME's ibara.zip, or the folder holding its ROMs).
ARCADE MODE's arcade parity (OPTION > GAME SETTING > GAME LOGIC ARCADE) reads facts from the arcade program that the patch does
not carry, and every file of the set is checked.
--rom FILE: either set; which one is told from its contents (the .bat passes every dropped .zip this way).

--ibarao-rom (optional): MAME's ibarao.zip, the 2005 program (ibarao_u4), for GAME LOGIC ARCADE '05. Not needed when
ibara.zip holds it (a merged set) or ibarao.zip lies next to ibara.zip. Without it ARCADE '05 starts each game with
ibara's boot residue.

--bl-rom: your own complete Ibara Kuro Black Label arcade ROM set (MAME's ibarablk.zip, or the folder holding its
ROMs). NOIR MODE, the Black Label mode, is built only with it: its ship select, RANK bar and select theme come from
those ROMs, and every file of the set is checked. Without it the new ISO has Arcade and Arrange with this project's
changes, and Mode Select stays as on the retail disc.

Windows: drag your ISO and ibara.zip (and ibarablk.zip for NOIR MODE) onto apply_kuro_patch.bat together.
Needs only Python 3.8+ (no extra packages) and ~3.7 GB of free disk space. Your ISO is only read.

The patch (ibara_kuro.patch, next to this script) holds this project's changes and copy instructions; every
game byte comes from your disc. The result is checked against the SHA-256 of the disc the patch was made from.
"""
import hashlib
import json
import shutil
import struct
import sys
import zipfile
import zlib
from pathlib import Path

import bl_music  # noqa: E402 (patcher/ is on sys.path when run as a script)
import teresa_art  # noqa: E402
import bl_hud  # noqa: E402
import bl_rank  # noqa: E402

MAGIC = b"IBKPATCH1\0"
HERE = Path(__file__).resolve().parent


def read_patch(path):
    raw = path.read_bytes()
    if not raw.startswith(MAGIC):
        raise SystemExit(f"{path} is not an Ibara KURO patch")
    body = zlib.decompress(raw[len(MAGIC):])
    src_size, dst_size = struct.unpack_from("<QQ", body, 0)
    src_md5, dst_sha = body[16:32].hex(), body[32:64].hex()
    p = 64
    n = body[p]
    note = body[p + 1:p + 1 + n].decode(errors="replace")
    p += 1 + n
    count, = struct.unpack_from("<I", body, p)
    p += 4
    records = []
    for _ in range(count):
        at, length, nops = struct.unpack_from("<QII", body, p)
        p += 16
        ops = []
        for _ in range(nops):
            kind = body[p]
            if kind == 0:
                src, ln = struct.unpack_from("<QI", body, p + 1)
                ops.append((0, src, ln))
                p += 13
            else:
                ln, = struct.unpack_from("<I", body, p + 1)
                ops.append((1, body[p + 5:p + 5 + ln]))
                p += 5 + ln
        records.append((at, length, ops))
    return src_size, dst_size, src_md5, dst_sha, note, records


# Black Label RANK bar art (research/phase19): 80 x 14 pixels in the ibarablk_u2 NAND dump, big-endian 16-bit,
# screen pixel (x, y) at BL_ART_BASE + x * 512 - y * 2. Written row-major (big-endian words) after BL_ART_TAG.
BL_U2_SIZE = 138_412_032
BL_U2_CRC = 0x5E46BE44
BL_ART_BASE = 0x06D269F0
BL_ART_W, BL_ART_H = 80, 14
BL_ART_TAG = b"BLRANKBAR-ART-01"


def read_bl_art(path, data=None):
    """The bar's 2,240 art bytes from the user's ibarablk ROM (zip or the u2 file), checked by size and CRC."""
    if data is None:
        data = read_bl_rom(path)
    out = bytearray()
    for y in range(BL_ART_H):
        for x in range(BL_ART_W):
            out += data[BL_ART_BASE + x * 512 - y * 2:BL_ART_BASE + x * 512 - y * 2 + 2]
    return bytes(out)


def inject_bl_art(iso, at, art):
    """Write the art after the tag found at ISO offset `at`."""
    with open(iso, "r+b") as f:
        f.seek(at + len(BL_ART_TAG))
        f.write(art)


# Black Label select screen (research/phase20): ten 256 x 128 PSMCT16 texture pages (select screen, players 1 and 2; in-game page 5 and the rank glow pages 8-9) after SELECT_TAG in the
# executable's art segment, assembled from the ROM's blitter images as described by bl_select_atlas.json.
SELECT_TAG = b"BLSELECT-ART-01\0"
SELECT_ON = b"BLSELECT-ART-ON\0"
SELECT_PAGES = 10


def build_select_pages(rom_data, atlas):
    rects = atlas["rects"]
    pages = bytearray(SELECT_PAGES * 0x10000)

    def pixel(x, y):
        for dx, dy, w, h, off in reversed(rects):
            if dx <= x < dx + w and dy <= y < dy + h:
                return struct.unpack_from(">H", rom_data, off + ((y - dy) * w + (x - dx)) * 2)[0]
        return 0
    for sx, sy, w, h, page, px, py in atlas["sprites"]:
        for i in range(w):          # screen row i = blitter column sx + w - 1 - i
            for j in range(h):      # screen column j = blitter row sy + j
                v = pixel(sx + w - 1 - i, sy + j)
                c = (v & 0x8000) | (v & 31) << 10 | (v & 0x3E0) | ((v >> 10) & 31)
                struct.pack_into("<H", pages, page * 0x10000 + ((py + i) * 256 + px + j) * 2, c)
    return bytes(pages)


# Black Label title background (ps2/hooks/bl_title.c, research/phase57): three 256 x 128 PSMCT16 pages after TITLE_TAG
# in the executable's title segment, from the ROM's blitter images as described by bl_title_atlas.json. TITLE_ON and a
# checksum of the pages replace the tag; the executable shows the retail titles unless both are there.
TITLE_TAG = b"BLTITLE-ART-01\0\0"
TITLE_PAGES = 3


def build_title_pages(rom_data, atlas):
    fx, fy, fw, _fh = atlas["frame"]
    rects = atlas["rects"]
    pages = bytearray(TITLE_PAGES * 0x10000)

    def pixel(x, y):
        for dx, dy, w, h, off in reversed(rects):
            if dx <= x < dx + w and dy <= y < dy + h:
                return struct.unpack_from(">H", rom_data, off + ((y - dy) * w + (x - dx)) * 2)[0]
        return 0
    for at, sx, sy, w, h in atlas["ops"]:
        for k in range(w):
            r = fx + fw - 1 - (at + k)  # screen row
            for j in range(h):
                v = pixel(sx + k, sy + j)
                c = (v & 0x8000) | (v & 31) << 10 | (v & 0x3E0) | ((v >> 10) & 31)
                struct.pack_into("<H", pages, (r // 128) * 0x10000 + ((r % 128) * 256 + j) * 2, c)
    return bytes(pages)


def title_on(pages):
    total = 0
    for (w,) in struct.iter_unpack("<I", pages):
        total = ((total << 1 | total >> 31) + w) & 0xFFFFFFFF
    return b"BLTITLE-ON\0\0" + struct.pack("<I", total)


def inject_bl_title(iso, at, pages):
    with open(iso, "r+b") as f:
        f.seek(at)
        f.write(title_on(pages))
        f.write(pages)


# MAME's ibarablk set: every file must be present and intact, although the patch reads only u2, u23 and u24.
BL_SET = (("ibarablk_u4", 0x200000, 0xEE1F1F77),   # program
          ("ibarablk_u2", BL_U2_SIZE, BL_U2_CRC),  # graphics (NAND)
          ("u23", 0x400000, 0xA436BB22),           # sound
          ("u24", 0x400000, 0xD11AB6B6))           # sound


def check_bl_set(path):
    """Check the whole ibarablk set (a MAME zip, or a folder or file inside one with the ROMs side by side) by size and
    CRC, matching files by content rather than name. Stops naming every missing or damaged ROM."""
    path = Path(path)
    found = {}
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                found.setdefault((i.file_size, i.CRC), i.filename)
    else:
        folder = path if path.is_dir() else path.parent
        for f in sorted(folder.iterdir()):
            if f.is_file() and f.stat().st_size in {size for _n, size, _c in BL_SET}:
                found.setdefault((f.stat().st_size, zlib.crc32(f.read_bytes())), f.name)
    missing = [f"{name} ({size:,} bytes, CRC {crc:08x})" for name, size, crc in BL_SET if (size, crc) not in found]
    if missing:
        raise SystemExit(f"{path}: not a complete Ibara Kuro Black Label ROM set (MAME ibarablk). Missing or "
                         "damaged:\n  " + "\n  ".join(missing))


# MAME's ibara set (the original Ibara, 2005/03/22 master): every file must be present and intact.
IBARA_U4_SIZE, IBARA_U4_CRC = 0x200000, 0xD5FB6657
IBARAO_U4_CRC = 0x8E6C155D  # MAME ibarao: the 2005 program (GAME LOGIC ARCADE '05, research/phase61)
IBARA_SET = (("ibara_u4", IBARA_U4_SIZE, IBARA_U4_CRC),  # program
             ("u2", 0x8400000, 0x55840976),               # graphics (NAND)
             ("u23", 0x400000, 0xEE5E585D),               # sound
             ("u24", 0x400000, 0xF0AA3CB6))               # sound

# RNG ARCADE's background grids (ps2/hooks/rng_arcade.c, research/phase49 "Update 1118", "Update 1369"): the arcade's
# grids 0x0C221068 (cover) and 0x0C393084 (depth), each 8 layers x 16 columns x 16 rows of words, keep in rows 10-15
# the program bytes the boot loader copied there through the flash mirror (flash offsets 0x021068 and 0x193084 on). The
# hook holds which of those words are nonzero, a bit per row for each grid, layer and column (256 bytes), after
# GRID_TAG; the patch carries zeros there. The same copy fills the arcade's bullets (0x0C27E0FC, 256 x 0x54, flash
# 0x07E0FC on): the next 256 bytes hold each bullet's +0x51, the emitters' fire counter, which no spawn clears
# (research/phase55 "Stage 4, update 914"). The last 96 bytes hold the list-B shots' +0x30 (0x0C21F8A0, 96 x 0x34,
# flash 0x01F8A0 on), their spark counter, which no shot spawn clears (research/phase55 "Stage 1, update 5784").
# Then the 192 enemies' +0x98 (0x0C26CD40, 192 x 0xB4, flash 0x06CD40 on), the type-10 re-aim counter, which no
# spawn clears (the boot leaves slots 0..3 at zero), and the second player's position, +0x10 and +0x14 of its record
# (0x0C283A14, flash 0x083A14 on), which an idle second player keeps (research/phase56, run 1 update 1,620). Last, the
# enemies' +0x86 as big-endian halfwords, the turrets' aim angle, which no spawn sets (research/phase56, update 25,933),
# and their +0x8A, type 0x41's orbit angle (run 5, update 57,364). Then the 256 0x50 shots' +0x4C and +0x4E as
# big-endian halfwords (0x0C217A04, flash 0x017A04 on), a type D pod's second and third shot angles, which its spawn
# does not set (research/phase56, run 5 update 12,964).
GRID_TAG = b"IBARA-GRID-08\0\0\0"
GRID_FLASH = (0x021068, 0x193084)
BULLET_FLASH, BULLET_STRIDE = 0x07E0FC, 0x54
SHOTB_FLASH, SHOTB_STRIDE, SHOTB_COUNT = 0x01F8A0, 0x34, 96
ENEMY_FLASH, ENEMY_STRIDE, ENEMY_COUNT, ENEMY_BOOT_USED = 0x06CD40, 0xB4, 192, 4
P2_POS_FLASH = 0x083794 + 0x280 + 0x10
SHOTC_FLASH, SHOTC_STRIDE, SHOTC_COUNT = 0x017A04, 0x50, 256
# ARCADE '05: the same bytes from ibarao_u4, whose data lies 0x30 later (every slot 0x30 on), after GRID05_TAG; the
# patcher sets the tag's last byte to 1 when it writes them (ps2/hooks/rng_arcade.c grid_residue05)
GRID05_TAG = b"IBARA-GRIDO-01\0\0"
IBARAO_SHIFT = 0x30
GRID_SIZE = 512 + SHOTB_COUNT + ENEMY_COUNT + 8 + 4 * ENEMY_COUNT + 4 * SHOTC_COUNT


def _rom_files(path, sizes):
    """(size, crc) -> name for the files of a MAME zip, or of the folder holding the given file or folder."""
    path = Path(path)
    found = {}
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                found.setdefault((i.file_size, i.CRC), i.filename)
    elif path.exists():
        folder = path if path.is_dir() else path.parent
        for f in sorted(folder.iterdir()):
            if f.is_file() and f.stat().st_size in sizes:
                found.setdefault((f.stat().st_size, zlib.crc32(f.read_bytes())), f.name)
    return found


def _rom_file(path, size, crc):
    path = Path(path)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            i = next(i for i in z.infolist() if i.file_size == size and i.CRC == crc)
            with z.open(i) as f:
                return f.read()
    folder = path if path.is_dir() else path.parent
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.stat().st_size == size:
            data = f.read_bytes()
            if zlib.crc32(data) == crc:
                return data
    raise SystemExit(f"{path}: ROM of {size:,} bytes, CRC {crc:08x} not found")


def check_ibara_set(path):
    """Check the whole ibara set by size and CRC, matching files by content. Stops naming every missing ROM."""
    found = _rom_files(path, {size for _n, size, _c in IBARA_SET})
    missing = [f"{name} ({size:,} bytes, CRC {crc:08x})" for name, size, crc in IBARA_SET if (size, crc) not in found]
    if missing:
        raise SystemExit(f"{path}: not a complete Ibara arcade ROM set (MAME ibara). Missing or damaged:\n  " +
                         "\n  ".join(missing))


def read_ibara_program(path):
    """ibara_u4 from a complete ibara set (check_ibara_set)."""
    check_ibara_set(path)
    return _rom_file(path, IBARA_U4_SIZE, IBARA_U4_CRC)


def read_ibarao_program(*paths):
    """ibarao_u4 from the first of the given sets (or folders) that holds it, else from an ibarao.zip next to one of
    them; None when none has it."""
    tries = []
    for path in paths:
        if path:
            path = Path(path)
            tries += [path, (path if path.is_dir() else path.parent) / "ibarao.zip"]
    for path in tries:
        if path.exists() and (IBARA_U4_SIZE, IBARAO_U4_CRC) in _rom_files(path, {IBARA_U4_SIZE}):
            return _rom_file(path, IBARA_U4_SIZE, IBARAO_U4_CRC)
    return None


def inject_grid05(iso, at, program05):
    """ARCADE '05's residue from ibarao_u4 after GRID05_TAG, and the tag's last byte set to 1."""
    with open(iso, "r+b") as f:
        f.seek(at + len(GRID05_TAG) - 1)
        f.write(b"\x01" + grid_residue(program05, IBARAO_SHIFT))


def find_tag(iso, tag):
    """The offset of tag in the image file, or None."""
    at, pos = None, 0
    with open(iso, "rb") as f:
        while at is None:
            chunk = f.read(1 << 26)
            if not chunk:
                break
            k = chunk.find(tag)
            if k >= 0:
                at = pos + k
            pos += len(chunk) - 16
            f.seek(pos)
    return at


def grid_residue(program, shift=0):
    """GRID_TAG's GRID_SIZE bytes from ibara_u4: the 256-byte nonzero mask of the two grids' rows 10-15, the 256
    bullets' +0x51, the 96 list-B shots' +0x30, the 192 enemies' +0x98, P2's position, the enemies' +0x86 and their +0x8A, the 0x50 shots' +0x4C and +0x4E (ibara_u4 swaps the bytes of each
    halfword). shift: IBARAO_SHIFT for ibarao_u4."""
    out = bytearray(GRID_SIZE)
    for g, base in enumerate(GRID_FLASH):
        for lc in range(128):
            for r in range(6):
                a = base + shift + 4 * (lc * 16 + 10 + r)
                if any(program[a:a + 4]):
                    out[g * 128 + lc] |= 1 << r
    for i in range(256):
        out[256 + i] = program[(BULLET_FLASH + shift + i * BULLET_STRIDE + 0x51) ^ 1]
    for i in range(SHOTB_COUNT):
        out[512 + i] = program[(SHOTB_FLASH + shift + i * SHOTB_STRIDE + 0x30) ^ 1]
    k = 512 + SHOTB_COUNT
    for i in range(ENEMY_BOOT_USED, ENEMY_COUNT):
        out[k + i] = program[(ENEMY_FLASH + shift + i * ENEMY_STRIDE + 0x98) ^ 1]
    for i in range(8):
        out[k + ENEMY_COUNT + i] = program[(P2_POS_FLASH + shift + i) ^ 1]
    k += ENEMY_COUNT + 8
    for i in range(ENEMY_BOOT_USED, ENEMY_COUNT):
        for b in range(2):
            out[k + 2 * i + b] = program[(ENEMY_FLASH + shift + i * ENEMY_STRIDE + 0x86 + b) ^ 1]
            out[k + 2 * ENEMY_COUNT + 2 * i + b] = program[(ENEMY_FLASH + shift + i * ENEMY_STRIDE + 0x8A + b) ^ 1]
    k += 4 * ENEMY_COUNT
    for i in range(SHOTC_COUNT):
        for b in range(4):
            out[k + 4 * i + b] = program[(SHOTC_FLASH + shift + i * SHOTC_STRIDE + 0x4C + b) ^ 1]
    return bytes(out)


def inject_grid(iso, at, mask):
    with open(iso, "r+b") as f:
        f.seek(at + len(GRID_TAG))
        f.write(mask)


def rom_kind(path):
    """'ibara' or 'blk' from what the set holds (its program ROM), or None."""
    found = _rom_files(path, {IBARA_U4_SIZE})
    if (IBARA_U4_SIZE, IBARA_U4_CRC) in found:
        return "ibara"
    if (IBARA_U4_SIZE, IBARAO_U4_CRC) in found:
        return "ibarao"
    if (BL_SET[0][1], BL_SET[0][2]) in found:
        return "blk"
    return None


def read_bl_rom(path):
    """The whole ibarablk_u2 from a complete ibarablk set (check_bl_set)."""
    path = Path(path)
    check_bl_set(path)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            i = next(i for i in z.infolist() if i.file_size == BL_U2_SIZE and i.CRC == BL_U2_CRC)
            with z.open(i) as f:
                return f.read()
    folder = path if path.is_dir() else path.parent
    for f in sorted(folder.iterdir()):
        if f.is_file() and f.stat().st_size == BL_U2_SIZE:
            data = f.read_bytes()
            if zlib.crc32(data) == BL_U2_CRC:
                return data
    raise SystemExit(f"{path}: ibarablk_u2 not found")


def read_bl_program(path):
    """ibarablk_u4 from a complete ibarablk set (check_bl_set)."""
    check_bl_set(path)
    return _rom_file(path, BL_SET[0][1], BL_SET[0][2])


def inject_bl_rank(iso, at, rom_data, u4):
    """NOIR MODE's ranking (bl_rank.py): False if the program is not the revision its addresses are for."""
    block = bl_rank.build_block(rom_data, u4, json.loads((HERE / "bl_rank_atlas.json").read_text()))
    if block is None:
        return False
    bl_rank.inject(iso, at, block)
    return True


def inject_bl_hud(iso, at, rom_data):
    """NOIR MODE's in-game HUD (bl_hud.py): one page of Black Label's HUD sprites."""
    bl_hud.inject(iso, at, bl_hud.build_page(rom_data, json.loads((HERE / "bl_hud_atlas.json").read_text())))


def inject_bl_select(iso, at, pages):
    with open(iso, "r+b") as f:
        f.seek(at)
        f.write(SELECT_ON)
        f.write(pages)


def digest(path, algo, label):
    h = hashlib.new(algo)
    size = path.stat().st_size
    done = 0
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            h.update(chunk)
            done += len(chunk)
            if done % (1 << 28) < (1 << 22):
                print(f"\r    {label} {done * 100 // size:3d}%", end="", flush=True)
    print(f"\r    {label} 100%")
    return h.hexdigest()


def main(argv):
    rom = ibara = ibarao = None
    rest = []
    k = 0
    while k < len(argv):
        if argv[k] in ("--bl-rom", "--ibara-rom", "--ibarao-rom", "--rom"):
            if k + 1 >= len(argv):
                print(__doc__)
                return 2
            flag, value = argv[k], argv[k + 1]
            if flag == "--rom":
                kind = rom_kind(value)
                if kind is None:
                    raise SystemExit(f"{value}: neither the Ibara (ibara.zip) nor the Black Label (ibarablk.zip) "
                                     "arcade ROM set")
                flag = {"ibara": "--ibara-rom", "ibarao": "--ibarao-rom"}.get(kind, "--bl-rom")
            if flag == "--ibara-rom":
                ibara = value
            elif flag == "--ibarao-rom":
                ibarao = value
            else:
                rom = value
            k += 2
        else:
            rest.append(argv[k])
            k += 1
    argv = rest
    if len(argv) not in (2, 3):
        print(__doc__)
        return 2
    if not ibara:
        raise SystemExit("Needs your own Ibara arcade ROM set: add --ibara-rom ibara.zip (MAME's ibara set). "
                         "ARCADE MODE's arcade parity reads it.")
    program = read_ibara_program(ibara)  # stops unless the whole ibara set is there
    program05 = read_ibarao_program(ibarao, ibara)
    if ibarao and program05 is None:
        raise SystemExit(f"{ibarao}: no ibarao_u4 (CRC {IBARAO_U4_CRC:08x}) in it")
    source = Path(argv[0])
    output = Path(argv[1])
    patch = Path(argv[2]) if len(argv) == 3 else HERE / ("ibara_kuro.patch" if rom else "ibara_base.patch")
    rom_data = read_bl_rom(rom) if rom else None  # stops unless the whole ibarablk set is there
    art = read_bl_art(rom, rom_data) if rom else None
    if output.exists():
        raise SystemExit(f"{output} already exists; choose a new name")
    src_size, dst_size, src_md5, dst_sha, note, records = read_patch(patch)
    if dst_size > src_size:  # project rule: the disc image never grows
        raise SystemExit(f"patch would grow the disc ({dst_size:,} > {src_size:,} bytes); refusing")
    print(f"Ibara KURO patch: {note}")
    print("1/3 checking your ISO ...")
    if source.stat().st_size != src_size or digest(source, "md5", "MD5") != src_md5:
        raise SystemExit("This is not the retail Japanese 'Ibara (Japan).iso' (SLPM-66301, MD5 " + src_md5 + ").")
    print("2/3 writing the new ISO ...")
    shutil.copyfile(source, output)
    art_at = sel_at = mus_at = grid_at = grid05_at = title_at = rank_at = hud_at = teresa_at = None
    other_grid = False
    with source.open("rb") as src, output.open("r+b") as out:
        out.truncate(dst_size)
        for at, length, ops in records:
            buf = bytearray()
            for op in ops:
                if op[0] == 0:
                    src.seek(op[1])
                    buf += src.read(op[2])
                else:
                    buf += op[1]
            if len(buf) != length:
                raise SystemExit("patch is damaged (record length mismatch)")
            out.seek(at)
            out.write(buf)
            k = buf.find(BL_ART_TAG)
            if k >= 0:
                art_at = at + k
            k = buf.find(SELECT_TAG)
            if k >= 0:
                sel_at = at + k
            k = buf.find(TITLE_TAG)
            if k >= 0:
                title_at = at + k
            k = buf.find(bl_rank.RANK_TAG)
            if k >= 0:
                rank_at = at + k
            k = buf.find(bl_hud.HUD_TAG)
            if k >= 0:
                hud_at = at + k
            k = buf.find(bl_music.MUSIC_TAG)
            if k >= 0:
                mus_at = at + k
            k = buf.find(teresa_art.TERESA_TAG)
            if k >= 0:
                teresa_at = at + k
            k = buf.find(GRID05_TAG)
            if k >= 0:
                grid05_at = at + k
            k = buf.find(GRID_TAG)
            if k >= 0:
                grid_at = at + k
            elif buf.find(b"IBARA-GRID-") >= 0:
                other_grid = True
    print("3/3 verifying ...")
    if digest(output, "sha256", "SHA-256") != dst_sha:
        output.unlink()
        raise SystemExit("Verification failed; the output was deleted. Re-download the patch and try again.")
    if grid_at is None:
        output.unlink()
        if other_grid:
            raise SystemExit("The patch and apply_kuro_patch.py are from different versions; the output was deleted. "
                             "Download the whole patcher folder from one commit and try again.")
        raise SystemExit("This patch has no place for the arcade's cover grid; the output was deleted.")
    inject_grid(output, grid_at, grid_residue(program))
    print("Arcade parity data read from your Ibara ROM set.")
    if grid05_at is not None and program05 is not None:
        inject_grid05(output, grid05_at, program05)
        print("GAME LOGIC ARCADE '05 data read from your ibarao program ROM.")
    elif grid05_at is not None:
        print("Note: no ibarao program ROM (ibarao.zip); GAME LOGIC ARCADE '05 starts each game with ibara's boot "
              "residue. Add --ibarao-rom ibarao.zip for the 2005 board's.")
    if art and art_at is not None:
        inject_bl_art(output, art_at, art)
        print("Black Label RANK bar artwork copied from your ROM.")
    if rom_data and sel_at is not None:
        atlas = json.loads((HERE / "bl_select_atlas.json").read_text())
        inject_bl_select(output, sel_at, build_select_pages(rom_data, atlas))
        print("Black Label select screen artwork copied from your ROM.")
        if title_at is not None:
            inject_bl_title(output, title_at, build_title_pages(rom_data, json.loads((HERE / "bl_title_atlas.json").read_text())))
            print("Black Label title screen artwork copied from your ROM.")
        if rank_at is not None:
            if inject_bl_rank(output, rank_at, rom_data, read_bl_program(rom)):
                print("Black Label ranking screen and default table copied from your ROM.")
            else:
                print("Note: your Black Label program ROM is not the expected revision; NOIR MODE's ranking uses its "
                      "plain screen.")
        if hud_at is not None:
            inject_bl_hud(output, hud_at, rom_data)
            print("Black Label in-game HUD artwork copied from your ROM.")
        sound = bl_music.read_sound_roms(rom)
        if sound and mus_at is not None:
            print("Converting Black Label's ship-select theme from your sound ROMs (about a minute) ...")
            entry = bl_music.inject_bl_music(output, mus_at, bl_music.select_theme_stream(*sound))
            print(f"Black Label ship-select theme added (archive entry {entry}).")
        elif not sound:
            print("No ship-select theme: your ROM set has no sound ROMs (u23 / u24).")
    elif art:
        print("Note: this patch has no place for the RANK bar artwork; it was not added.")
    if teresa_at is not None:
        figure, panels = teresa_art.inject_teresa(output, teresa_at, teresa_art.read_u2(ibara))
        print(f"Teresa Rose's arcade cut-in art copied from your Ibara ROM (archive entries {figure}, {panels}).")
    print(f"Done: {output}")
    if not rom:
        print("No NOIR MODE: it needs your own Ibara Kuro Black Label ROM set (--bl-rom ibarablk.zip).")
        return 0
    print("Boot it, press Start at the title, then choose the third row of Mode Select to enter Black Label.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
