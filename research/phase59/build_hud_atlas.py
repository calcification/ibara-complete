#!/usr/bin/env python3
"""Phase 59: patcher_src/bl_hud_atlas.json from a capture of a Black Label game (research/phase59/hud_capture.lua or
research/phase58/bl_rank_capture.lua: U lines and their pixels in CAPTURE.bin).

    python3 research/phase59/build_hud_atlas.py CAPTURE ibarablk_u2 patcher_src/bl_hud_atlas.json [frame]

frame (default: the capture's last): only uploads up to that frame count. The atlas holds coordinates only:
* "sprites": [blitter x, y, w, h, page x, page y]: the parts of Black Label's in-game HUD that ps2/hooks/bl_hud.c draws,
  copied into one 256 x 128 page in screen orientation (page x = blitter row y, page y = the blitter column from
  the right: page row py + i = blitter column x + w - 1 - i);
* "rects": the uploads that fill those VRAM areas, [x, y, w, h, ibarablk_u2 offset], later ones win.
This script checks that the rects rebuild the captured VRAM exactly in every area used.
"""
import json
import sys
from pathlib import Path

import numpy as np

# the weapon stock (0C070DC0's descriptors 0C1750F0, base blitter 0x1400,0x700): rail, plates, names, markers
WEAPON = (5337, 1792, 39, 240)          # page rows 0-38, cols 0-239
FONT_X, FONT_ROW = 1776, 40             # 8 x 8 character c (0x20-0x7F) at (1776 - 8 ((c >> 5) - 1), 8 (c & 31))
LIVES = [(1600, 0x30), (1600, 0x80), (1600, 0x40), (1600, 0x70)]  # 0C174FF0[side * 2 + ship]: 16 x 16
BOMB = (1728, 248, 16, 8)               # 0C175014[0]
PIECE = (1728, 240, 8, 4)               # 0C175014[1]


def sprite_list():
    s = [[*WEAPON, 0, 0]]
    for c in range(0x20, 0x80):
        s.append([FONT_X - 8 * ((c >> 5) - 1), 8 * (c & 31), 8, 8, 8 * (c & 31), FONT_ROW + 8 * ((c >> 5) - 1)])
    for k, (x, y) in enumerate(LIVES):
        s.append([x, y, 16, 16, 16 * k, 64])
    s.append([*BOMB, 64, 64])
    s.append([*PIECE, 72, 64])
    return s


def main(log, rom, out, frame=None):
    raw = open(rom, "rb").read()
    blob = open(log + ".bin", "rb").read()
    ups = []
    for line in open(log):
        if line[0] == "U":
            p = line.split()
            if frame is None or int(p[6]) <= frame:
                ups.append((int(p[1]), int(p[2]), int(p[3]), int(p[4]), int(p[7])))
    sprites = sprite_list()
    used = [(x, y, w, h) for x, y, w, h, *_ in sprites]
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
    rebuilt = np.zeros_like(vram)
    for dx, dy, w, h, off in rects:
        rebuilt[dy:dy + h, dx:dx + w] = np.frombuffer(raw[off:off + w * h * 2], ">u2").reshape(h, w)
    bad = sum(int((vram[y:y + h, x:x + w] != rebuilt[y:y + h, x:x + w]).sum()) for x, y, w, h in used)
    if bad:
        raise SystemExit(f"{bad} pixels differ between the capture and the mapped rectangles")
    empty = [s for s in sprites if s[2:4] != [8, 8] and not (vram[s[1]:s[1] + s[3], s[0]:s[0] + s[2]] & 0x8000).any()]
    if empty:
        raise SystemExit(f"no opaque pixel (not uploaded by then?): {empty[:4]}")
    atlas = {
        "note": "Black Label in-game HUD (research/phase59): sprites = [blitter x, y, w, h, page x, page y] copied into one "
                "256 x 128 page (page row py + i = blitter column x + w - 1 - i, page column px + j = blitter row y + j); "
                "rects = blitter uploads [x, y, w, h, ibarablk_u2 offset], later ones win. Coordinates only.",
        "sprites": sprites,
        "rects": rects,
    }
    Path(out).write_text(json.dumps(atlas, separators=(",", ":")) + "\n")
    print(f"{len(sprites)} sprites, {len(rects)} rectangles from {len(ups)} uploads")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], *(int(a) for a in sys.argv[4:5]))
