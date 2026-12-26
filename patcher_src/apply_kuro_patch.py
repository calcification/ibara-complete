#!/usr/bin/env python3
"""Ibara KURO patcher: turns your own 'Ibara (Japan).iso' (SLPM-66301) into the Ibara KURO disc.

Put this file in one folder with your ISO and the arcade ROM sets you own, then double-click it or run

    python3 ibara_patcher.py

or name the files, in any order (a name that does not exist yet is the new ISO's):

    python3 ibara_patcher.py "Ibara (Japan).iso" ibara.zip ibarao.zip ibarablk.zip ["Ibara KURO.iso"]

Only the ISO is required. Each arcade ROM set (MAME's zip, or a folder with its files) adds what is made from it:

    ibarablk.zip   NOIR MODE and everything Black Label
    ibara.zip      GAME LOGIC: ARCADE '06 (the 2006 program)
    ibarao.zip     GAME LOGIC: ARCADE '05 (the 2005 program); also found inside a merged ibara.zip
    any set with its graphics ROM (ibara.zip or ibarablk.zip)   TERESA ROSE: ARCADE

Files are told apart by what is in them, not by name. Without any set the disc still has the slowdown, video and
CONFIG options. Needs only Python 3.8 or later and ~3.7 GB of free disk space. Your own files are only read.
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

try:
    from patcher_data import DATA  # ibara_patcher.py: the atlases and patches it carries (scripts/build_patcher.py)
except ImportError:
    DATA = None

MAGIC = b"IBKPATCH1\0"


def resource(name):
    """The bytes of an atlas or patch: from the one-file patcher, or next to this source file."""
    return DATA[name] if DATA is not None else (Path(__file__).resolve().parent / name).read_bytes()


def atlas(name):
    return json.loads(resource(name))


def read_patch(path):
    """path: a patch file, or the name of one of our own."""
    raw = path.read_bytes() if isinstance(path, Path) else resource(path)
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


def read_bl_art(data):
    """The bar's 2,240 art bytes from ibarablk_u2."""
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


class Roms:
    """The arcade ROMs found in the given MAME zips, folders or files, by size and CRC."""

    def __init__(self, paths):
        self.at, self.known = {}, set()
        names = dict([((s, c), "blk " + n) for n, s, c in BL_SET] + [((s, c), "ibara " + n) for n, s, c in IBARA_SET] +
                     [((IBARA_U4_SIZE, IBARAO_U4_CRC), "ibarao ibarao_u4")])
        for path in paths:
            hits = [k for k in _rom_files(path, {size for size, _crc in names}) if k in names]
            if hits:
                self.known.add(Path(path))
            for k in hits:
                self.at.setdefault(k, path)

    def has(self, size, crc):
        return (size, crc) in self.at

    def read(self, size, crc):
        """The ROM's bytes, or None when no given set holds it."""
        return _rom_file(self.at[size, crc], size, crc) if (size, crc) in self.at else None

    @property
    def logic06(self):
        return self.has(IBARA_U4_SIZE, IBARA_U4_CRC)

    @property
    def logic05(self):
        return self.has(IBARA_U4_SIZE, IBARAO_U4_CRC)

    @property
    def noir(self):
        """The whole Black Label set is here. Part of it stops the patcher, naming what is missing."""
        have = [self.has(size, crc) for _n, size, crc in BL_SET]
        if any(have) and not all(have):
            raise SystemExit("Your Ibara Kuro Black Label ROM set (MAME ibarablk) is not complete. Missing or damaged:"
                             "\n  " + "\n  ".join(f"{n} ({size:,} bytes, CRC {crc:08x})" for (n, size, crc), h in
                                                  zip(BL_SET, have) if not h))
        return all(have)

    @property
    def teresa(self):
        return self.has(*IBARA_SET[1][1:]) or self.has(BL_U2_SIZE, BL_U2_CRC)

    def teresa_u2(self):
        """(graphics ROM, how far its art lies from ibara u2's offsets): the two boards' ROMs hold the same pictures."""
        data = self.read(*IBARA_SET[1][1:])
        return (data, 0) if data else (self.read(BL_U2_SIZE, BL_U2_CRC), teresa_art.BL_SHIFT)


def read_ibara_program(path):
    """ibara_u4 from a set that holds it (for the project's tools)."""
    data = Roms([path]).read(IBARA_U4_SIZE, IBARA_U4_CRC)
    if data is None:
        raise SystemExit(f"{path}: no ibara_u4 ({IBARA_U4_SIZE:,} bytes, CRC {IBARA_U4_CRC:08x}) in it, or a damaged one")
    return data


