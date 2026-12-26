#!/usr/bin/env python3
"""Teresa Rose's arcade art for OPTION > GAME SETTING > TERESA ROSE (research/phase60). Python standard library only.

The PS2 port repainted Teresa Rose in three texture pages in IBARAR.PDM: resource 849 (her full figure, used by
the defeat cut-in) and resource 871 (the cut-in's close-up panels, shared with the Stage 5 boss) cover her chest and
torso, and resource 840 (the bosses' group picture in the Stage 1 opening) has her skin tinted pale. The arcade draws
the same pictures from 256 x 256 VRAM pages; each PS2 page is the arcade page turned a
quarter turn (PS2 (row, col) = arcade (col, 255 - row)). From the user's own ibara u2 (teresa_atlas.json: where the
pages' pixels are in it) this builds a copy of each PS2 page with the arcade's pixels, mapped to the page's own
256-colour CLUT:

* 849: every pixel of the figure;
* 871: only the panels that differ from the arcade by more than the CLUT's rounding (the chest and hip close-ups);
  the other boss's panels and Teresa's unchanged ones keep the PS2's pixels;
* 840: only the box around the tinted skin (teresa_atlas.json "box"); the rest is the arcade's already.

The copies are added to the archive as new entries (bl_music.inject_entry) and their indices are written after
TERESA_TAG in the executable; when the option is ARCADE the hook (game_options.c teresa_apply) swaps the disc
positions of 849, 871 and 840 with theirs in the archive table the game keeps in RAM.
"""
from __future__ import annotations

import struct

import bl_music

TERESA_TAG = b"TERESA-ART-01\0\0\0"
# Black Label's ibarablk_u2 holds the same pictures, this much lower (every rectangle past the first megabytes is
# byte for byte the same; the blank strips before lie at the same offsets)
BL_SHIFT, BL_SHIFT_FROM = -1966380, 0x1000000
PANEL_ERROR = 30  # mean RGB distance (sum of three 0-255 channels) above which a panel is the PS2's repaint
_CSM1 = [*range(8), *range(16, 24), *range(8, 16), *range(24, 32)]


def arcade_page(u2: bytes, rects, x0: int, y0: int):
    """The 256 x 256 blitter page at (x0, y0), as rows of 16-bit pixels."""
    px = [[0] * 256 for _ in range(256)]
    for dx, dy, w, h, off in rects:
        for j in range(h):
            y = dy + j - y0
            if not 0 <= y < 256:
                continue
            row = u2[off + 2 * j * w:off + 2 * (j + 1) * w]
            for i in range(w):
                x = dx + i - x0
                if 0 <= x < 256:
                    px[y][x] = row[2 * i] << 8 | row[2 * i + 1]
    return px


def _rgb15(v):
    return ((v >> 10) & 31) * 255 // 31, ((v >> 5) & 31) * 255 // 31, (v & 31) * 255 // 31


def parse_tim2(blob: bytes):
    """(image offset, width, height, colours by raw index [(r, g, b, a)]) of a one-picture 8-bit TIM2 with a 32-bit
    CSM1 CLUT, as resources 849, 871 and 840 are."""
    if blob[:4] != b"TIM2":
        raise SystemExit("Teresa art: the archive entry is not a TIM2 picture")
    _t, clut_size, img_size, hdr, colours, _f, _m, clut_type, img_type, w, h = struct.unpack_from("<IIIHHBBBBHH", blob, 16)
    if img_type != 5 or clut_type != 3 or colours != 256 or (w, h) != (256, 256):
        raise SystemExit("Teresa art: unexpected texture format")
    img = 16 + hdr
    clut = img + img_size
    raw = [tuple(blob[clut + 4 * i:clut + 4 * i + 4]) for i in range(256)]
    pal = [raw[(i // 32) * 32 + _CSM1[i % 32]] for i in range(256)]
    return img, w, h, pal


def build_page(retail: bytes, arc, whole: bool, box=None) -> bytes:
    """A copy of the retail TIM2 with the arcade page's pixels (turned to the PS2's layout) in the CLUT's colours:
    all of them (whole), those in box (PS2 row, column, height, width), or those of the pieces that differ."""
    img, w, h, pal = parse_tim2(retail)
    idx = retail[img:img + w * h]
    opaque = [i for i in range(256) if pal[i][3]]
    ps2_on = [[pal[idx[r * w + c]][3] > 0 for c in range(w)] for r in range(h)]
    a = [[arc[c][255 - r] for c in range(w)] for r in range(h)]  # PS2 (r, c) = arcade (c, 255 - r)

    def dist(r, c):
        p = pal[idx[r * w + c]]
        q = _rgb15(a[r][c])
        return abs(p[0] - q[0]) + abs(p[1] - q[1]) + abs(p[2] - q[2])

    take = [[False] * w for _ in range(h)]
    if whole or box:
        r0, c0, bh, bw = box or (0, 0, h, w)
        take = [[r0 <= r < r0 + bh and c0 <= c < c0 + bw and ps2_on[r][c] and bool(a[r][c] & 0x8000)
                 for c in range(w)] for r in range(h)]
    else:  # each opaque piece of the page (4-connected) whose pixels differ from the arcade's beyond rounding
        seen = [[False] * w for _ in range(h)]
        for r0 in range(h):
            for c0 in range(w):
                if not ps2_on[r0][c0] or seen[r0][c0]:
                    continue
                seen[r0][c0] = True
                stack, piece = [(r0, c0)], []
                while stack:
                    r, c = stack.pop()
                    piece.append((r, c))
                    for rr, cc in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                        if 0 <= rr < h and 0 <= cc < w and ps2_on[rr][cc] and not seen[rr][cc]:
                            seen[rr][cc] = True
                            stack.append((rr, cc))
                both = [(r, c) for r, c in piece if a[r][c] & 0x8000]
                if len(both) >= 32 and sum(dist(r, c) for r, c in both) / len(both) > PANEL_ERROR:
                    for r, c in both:
                        take[r][c] = True
    near = {}
    out = bytearray(retail)
    for r in range(h):
        for c in range(w):
            if take[r][c]:
                v = a[r][c] & 0x7FFF
                if v not in near:
                    q = _rgb15(v)
                    near[v] = min(opaque, key=lambda i: (pal[i][0] - q[0]) ** 2 + (pal[i][1] - q[1]) ** 2 +
                                  (pal[i][2] - q[2]) ** 2)
                out[img + r * w + c] = near[v]
    return bytes(out)


def inject_teresa(iso, tag_at: int, u2: bytes, shift: int, atlas: dict) -> tuple[int, int, int]:
    """Add the arcade copies of 849, 871 and 840 to the disc image's archive; their indices go after TERESA_TAG."""
    rects = [(x, y, w, h, off + (shift if off >= BL_SHIFT_FROM else 0)) for x, y, w, h, off in atlas["rects"]]
    ids = []
    for key, whole in (("figure", True), ("panels", False), ("group", False)):
        res = atlas[key]["resource"]
        arc = arcade_page(u2, rects, *atlas[key]["vram"])
        ids.append(bl_music.inject_entry(iso, build_page(bl_music.read_entry(iso, res), arc, whole,
                                                          atlas[key].get("box"))))
    with open(iso, "r+b") as f:
        f.seek(tag_at + len(TERESA_TAG))
        f.write(struct.pack("<III", *ids))
    return ids[0], ids[1], ids[2]
