"""tools/replay_inputs.py decodes the replay stream as ps2/hooks/rpl.c writes it."""
import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import replay_inputs  # noqa: E402


class DecodeTest(unittest.TestCase):
    def test_stream_ops(self):
        head_size = 64
        stream = bytearray()
        stream += b"\x80" + (1 << 6).to_bytes(3, "little") + struct.pack("<H", 0x10)      # P1 shot
        stream += b"\x02"                                                                  # repeat 3 times
        stream += b"\x83" + struct.pack("<3I", 120, 7, 2 << 24 | 600)                     # checkpoint
        stream += b"\x82\x01" + struct.pack("<H6H", 5, *range(6))                           # 5 frames, no update
        stream += b"\x81\x02" + struct.pack("<2H", 0x2001, 76 << 1)                        # FF27 ready, type 76 missing
        stream += b"\x80" + (1 << 6 | 1 << 11).to_bytes(3, "little") + struct.pack("<2H", 0x18, 0x200)
        head = struct.pack("<6I", replay_inputs.MAGIC, 0, 11, head_size, len(stream), 5).ljust(head_size, b"\0")
        gates = []
        fields, checks, version = replay_inputs.decode(head + bytes(stream), loader_gates=gates)
        self.assertEqual(version, 11)
        self.assertEqual([f[6] for f in fields], [0x10, 0x10, 0x10, 0x10, 0x18])
        self.assertEqual(fields[4][11], 0x200)
        self.assertEqual(checks, [dict(update=4, score=120, seed=7, tick=2 << 24 | 600)])
        self.assertEqual(gates, [(4, 2, 0, 1), (4, 0, 76, 0)])
        self.assertEqual(replay_inputs.runs([1, 1, 2]), [[2, 1], [1, 2]])


if __name__ == "__main__":
    unittest.main()