def read_ibarao_program(*paths):
    """ibarao_u4 from the first of the given sets (or folders) that holds it, else from an ibarao.zip next to one of
    them; None when none has it (for the project's tools)."""
    paths = [Path(p) for p in paths if p]
    more = [(p if p.is_dir() else p.parent) / "ibarao.zip" for p in paths]
    return Roms(paths + [p for p in more if p.exists()]).read(IBARA_U4_SIZE, IBARAO_U4_CRC)


def inject_grid05(iso, at, program05):
    """ARCADE '05's residue from ibarao_u4 after GRID05_TAG, and the tag's last byte set to 1."""
    with open(iso, "r+b") as f:
        f.seek(at + len(GRID05_TAG) - 1)
        f.write(b"\x01" + grid_residue(program05, IBARAO_SHIFT))


def find_tags(iso, tags):
    """{tag: its offset} for those of tags in the image file (the first of each)."""
    found, pos = {}, 0
    with open(iso, "rb") as f:
        while len(found) < len(tags):
            f.seek(pos)
            chunk = f.read(1 << 26)
            for tag in tags:
                k = chunk.find(tag) if tag not in found else -1
                if k >= 0:
                    found[tag] = pos + k
            if len(chunk) < 1 << 26:
                break
            pos += len(chunk) - 16
    return found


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
    """ARCADE '06's residue from ibara_u4 after GRID_TAG, and the tag's last byte set to 1 (game_options.c offers
    ARCADE '06 only then)."""
    with open(iso, "r+b") as f:
        f.seek(at + len(GRID_TAG) - 1)
        f.write(b"\x01" + mask)


def inject_bl_rank(iso, at, rom_data, u4):
    """NOIR MODE's ranking (bl_rank.py): False if the program is not the revision its addresses are for."""
    block = bl_rank.build_block(rom_data, u4, atlas("bl_rank_atlas.json"))
    if block is None:
        return False
    bl_rank.inject(iso, at, block)
    return True


def inject_bl_hud(iso, at, rom_data):
    """NOIR MODE's in-game HUD (bl_hud.py): one page of Black Label's HUD sprites."""
    bl_hud.inject(iso, at, bl_hud.build_page(rom_data, atlas("bl_hud_atlas.json")))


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


TAGS = (GRID_TAG, GRID05_TAG, BL_ART_TAG, SELECT_TAG, TITLE_TAG, bl_rank.RANK_TAG, bl_hud.HUD_TAG, bl_music.MUSIC_TAG,
        teresa_art.TERESA_TAG)


def add_roms(iso, roms, at):
    """Fill the new disc's empty slots (at: find_tags' result) from the arcade ROMs that are there. Every slot is
    independent; the game hides the choices whose slot stays empty."""
    def slot(tag):
        if tag not in at:
            raise SystemExit(f"The patch has no place for {tag.rstrip(bytes(1)).decode()}")
        return at[tag]
    if roms.logic06:
        inject_grid(iso, slot(GRID_TAG), grid_residue(roms.read(IBARA_U4_SIZE, IBARA_U4_CRC)))
        print("    GAME LOGIC ARCADE '06")
    if roms.logic05:
        inject_grid05(iso, slot(GRID05_TAG), roms.read(IBARA_U4_SIZE, IBARAO_U4_CRC))
        print("    GAME LOGIC ARCADE '05")
    if roms.noir:
        u2 = roms.read(BL_U2_SIZE, BL_U2_CRC)
        inject_bl_art(iso, slot(BL_ART_TAG), read_bl_art(u2))
        inject_bl_select(iso, slot(SELECT_TAG), build_select_pages(u2, atlas("bl_select_atlas.json")))
        inject_bl_title(iso, slot(TITLE_TAG), build_title_pages(u2, atlas("bl_title_atlas.json")))
        if not inject_bl_rank(iso, slot(bl_rank.RANK_TAG), u2, roms.read(*BL_SET[0][1:])):
            raise SystemExit("Black Label program ROM: not the revision bl_rank.py's addresses are for")
        inject_bl_hud(iso, slot(bl_hud.HUD_TAG), u2)
        print("    Black Label artwork; its ship-select theme takes about a minute ...")
        bl_music.inject_bl_music(iso, slot(bl_music.MUSIC_TAG),
                                 bl_music.select_theme_stream(roms.read(*BL_SET[2][1:]), roms.read(*BL_SET[3][1:])))
        print("    NOIR MODE")
    if roms.teresa:
        teresa_art.inject_teresa(iso, slot(teresa_art.TERESA_TAG), *roms.teresa_u2(), atlas("teresa_atlas.json"))
        print("    TERESA ROSE ARCADE")


