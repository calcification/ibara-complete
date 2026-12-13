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

    def test_two_players_join_on_the_port_press_that_brought_the_player_in(self):
        # run 13: player 2 is out (word 0) while player 1 plays; its first Start had no credit (no join), its second
        # joined (the record comes in on the port's press; its input bytes show Start only a frame later, held), its
        # third came while it played
        presses = {10: 3, 20: 3, 40: 3}
        n = 50
        r = [dict(frame=i, scene=2, tick=100 + i, in1=bytes(4), port_d=0x7F, port_l=0x7F, select=None,
                  port_c=0xFF & ~(0x20 if any(k <= i < k + d for k, d in presses.items()) else 0),
                  in2=bytes((0x80 if any(k < i <= k + d for k, d in presses.items()) else 0, 0, 0x80, 0)))
             for i in range(n)]
        states = [(0xDC000000, 0xDC000000 if 20 <= i else 0) for i in range(n)]
        self.assertEqual(mame_to_replay.joins(r, 1, states), ([20], {20, 21, 22}))
        self.assertEqual(mame_to_replay.joins(r, 0, states), ([], set()))

if __name__ == "__main__":
    unittest.main()
