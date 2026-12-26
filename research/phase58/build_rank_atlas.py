#!/usr/bin/env python3
"""Phase 58: patcher_src/bl_rank_atlas.json from a capture of Black Label's attract ranking (bl_rank_capture.lua).

    python3 research/phase58/build_rank_atlas.py att.txt ibarablk_u2 patcher_src/bl_rank_atlas.json [frame]

att.txt: `OUT=att.txt STOP=4140 DRAW_FROM=3990 DRAW_TO=4130 SCENE=attract` (U and F / D lines, pixels in att.txt.bin).
frame (default 4101): a ranking frame drawn into the frame buffer at x 32 (frames alternate between x 32 and 416).

The atlas holds coordinates only, no pixels:
* "bg_ops": [frame x, y, blitter x, y, w, h], the frame's blits 397-416 (the banner, the header and the ordinals:
  transparent copies that cover frame x 32-351, y 136-375; the mesh drawn before them never shows), from which the
  patcher builds the static background, three 256 x 128 pages in the select screen's portrait orientation.
* "glyphs": [blitter x, y, w, h, page, page x, page y] for the parts bl_rank.c draws one by one (the 16 x 16 font
  0x20-0x7F, the score digits, the small digits and ':', the four ships and the eight type badges).
* "rects": the uploads that fill those VRAM areas, [x, y, w, h, ibarablk_u2 offset], later ones win.
The patcher checks nothing else; this script checks that the rects rebuild the captured VRAM exactly in every area
used.
"""
import json
import sys
from pathlib import Path

import numpy as np

FONT_X = 1728          # character c at (FONT_X - 16 * (c >> 4), 16 * (c & 15)), 16 x 16
DIGIT_X, DIGIT_Y = 1776, 1152   # score digit d at (1776, 1152 + 8 d), 16 x 8 (two 8 x 8 cells, x and x + 8)
SMALL_X = 1776         # 8 x 8 character c in 0x20-0x3F at (1776, 8 * (c - 0x20))
SHIPS = [(1592, 176), (1592, 208), (1552, 0), (1576, 0)]   # side + 2 * ship (straight, spread); 24 x 32
BADGE_X, BADGE_Y = 5304, 1792   # side s, type t at (5304 - 16 s, 1792 + 48 t); 16 x 48


def glyph_list():
    g = []
    for c in range(0x20, 0x80):   # page 3: rows 0-95
        g.append([FONT_X - 16 * (c >> 4), 16 * (c & 15), 16, 16, 3, 16 * (c & 15), 16 * ((c >> 4) - 2)])
    for d in range(10):            # page 3 row 96: digits (8 wide on screen, 16 tall)
        g.append([DIGIT_X, DIGIT_Y + 8 * d, 16, 8, 3, 8 * d, 96])
    for k, c in enumerate("0123456789:"):
        g.append([SMALL_X, 8 * (ord(c) - 0x20), 8, 8, 3, 80 + 8 * k, 96])
    for k, (x, y) in enumerate(SHIPS):   # page 4 row 0: 32 x 24 on screen
        g.append([x, y, 24, 32, 4, 32 * k, 0])
    for s in range(2):                   # page 4 rows 24-55: 48 x 16 on screen
        for t in range(4):
            g.append([BADGE_X - 16 * s, BADGE_Y + 48 * t, 16, 48, 4, 48 * t, 24 + 16 * s])
    return g


def read_capture(log, frame):
    ups, ops, cur = [], [], None
    for line in open(log):
        if line[0] == "U":
            p = line.split()
            if int(p[6]) <= frame:
                ups.append((int(p[1]), int(p[2]), int(p[3]), int(p[4]), int(p[7])))
        elif line[0] == "F":
            if cur == frame:
                break
            cur = int(line.split()[1])
        elif line[0] == "D" and cur == frame:
            ops.append([int(x, 16) for x in line[2:].split(",")])
    return ups, ops


def main(log, rom, out, frame=4101):
    raw = open(rom, "rb").read()
    blob = open(log + ".bin", "rb").read()
    ups, ops = read_capture(log, frame)
    banner = [o for o in ops if o[2] == 1216 and o[3] == 1792]
    if len(ops) < 417 or not banner or banner[0][4] != 48:
        raise SystemExit(f"frame {frame}: not a ranking frame drawn at x 32")
    # blits 397-416 cover the whole screen with the same result as all 417 (the mesh rows under them never show:
    # checked with research/phase57/render_blits.py's rules), all plain transparent copies
    bg = []
    for o in ops[397:417]:
        if o[0] != 0x1100 or o[8] != 0x80 or o[9] != 0x8080:
            raise SystemExit(f"blit {o}: not a plain transparent copy")
        bg.append([o[4], o[5], o[2], o[3], o[6] + 1, o[7] + 1])
    used = []               # VRAM areas the background and the glyphs read (not the frame buffer's own rows)
    used += [(sx, sy, w, h) for _dx, _dy, sx, sy, w, h in bg]
    glyphs = glyph_list()
    used += [(x, y, w, h) for x, y, w, h, *_ in glyphs]
    # map each upload to ibarablk_u2 (research/phase20/map_uploads.py: the bytes after the previous strip, else a search)
    vram = np.zeros((4096, 8192), np.uint16)
    rects, prev = [], None
    for dx, dy, w, h, at in ups:
        data = blob[at:at + w * h * 2]
        vram[dy:dy + h, dx:dx + w] = np.frombuffer(data, ">u2").reshape(h, w)
        off = prev if prev is not None and raw[prev:prev + len(data)] == data else raw.find(data)
        prev = off + len(data) if off >= 0 else None
        if not any(dx < x + uw and x < dx + w and dy < y + uh and y < dy + h for x, y, uw, uh in used):
            continue
        if off < 0:
            raise SystemExit(f"upload {dx},{dy} {w}x{h}: not found in {rom}")
        r = rects[-1] if rects else None
        if r and r[0] == dx and r[2] == w and r[1] + r[3] == dy and r[4] + r[2] * r[3] * 2 == off:
            r[3] += h
        else:
            rects.append([dx, dy, w, h, off])
    # the rects must rebuild the captured VRAM in every area used
    rebuilt = np.zeros_like(vram)
    for dx, dy, w, h, off in rects:
        rebuilt[dy:dy + h, dx:dx + w] = np.frombuffer(raw[off:off + w * h * 2], ">u2").reshape(h, w)
    bad = sum(int((vram[y:y + h, x:x + w] != rebuilt[y:y + h, x:x + w]).sum()) for x, y, w, h in used)
    if bad:
        raise SystemExit(f"{bad} pixels differ between the capture and the mapped rectangles")
    atlas = {
        "note": "Black Label ranking (research/phase58): bg_ops = the arcade's attract ranking frame "
                f"{frame}, blits 397-416 as [frame x, y, blitter x, y, w, h] (transparent copies; the screen is frame "
                "x 32-351, y 136-375, screen row = frame x 351 - row, screen column = frame y - 136); glyphs = [blitter x, y, w, h, page, page x, page y] (portrait: page x = blitter "
                "row - y, page y = blitter column x + w - 1 - column); rects = blitter uploads [x, y, w, h, "
                "ibarablk_u2 offset], later ones win. Coordinates only.",
        "bg_ops": bg,
        "glyphs": glyphs,
        "rects": rects,
    }
    Path(out).write_text(json.dumps(atlas, separators=(",", ":")) + "\n")
    print(f"{len(bg)} background blits, {len(glyphs)} glyphs, {len(rects)} rectangles from {len(ups)} uploads")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], *(int(a) for a in sys.argv[4:5]))