def pick_files(argv):
    """(ISO, new ISO, ROM paths) from the command line, or from the folder this file is in when it names none."""
    old = ("--rom", "--ibara-rom", "--ibarao-rom", "--bl-rom")  # earlier versions' flags: the files say what they are
    given = [Path(a) for a in argv if a not in old]
    if not given:
        folder = Path(sys.argv[0]).resolve().parent
        given = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".zip")
        given += [p for p in sorted(folder.iterdir()) if p.suffix.lower() == ".iso" and p.name != "Ibara KURO.iso"
                  and p.stat().st_size == SOURCE_SIZE]
        if not any(p.suffix.lower() == ".iso" for p in given):
            raise SystemExit(f"No 'Ibara (Japan).iso' in {folder}. Put it there, with your ROM zips, and run this again.")
        ignore = True  # other zips in the folder are none of our business
    else:
        ignore = False
    isos = [p for p in given if p.is_file() and not zipfile.is_zipfile(p) and p.stat().st_size >= 1 << 30]
    new = [p for p in given if not p.exists()]
    roms = [p for p in given if p not in isos and p not in new]
    if not isos:
        raise SystemExit("Name your 'Ibara (Japan).iso'" + (f" (not found: {', '.join(map(str, new))})" if new else ""))
    if len(isos) > 1:
        raise SystemExit("Two disc images: " + ", ".join(map(str, isos)) + ". Name only the retail one; the new one must "
                         "not exist yet.")
    for p in new:
        if p.suffix.lower() == ".zip" or len(new) > 1:
            raise SystemExit(f"Not found: {', '.join(map(str, new))}")
    return isos[0], new[0] if new else isos[0].with_name("Ibara KURO.iso"), roms, ignore


SOURCE_SIZE = 3_932_848_128


def main(argv):
    if any(a in ("-h", "--help") for a in argv):
        print(__doc__)
        return 0
    source, output, paths, ignore = pick_files(argv)
    roms = Roms(paths)
    unknown = [p for p in paths if p not in roms.known]
    if unknown and not ignore:
        raise SystemExit(f"{', '.join(map(str, unknown))}: no Ibara, Ibara (2005) or Ibara Kuro Black Label arcade ROM in "
                         "it, or a damaged one.")
    if output.exists():
        raise SystemExit(f"{output} already exists; move it away or give another name")
    src_size, dst_size, src_md5, dst_sha, _note, records = read_patch("ibara_kuro.patch" if roms.noir else "ibara_base.patch")
    if dst_size > src_size:  # project rule: the disc image never grows
        raise SystemExit(f"patch would grow the disc ({dst_size:,} > {src_size:,} bytes); refusing")
    print(f"ISO: {source}\nOn the new disc, besides the slowdown, video and CONFIG options:")
    for on, what, need in ((roms.noir, "NOIR MODE (Black Label)", "ibarablk.zip"),
                           (roms.logic05, "GAME LOGIC ARCADE '05", "ibarao.zip"),
                           (roms.logic06, "GAME LOGIC ARCADE '06", "ibara.zip"),
                           (roms.teresa, "TERESA ROSE ARCADE", "ibara.zip or ibarablk.zip")):
        print(f"    [{'x' if on else ' '}] {what}" + ("" if on else f"  - needs {need}"))
    print("1/4 checking your ISO ...")
    if source.stat().st_size != src_size or digest(source, "md5", "MD5") != src_md5:
        raise SystemExit("This is not the retail Japanese 'Ibara (Japan).iso' (SLPM-66301, MD5 " + src_md5 + ").")
    try:
        print("2/4 writing the new ISO ...")
        shutil.copyfile(source, output)
        at = {}
        with source.open("rb") as src, output.open("r+b") as out:
            out.truncate(dst_size)
            for where, length, ops in records:
                buf = bytearray()
                for op in ops:
                    if op[0] == 0:
                        src.seek(op[1])
                        buf += src.read(op[2])
                    else:
                        buf += op[1]
                if len(buf) != length:
                    raise SystemExit("patch is damaged (record length mismatch)")
                out.seek(where)
                out.write(buf)
                for tag in TAGS:
                    k = buf.find(tag)
                    if k >= 0:
                        at[tag] = where + k
        print("3/4 verifying ...")
        if digest(output, "sha256", "SHA-256") != dst_sha:
            raise SystemExit("Verification failed. Download the patcher again.")
        print("4/4 adding what your arcade ROMs bring ...")
        add_roms(output, roms, at)
    except BaseException:  # never leave a half-made disc behind
        output.unlink(missing_ok=True)
        raise
    print(f"Done: {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
