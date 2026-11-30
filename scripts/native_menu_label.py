"""Compose the NOIR MODE row and header from original menu texture indices."""

import struct


LABEL = "NOIR MODE"
LABEL_BOX = (112, 192, 224, 208)
ATLAS_WIDTH = 256
ATLAS_PDM_OFFSET = 0x2D20800  # IBARAR.PDM resource 945
HEADER_PDM_OFFSET = 0x2D31000  # Resource 946, texture 3
HEADER_BOX = (112, 96, 224, 144)
HEADER_UV = (ATLAS_WIDTH - HEADER_BOX[3]) << 24 | HEADER_BOX[0] << 16 | 3

# Source row, source x at the glyph origin, destination x within LABEL_BOX,
# then one (left, right) source span per row. The varying edges keep adjoining
# glyphs' shadows out of each cut. N and O are from OPTION, I from EXIT,
# R from GALLERY, and MODE from ARCADE MODE.
GLYPHS = (
    (112, 56, 0, tuple(zip(
        (58, 58, 59, 59, 59, 59, 58, 58, 58, 58, 58, 58, 57, 56, 56),
        (73, 74, 74, 73, 73, 73, 72, 72, 72, 72, 72, 72, 72, 71, 71),
    ))),
    (112, 0, 16, tuple(zip(
        (5, 3, 2, 2, 1, 1, 0, 0, 0, 0, 1, 1, 2, 3, 4),
        (12, 12, 13, 14, 14, 14, 14, 14, 14, 14, 13, 13, 12, 11, 11),
    ))),
    (112, 107, 29, tuple(zip(
        (109, 109, 110, 110, 110, 110, 110, 109, 109, 109, 109, 109, 108, 107, 107),
        (118, 117, 116, 116, 116, 116, 116, 116, 116, 116, 115, 115, 115, 116, 116),
    ))),
    (96, 58, 39, tuple(zip(
        (60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 59, 58, 59),
        (72, 72, 72, 71, 71, 71, 71, 71, 71, 71, 71, 71, 73, 73, 73),
    ))),
    (64, 68, 56, ((68, 112),) * 15),
)


def atlas_layout(iso, offset):
    """Return the index offset and palette type for a menu atlas at this ISO offset."""
    iso.seek(offset)
    header = iso.read(16)
    if len(header) != 16 or header[:4] != b"TIM2":
        raise ValueError("Unexpected magic for menu label atlas")
    picture = offset + (128 if header[5] else 16)
    iso.seek(picture)
    fields = struct.unpack("<IIIHHBBBBHH", iso.read(24))
    _, palette_size, pixel_size, header_size, _, _, _, palette_type, image_type, width, height = fields
    if (palette_size, pixel_size, palette_type & 0x1F, image_type, width, height) != (1024, 65536, 3, 5, 256, 256):
        raise ValueError("Unexpected menu label atlas layout")
    return picture + header_size, palette_type


def read_atlas(iso, offset):
    pixels, palette_type = atlas_layout(iso, offset)
    iso.seek(pixels)
    return pixels, iso.read(ATLAS_WIDTH ** 2), iso.read(1024), palette_type


def copy_spans(pixels):
    """Yield (destination, source, length) in texture or disc byte coordinates."""
    left, top, _, _ = LABEL_BOX
    for row in range(15):
        for source_y, origin, target_x, spans in GLYPHS:
            start, end = spans[row]
            yield (
                pixels + (top + row) * ATLAS_WIDTH + left + target_x + start - origin,
                pixels + (source_y + row) * ATLAS_WIDTH + start,
                end - start,
            )


# Original bitmap strokes for the blue-and-white header. A single outline
# around the assembled text avoids seams between individually scaled glyphs.
HEADER_LETTERS = {
    "N": ("#...#", "##..#", "##..#", "#.#.#", "#..##", "#..##", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "I": ("###", ".#.", ".#.", ".#.", ".#.", ".#.", "###"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
}


def header_spans(pixels, indices, clut, palette_type):
    """Map every pixel of the new plaque to a source byte in the same atlas."""
    def color(index):
        if not palette_type & 0x80:  # GS CSM1 palette swaps bit 3 and bit 4.
            index = (index & ~0x18) | (index & 8) << 1 | (index & 16) >> 1
        return tuple(clut[index * 4:index * 4 + 4])

    colors = [color(i) for i in range(256)]

    left, top, right, bottom = HEADER_BOX
    width, height = right - left, bottom - top
    exit_top = 96
    plaque = [[(exit_top + y) * ATLAS_WIDTH + x for x in range(width)] for y in range(height)]
    # Restore the center of EXIT's plate with bare metal from the same plate.
    # Leave the left bevel intact and mirror the bare strip to its right.
    for y in range(11, 37):
        for x in range(16, 83):
            source_x = 83 + abs(x % 28 - 14)
            plaque[y][x] = (exit_top + y) * ATLAS_WIDTH + source_x

    # The stock Arcade plaque supplies the colors. Restrict samples to its lettering.
    sample = {}
    for y in range(14, 34):
        for x in range(10, 99):
            offset = y * ATLAS_WIDTH + x
            sample[indices[offset]] = offset

    def nearest(rgb):
        opaque = (i for i in sample if colors[i][3])
        index = min(opaque, key=lambda i: sum((a - b) ** 2 for a, b in zip(colors[i], rgb)))
        return sample[index]

    white = nearest((248, 248, 248))
    blue = nearest((8, 53, 125))
    glyphs = set()
    x = 11
    for letter in LABEL:
        if letter == " ":
            x += 2
            continue
        rows = HEADER_LETTERS[letter]
        for y, row in enumerate(rows):
            for c, pixel in enumerate(row):
                if pixel == "#":
                    for dy in range(2):
                        for dx in range(2):
                            glyphs.add((x + c * 2 + dx, 17 + y * 2 + dy))
        x += len(rows[0]) * 2 + 2
    border = {(x + dx, y + dy) for x, y in glyphs
              for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))} - glyphs
    for x, y in border:
        plaque[y + 1][x + 1] = (exit_top + 36) * ATLAS_WIDTH + 50
    for x, y in border:
        plaque[y][x] = blue
    for x, y in glyphs:
        plaque[y][x] = white

    for y, row in enumerate(plaque, top):
        dest = pixels + y * ATLAS_WIDTH + left
        start = 0
        for end in range(1, width + 1):
            if end == width or row[end] != row[start] + end - start:
                yield dest + start, pixels + row[start], end - start
                start = end
