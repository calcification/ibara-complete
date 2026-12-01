#!/usr/bin/env python3
"""Export the retail textures the commissioned logo replaces, as reference PNGs for the artist (docs/LOGO_SPEC.md).

    python3 tools/logo_reference.py 'Ibara (Japan).iso' OUT_DIR

For IBARAR.PDM entries 875 (title logo), 876 (attract / high-score banners) and 945 (Mode Select header) it writes
the whole 256 x 256 texture, its palette, each drawn rectangle on its own (1:1 and 4x), and a guide image with the
rectangles outlined. The output is the game's artwork: keep it local and share it only with the artist; never commit
it. Needs Pillow.
"""
import argparse
import struct
import sys
from pathlib import Path

from PIL import Image, ImageDraw

SECTOR = 2048
# (left, top, right, bottom), exclusive right / bottom, from docs/LOGO_SPEC.md
ENTRIES = {
    875: ("title_logo", [("title_primary", (0, 80, 240, 168)), ("title_lower_layer", (0, 168, 240, 224))]),
    876: ("banners", []),  # banner draw rectangles still need a live capture
    945: ("mode_select_header", [("menu_left_plate", (0, 0, 120, 64)), ("menu_right_plate", (120, 0, 240, 48))]),
}
COLOURS = ["#ff3030", "#30c0ff", "#ffd030", "#40ff60"]


def iso_files(fh):
    fh.seek(16 * SECTOR)
    pvd = fh.read(SECTOR)
    if pvd[:6] != b"\x01CD001":
        raise ValueError("not an ISO 9660 image")
    root_lba, root_size = struct.unpack_from("<I", pvd, 158)[0], struct.unpack_from("<I", pvd, 166)[0]
    fh.seek(root_lba * SECTOR)
    data = fh.read(root_size)
    files, off = {}, 0
    while off < len(data):
        n = data[off]
        if n == 0:
            off = (off // SECTOR + 1) * SECTOR
            continue
        name = data[off + 33:off + 33 + data[off + 32]].decode("ascii", "replace").split(";")[0].upper()
        files[name] = (struct.unpack_from("<I", data, off + 2)[0], struct.unpack_from("<I", data, off + 10)[0])
        off += n
    return files


def palette(clut: bytes, clut_type: int):
    cols = [list(clut[i:i + 4]) for i in range(0, 1024, 4)]
    for c in cols:  # PS2 alpha 0..128 -> 0..255
        c[3] = min(255, c[3] * 255 // 128)
    if not clut_type & 0x80:  # CSM1: swap the middle two of each group of four 8-entry blocks
        for base in range(0, 256, 32):
            cols[base + 8:base + 16], cols[base + 16:base + 24] = cols[base + 16:base + 24], cols[base + 8:base + 16]
    return [tuple(c) for c in cols]


def read_texture(fh, pdm_lba: int, offset: int):
    base = pdm_lba * SECTOR + offset
    fh.seek(base)
    head = fh.read(16)
    if head[:4] != b"TIM2":
        raise ValueError(f"no TIM2 at PDM offset {offset:#x}")
    pic = base + (128 if head[5] else 16)
    fh.seek(pic)
    _total, clut_len, image_len, head_len, _cols, _p, _mip, clut_type, image_type, w, h = struct.unpack(
        "<IIIHHBBBBHH", fh.read(24))
    if (image_type, clut_type & 0x1F, clut_len) != (5, 3, 1024):
        raise ValueError("expected an 8-bit indexed TIM2 picture with a 256-colour RGBA palette")
    fh.seek(pic + head_len)
    pixels = fh.read(image_len)
    pal = palette(fh.read(clut_len), clut_type)
    img = Image.new("RGBA", (w, h))
    img.putdata([pal[i] for i in pixels[:w * h]])
    return img, pal, pixels, w, h


def on_checker(img: Image.Image, cell: int = 8) -> Image.Image:
    bg = Image.new("RGBA", img.size, (200, 200, 200, 255))
    d = ImageDraw.Draw(bg)
    for y in range(0, img.size[1], cell):
        for x in range(0, img.size[0], cell):
            if (x // cell + y // cell) % 2:
                d.rectangle((x, y, x + cell - 1, y + cell - 1), fill=(150, 150, 150, 255))
    bg.alpha_composite(img)
    return bg


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("iso", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with args.iso.open("rb") as fh:
        files = iso_files(fh)
        tbl_lba, tbl_size = files["IBARAR.TBL"]
        pdm_lba, _ = files["IBARAR.PDM"]
        fh.seek(tbl_lba * SECTOR)
        tbl = fh.read(tbl_size)
        if tbl[:4] != b"TBL\x04":
            raise ValueError("unexpected IBARAR.TBL")
        for entry, (name, rects) in ENTRIES.items():
            offset = struct.unpack_from("<I", tbl, 0x350C + entry * 4)[0]
            img, pal, pixels, w, h = read_texture(fh, pdm_lba, offset)
            stem = f"{entry}_{name}"
            img.save(args.out / f"{stem}_texture.png")
            on_checker(img).resize((w * 2, h * 2), Image.NEAREST).save(args.out / f"{stem}_texture_2x_checker.png")
            used = sorted(set(pixels[:w * h]))
            sw = Image.new("RGBA", (16 * 16, 16 * 16))
            d = ImageDraw.Draw(sw)
            for i, c in enumerate(pal):
                d.rectangle(((i % 16) * 16, (i // 16) * 16, (i % 16) * 16 + 15, (i // 16) * 16 + 15), fill=c)
            on_checker(sw).save(args.out / f"{stem}_palette.png")
            guide = on_checker(img).resize((w * 3, h * 3), Image.NEAREST)
            d = ImageDraw.Draw(guide)
            for k, (rname, (l, t, r, b)) in enumerate(rects):
                crop = img.crop((l, t, r, b))
                crop.save(args.out / f"{stem}_{rname}_{r - l}x{b - t}.png")
                on_checker(crop).resize(((r - l) * 4, (b - t) * 4), Image.NEAREST).save(
                    args.out / f"{stem}_{rname}_{r - l}x{b - t}_4x_checker.png")
                d.rectangle((l * 3, t * 3, r * 3 - 1, b * 3 - 1), outline=COLOURS[k], width=3)
                d.text((l * 3 + 6, t * 3 + 4), rname, fill=COLOURS[k])
            guide.save(args.out / f"{stem}_guide_3x.png")
            print(f"{entry} {name}: PDM offset {offset:#x}, {w}x{h}, {len(used)} palette entries used, "
                  f"{len(rects)} drawn rectangles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
