"""Black Label's ranking for NOIR MODE (ps2/hooks/bl_rank.c, research/phase58), from the user's own ibarablk set.

The executable carries a segment of its own: RANK_TAG, a 0xF0-byte data block, then five 256 x 128 PSMCT16 pages
(0-2 the "Today's Heroes" background, 3-4 the font, digits, ships and type badges), all zero as built. The patcher
fills the block and the pages and replaces the tag with RANK_ON and a checksum; the executable draws Black Label's
screen only when both are right, and its plain fallback otherwise.

The data block holds what Black Label's own program says about its table (ibarablk_u4; the boot loader at
0x0C002AC4 unpacks the program to 0x0C051000 first): the default table's score step (0x0C06C1D0) and name (the
literal at 0x0C06C1D4 and the two adds after it, 0x0C06C186 / 0x0C06C18A), the 17 names the name entry refuses
(pointers at 0x0C1739D0) and the name it writes instead (the adds at 0x0C06B67C-0x0C06B680). Read from the user's
ROM at patch time; only these addresses are in the project.
"""
import struct

RANK_TAG = b"BLRANK-ART-01\0\0\0"
RANK_ON = b"BLRANK-ON\0\0\0"
RANK_PAGES = 5
DATA_SIZE = 0xF0
PROGRAM_BASE = 0x0C051000
STEP_AT, NAME_AT, ADD_A, ADD_V = 0x0C06C1D0, 0x0C06C1D4, 0x0C06C186, 0x0C06C18A
BANNED_AT, BANNED_COUNT = 0x0C1739D0, 17
REPLACE_AT = (0x0C06B67C, 0x0C06B67E, 0x0C06B680)
MAX_BANNED = 24


def bl_program(u4):
    """Black Label's main program as its boot loader unpacks it (0x0C002AC4): flash 0x051000 -> RAM 0x0C051000. The
    board reads ibarablk_u4 as big-endian 16-bit words. Header: u32, count, data offset; then flag bytes (MSB first:
    0 a literal byte, 1 a big-endian u16 w copying (w & 31) + 3 bytes from w >> 5 back)."""
    f = bytearray(len(u4))
    f[0::2] = u4[1::2]
    f[1::2] = u4[0::2]
    base = 0x051000
    _x, count, data_off = struct.unpack_from(">III", f, base)
    flags, data = base + 12, base + data_off
    out = bytearray()
    bits = nbits = 0
    for _ in range(count):
        if nbits == 0:
            bits, nbits = f[flags], 8
            flags += 1
        if bits & 0x80:
            w = f[data] << 8 | f[data + 1]
            data += 2
            src = len(out) - (w >> 5)
            for k in range((w & 0x1F) + 3):
                out.append(out[src + k])
        else:
            out.append(f[data])
            data += 1
        bits = (bits << 1) & 0xFF
        nbits -= 1
    return bytes(out)


def table_data(u4):
    """The data block (bl_rank.c struct rank_rom): u32 step, name[4], u32 banned count, replacement[4], banned[24][4].
    None if the program does not hold what is expected there (another revision)."""
    p = bl_program(u4)

    def at(a, n):
        return p[a - PROGRAM_BASE:a - PROGRAM_BASE + n]
    step, = struct.unpack(">I", at(STEP_AT, 4))
    lit, = struct.unpack(">I", at(NAME_AT, 4))
    add_a, add_v = at(ADD_A, 2), at(ADD_V, 2)
    rep = [at(a, 2) for a in REPLACE_AT]
    if add_a[0] != 0x72 or add_v[0] != 0x72 or [r[0] for r in rep] != [0x77, 0x76, 0x75] or not 0 < step < 10**8:
        return None
    c = lit & 0xFF
    a = (c + struct.unpack("b", add_a[1:])[0]) & 0xFF
    v = (a + struct.unpack("b", add_v[1:])[0]) & 0xFF
    name = bytes([c, a, v])
    repl = bytes(r[1] for r in rep)
    banned = []
    for k in range(BANNED_COUNT):
        ptr, = struct.unpack(">I", at(BANNED_AT + 4 * k, 4))
        s = at(ptr, 4)
        if len(s) < 4 or s[3] != 0:
            return None
        banned.append(s[:3])
    if not all(0x20 <= b <= 0x7A for b in name + repl + b"".join(banned)):
        return None
    out = struct.pack("<I", step) + name + b"\0" + struct.pack("<I", len(banned)) + repl + b"\0"
    out += b"".join(b + b"\0" for b in banned)
    return out.ljust(DATA_SIZE, b"\0")


def build_pages(rom_data, atlas):
    """The five pages from ibarablk_u2 as bl_rank_atlas.json describes them (portrait: page x = blitter row,
    page y = the blitter column from the right)."""
    rects = atlas["rects"]
    pages = bytearray(RANK_PAGES * 0x10000)

    def pixel(x, y):
        for dx, dy, w, h, off in reversed(rects):
            if dx <= x < dx + w and dy <= y < dy + h:
                return struct.unpack_from(">H", rom_data, off + ((y - dy) * w + (x - dx)) * 2)[0]
        return 0

    def put(page, px, py, v):
        c = (v & 0x8000) | (v & 31) << 10 | (v & 0x3E0) | ((v >> 10) & 31)
        struct.pack_into("<H", pages, page * 0x10000 + (py * 256 + px) * 2, c)
    # background: screen row r = frame x 351 - r (rows 0-127, 128-255, 256-319 in pages 0-2), column = frame y - 136
    for fx, fy, sx, sy, w, h in atlas["bg_ops"]:
        for i in range(w):
            r = 351 - (fx + i)
            if not 0 <= r < 320:
                continue
            for j in range(h):
                col = fy + j - 136
                v = pixel(sx + i, sy + j)
                if 0 <= col < 240 and v & 0x8000:
                    put(r // 128, col, r % 128, v)
    for sx, sy, w, h, page, px, py in atlas["glyphs"]:
        for i in range(w):          # page row py + i = blitter column sx + w - 1 - i
            for j in range(h):      # page column px + j = blitter row sy + j
                put(page, px + j, py + i, pixel(sx + w - 1 - i, sy + j))
    return bytes(pages)


def rank_on(block):
    total = 0
    for (w,) in struct.iter_unpack("<I", block):
        total = ((total << 1 | total >> 31) + w) & 0xFFFFFFFF
    return RANK_ON + struct.pack("<I", total)


def build_block(rom_data, u4, atlas):
    """Data block + pages, or None when the program is not the one these addresses are for."""
    data = table_data(u4)
    if data is None:
        return None
    return data + build_pages(rom_data, atlas)


def inject(iso, at, block):
    with open(iso, "r+b") as f:
        f.seek(at)
        f.write(rank_on(block))
        f.write(block)
