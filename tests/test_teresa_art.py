"""Teresa Rose's arcade art (research/phase60) on synthetic data only: the TIM2 page rebuild."""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher_src"))

import teresa_art  # noqa: E402


def synthetic_tim2(index_of):
    """A 256 x 256 8-bit TIM2 with a CSM1 32-bit CLUT: colour i is grey i (opaque), except 0 (clear)."""
    hdr = struct.pack("<4sBBHQ", b"TIM2", 4, 0, 1, 0)
    pal = [(i, i, i, 0x80 if i else 0) for i in range(256)]
    raw = [None] * 256
    for i in range(256):  # store so parse_tim2's CSM1 reading gives pal back
        raw[(i // 32) * 32 + teresa_art._CSM1[i % 32]] = pal[i]
    clut = b"".join(bytes(c) for c in raw)
    img = bytes(index_of(r, c) for r in range(256) for c in range(256))
    pic = struct.pack("<IIIHHBBBBHH", 48 + len(clut) + len(img), len(clut), len(img), 48, 256, 0, 1, 3, 5, 256, 256)
    return hdr + pic + bytes(48 - 24) + img + clut


def grey15(g):
    v = g * 31 // 255
    return 0x8000 | v << 10 | v << 5 | v


class TeresaArtTest(unittest.TestCase):
    def test_parse_reads_csm1_clut(self):
        blob = synthetic_tim2(lambda r, c: 0)
        img, w, h, pal = teresa_art.parse_tim2(blob)
        self.assertEqual((img, w, h), (64, 256, 256))
        self.assertEqual(pal[37], (37, 37, 37, 0x80))

    def test_whole_page_takes_arcade_pixels_quarter_turned(self):
        retail = synthetic_tim2(lambda r, c: 10 if r < 4 and c < 4 else 0)
        arc = [[0] * 256 for _ in range(256)]
        arc[0][255] = grey15(200)  # arcade (0, 255) is PS2 (0, 0)
        out = teresa_art.build_page(retail, arc, True)
        self.assertEqual(abs(out[64] - 200) <= 9, True)
        self.assertEqual(out[64 + 1], 10)  # arcade pixel clear: PS2's kept
        self.assertEqual(out[64 + 256 * 10], 0)  # PS2 pixel clear: stays clear

    def test_panels_only_where_they_differ(self):
        def idx(r, c):
            if 10 <= r < 20 and 10 <= c < 20:
                return 50  # a panel the PS2 repainted
            if 40 <= r < 50 and 40 <= c < 50:
                return 100  # a panel within rounding of the arcade
            return 0
        retail = synthetic_tim2(idx)
        arc = [[0] * 256 for _ in range(256)]
        for r in range(256):
            for c in range(256):
                if 10 <= r < 20 and 10 <= c < 20:
                    arc[c][255 - r] = grey15(220)
                if 40 <= r < 50 and 40 <= c < 50:
                    arc[c][255 - r] = grey15(103)
        out = teresa_art.build_page(retail, arc, False)
        self.assertTrue(abs(out[64 + 15 * 256 + 15] - 220) <= 9)
        self.assertEqual(out[64 + 45 * 256 + 45], 100)

    def test_box_takes_only_the_box(self):
        retail = synthetic_tim2(lambda r, c: 10)
        arc = [[grey15(200)] * 256 for _ in range(256)]
        out = teresa_art.build_page(retail, arc, False, [88, 82, 29, 25])
        taken = {(r, c) for r in range(256) for c in range(256) if out[64 + 256 * r + c] != 10}
        self.assertEqual(taken, {(r, c) for r in range(88, 117) for c in range(82, 107)})


if __name__ == "__main__":
    unittest.main()
