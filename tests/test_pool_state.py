"""tools/pool_state.py: its field table matches the PS2 writer (rpl.c RPL_XTRACE_POOLS) and the arcade writer
(tools/mame_rows.lua POOLS), and a PS2 record and the same record in the arcade's layout fingerprint alike.
Synthetic data only."""
import re
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import pool_state  # noqa: E402


def encoded(pool, arcade):
    return [(a if arcade else p) | k << 12 for p, a, k in pool_state.fields(pool)]


class PoolStateTables(unittest.TestCase):
    def test_rpl_c_table(self):
        src = (ROOT / "ps2/hooks/rpl.c").read_text()
        for name in pool_state.NAMES:
            m = re.search(r"/\* %s \*/ \{([^}]*)\}" % name, src)
            self.assertIsNotNone(m, name)
            words = [int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]+)", m.group(1))]
            self.assertEqual(words[-1], 0xFFFF, name)
            self.assertEqual(words[:-1], encoded(name, False), name)
        m = re.search(r"pool_def\[7\]\[3\] = \{[^;]*?\};", src, re.S)
        defs = [(int(b, 16), int(s, 16), int(n)) for b, s, n in
                re.findall(r"\{0x([0-9A-F]+)u, 0x([0-9A-F]+)u, (\d+)u\}", m.group(0))]
        self.assertEqual(defs, [(p[1], p[2], p[5]) for p in pool_state.POOLS])

    def test_mame_rows_table(self):
        src = (ROOT / "tools/mame_rows.lua").read_text()
        for name, _, _, base, stride, n in pool_state.POOLS:
            m = re.search(r'\{"%s", \(?0x([0-9A-F]+)(?: \+ SH\))?, 0x([0-9A-F]+), (\d+), \{([^}]*)\}\}' % name, src)
            self.assertIsNotNone(m, name)
            self.assertEqual((int(m.group(1), 16), int(m.group(2), 16), int(m.group(3))), (base, stride, n), name)
            words = [int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]+)", m.group(4))]
            self.assertEqual(words, encoded(name, True), name)

    def test_same_record_same_fingerprint(self):
        name = "enemies"
        _, _, pstride, _, astride, _ = pool_state.POOLS[pool_state.NAMES.index(name)]
        ram = bytearray(0x00463000)
        arc = [0] * (astride // 4 * 4)
        for slot in (0, 3):
            base = 0x0045A840 + slot * pstride
            struct.pack_into("<I", ram, base, 0x80000001)
            arc[slot * astride // 4] = 0x80000001
            for i, (p, a, k) in enumerate(pool_state.fields(name)):
                v = 0x01020304 * (i + 1) + slot
                struct.pack_into("<I", ram, base + p, v)
                arc[slot * astride // 4 + a // 4] = pool_state.canon(v, k)
        ps, ar = pool_state.ps2_records(bytes(ram), name), pool_state.arcade_records(arc, name)
        self.assertEqual(sorted(ps), [0, 3])
        self.assertEqual(pool_state.pool_row(ps), pool_state.pool_row(ar))
        arc[3 * astride // 4 + 0x24 // 4] ^= 1
        self.assertNotEqual(pool_state.pool_row(ps), pool_state.pool_row(pool_state.arcade_records(arc, name)))


if __name__ == "__main__":
    unittest.main()
