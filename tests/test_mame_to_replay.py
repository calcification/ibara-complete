"""tools/mame_to_replay.py: which of the arcade's Start presses go to the PS2."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import mame_to_replay  # noqa: E402


def rows(spec):
    """(tick, start held) per frame, in scene 7."""
    return [dict(frame=i, scene=7, tick=t, in1=bytes((0x80 if s else 0, 0, 0, 0)), port_d=0x7F,
                 select=None)  # an Ibara log: no Black Label select column
            for i, (t, s) in enumerate(spec)]


class StartKeptTest(unittest.TestCase):
    def test_press_ending_a_continue_screen_is_kept_while_held(self):
        # 40 frames at one tick (the continue screen), then Start in the update that ends it, held 3 updates
        spec = [(100, False)] * 40 + [(101, True), (102, True), (103, True), (104, False)]
        kept = mame_to_replay.start_kept(rows(spec))
        self.assertEqual(kept[40:44], [True, True, True, False])

    def test_press_in_play_is_dropped_with_its_held_frames(self):
        # a slowdown frame (two at one tick) is not a continue screen: run 5, update 63,874
        spec = [(200, False), (201, False), (201, True), (202, True), (203, False)]
        kept = mame_to_replay.start_kept(rows(spec))
        self.assertEqual(kept, [False] * 5)
        block = mame_to_replay.pad_blocks(rows(spec), kept)
        self.assertFalse(any(cur & 0x2000 for cur, _, _ in block))


if __name__ == "__main__":
    unittest.main()
