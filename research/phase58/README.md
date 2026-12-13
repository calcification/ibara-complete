# Phase 58: NOIR MODE high scores (Black Label's "Today's Heroes")

NOIR MODE keeps a ten-entry score table, shows it in Black Label's ranking layout and takes names there after a
game, as the arcade does. Code: `ps2/hooks/bl_rank.c` (table, entry, drawing, HUD), `ps2/hooks/settings.c` (card),
`ps2/hooks/endrun.c` (after a game, attract), `ps2/hooks/replaymenu.c` (RANKING row), `patcher/bl_rank.py` (art and
defaults from the user's ROM at patch time). Nothing from the ROM is in the repository: `patcher/bl_rank_atlas.json`
holds coordinates and ibarablk_u2 offsets only.

## What Black Label does (MAME ibarablk)

* The program is LZ-compressed in u4 (boot loader 0C002AC4 unpacks flash 0x051000 to 0C051000); `bl_rank.py`
  unpacks it to read the data below, and checks the opcodes around each value before using it.
* Default table (0C06C140): score i = step * (10 - i), step from the literal at 0C06C1D0 (0x000F4240); the name is
  the literal at 0C06C1D4 adjusted by the immediates at 0C06C186 / 0C06C18A ("CAV"); fighter i =
  (i & 1) << 3 | (i & 2) << 1 | (i & 3) (side, ship, type).
* A side ranks when its score beats the tenth (ties stay below; 1P above 2P) and only while PLAYER STOCK
  (0C239483) is 5 or less. The PS2 stock popup offers 0-5, so a NOIR game always ranks.
* Name entry: both sides at once, on the ranking screen. The name starts "A  "; Up / Down step through 0x20-0x7A
  (wrapping) with the lever's repeat, shot accepts and the next slot starts as a copy of the accepted letter when
  blank, bomb steps back without clearing, Start ends. 30 s timer shown as seconds (big digits) and frames left
  (small digits) in green, from 29:59. At time out the letters shown stand. The candidate rows read "1P" / "2P" in
  the side's colour (red / blue) until the name is in. Names on the program's list (pointers at 0C1739D0, 17
  entries; compared uppercased) become "cav" (immediates at 0C06B67C / 7E / 80).
* An all-clear score is drawn green (ending flag 0C238020).
* The table is not kept across power-off (no NVRAM write); here it goes to the memory card.

## Layout (frame buffer at x 32, y 136; screen row = 351 - frame x, column = frame y - 136)

* Blits 397-416 of the ranking frame (banner, header, ordinals; transparent, identity tint) cover the whole screen;
  the scrolling mesh drawn before them never shows through, so the PS2 draws them as one static background (three
  256 x 128 pages). The mesh scroll and the header animation are not reproduced.
* Row k (0-9) at frame x 292 - 24k: type badge 16 x 48 at y 272 (source 5304 - 16 side, 1792 + 48 type), ship
  24 x 32 at y 248 (sources (1592,176) (1592,208) (1552,0) (1576,0) by side + 2 ship), score 10 cells at y 168 + 8j
  (digit 16 x 8 at (1776, 1152 + 8d), leading blanks), name 3 chars 16 x 16 at y 320 + 16c (char c at
  (1728 - 16 (c >> 4), 16 (c & 15))).
* Entry line at frame x 52: "1P" at y 144 / 160 and P1's letters from 176; timer seconds at 232 / 248, small ':' at
  264 and frames at 272 / 280 (small char c at (1776, 8 (c - 0x20))); "2P" at 288 / 304 and P2's letters from 320.
  The cursor letter blinks every 8 frames.

## PS2 side

* Card: AUTOBOMB.DAT (BISLPM-66301KURO) keeps its first 8 bytes (magic, option bits); the table follows with its
  own marker 'NHS1', version 1, page / entry counts and a rotate-add sum (184 bytes in all). An 8-byte file loads
  as before with the default table. Saved right after the name entry, before the replay prompt, through the same
  settings write; a failed write is not retried (the table stays in RAM and goes out with the next settings save).
  Builds from before this phase write the 8-byte file again when they save settings, which drops the table.
* Counted: real NOIR games only (not practice, the attract demo or a replay's playback).
* Attract: the retail state 8 pages run Arcade, then Arrange, then NOIR's table for 5 s. NOIR's turn waits until
  the card's table has been read (the options load at the first Mode Select); until then the turn goes to Arcade.
* HUD: HIGH- in green and the top name in magenta (retail's colour for its TOP label) on row 39 from col 11 (the P1
  score ends at col 10), the top score under them on row 38 from col 11 (it overlaps the RANK gauge's top edge: retail
  kept TOP and its score on row 39, where an 8-character HIGH-<name> leaves no room).
* Drawing: in the frontend (RANKING in the menu) the GS keeps a texel with A = 0 opaque (the frontend's own TEXA /
  TEST, not 0x00110B70's flags; the frontend never calls that routine), so each sprite drawn over another showed a
  black box. bl_rank.c therefore puts each row's badge + ship (72 x 24) and name (48 x 16, tinted on the CPU as the
  GS's modulate) together over the background into free parts of pages 2 and 4 when the screen opens and after the
  entry, and draws them as opaque cells. The score digits and the entry line still draw directly (they sit on the
  dark strip, and the entry only runs in state 8). The menu's own labels and help are blanked while it is open.
* No replay-visible change: the hooks run in state 8 / the frontend, and rpl.c only records whether the game that
  ended was a playback.

## Checked in PCSX2

The attract cycle (with the saved table), the RANKING row, name entry for both players at once (P1 typed, P2 timed
out with "CC "; scores raised by editing a savestate), the tie rule (a tie goes below; a tie with the tenth does not
rank), the save surviving a reboot, an 8-byte AUTOBOMB.DAT (made from a saved card by setting the file length to 8)
loading with its option bits and the default table, and a NOIR replay recorded with the build from before this
phase playing to its end on the new one (rpl_stat: 2574 updates, no end mismatch, no stream errors, 5 checkpoints
matched).

## Capture

    OUT=att.txt STOP=4140 DRAW_FROM=3990 DRAW_TO=4130 SCENE=attract mame ibarablk -autoboot_script bl_rank_capture.lua
    OUT=e1.txt STOP=... SCENE=entry1 mame ibarablk -autoboot_script bl_rank_capture.lua   # one player's entry
    python3 research/phase58/build_rank_atlas.py att.txt ibarablk_u2 patcher/bl_rank_atlas.json 4101
