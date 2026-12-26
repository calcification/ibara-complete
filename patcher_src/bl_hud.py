"""Black Label's in-game HUD for NOIR MODE (ps2/hooks/bl_hud.c, research/phase59), from the user's own ibarablk set.

The executable carries a segment of its own: HUD_TAG, then one 256 x 128 PSMCT16 page, zero as built. The patcher
copies the HUD's sprites (the weapon stock rail with its plates, names and markers, the 8 x 8 font, the four lives
icons, the bomb and the bomb fragment) from ibarablk_u2 into the page as bl_hud_atlas.json describes them and replaces
the tag with HUD_ON and a checksum; the executable draws Black Label's HUD only when both are right, and retail's
otherwise. Only coordinates are in the project.
"""
import struct

HUD_TAG = b"BLHUD-ART-01\0\0\0\0"
HUD_ON = b"BLHUD-ON\0\0\0\0"
PAGE_SIZE = 0x10000


def build_page(rom_data, atlas):
    """The page from ibarablk_u2: sprite (sx, sy, w, h) at (px, py), screen orientation (page row py + i = blitter
    column sx + w - 1 - i, page column px + j = blitter row sy + j); arcade 1:5:5:5 -> PSMCT16 (A, B, G, R)."""
    rects = atlas["rects"]
    page = bytearray(PAGE_SIZE)

    def pixel(x, y):
        for dx, dy, w, h, off in reversed(rects):
            if dx <= x < dx + w and dy <= y < dy + h:
                return struct.unpack_from(">H", rom_data, off + ((y - dy) * w + (x - dx)) * 2)[0]
        return 0

    for sx, sy, w, h, px, py in atlas["sprites"]:
        for i in range(w):
            for j in range(h):
                v = pixel(sx + w - 1 - i, sy + j)
                c = (v & 0x8000) | (v & 31) << 10 | (v & 0x3E0) | ((v >> 10) & 31)
                struct.pack_into("<H", page, ((py + i) * 256 + px + j) * 2, c)
    return bytes(page)


def hud_on(page):
    total = 0
    for (w,) in struct.iter_unpack("<I", page):
        total = ((total << 1 | total >> 31) + w) & 0xFFFFFFFF
    return HUD_ON + struct.pack("<I", total)


def inject(iso, at, page):
    with open(iso, "r+b") as f:
        f.seek(at)
        f.write(hud_on(page))
        f.write(page)
