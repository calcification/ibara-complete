# Phase 61: ibarao, the 2005 program (GAME LOGIC ARCADE '05)

MAME has two Ibara sets. `ibara` is the 2006 update (u4 CRC d5fb6657) and `ibarao` is the 2005 original
(ibarao_u4 CRC 8e6c155d). The user's board is an ibarao, so the board is the reference. Until now every arcade rule on
the PS2 came from ibara.

## The question

Do the user's 17 working runs (1, 4-7, 11-13, 15-23; MAME 0.289, recorded on ibara) play the same on ibarao? If not,
what differs?

## Plain playback: every run splits in Stage 1

With each run's `.inp` renamed to ibarao and played back on 0.289 with `-nodrc`, every run leaves its ibara log
in Stage 1:

| Run | Seed split (frame) | ibarao game over (frame) |
|---|---|---|
| 1 | 3637 | 11681 |
| 4 | 2418 | 8259 |
| 5 | 3944 | 10418 |
| 6 | 4546 | 10280 |
| 7 | 5045 | 8500 |
| 11 | 3421 | 8486 |
| 12 | 4466 | 8113 |
| 13 | 7529 | 12102 |
| 15 | 3418 | 6845 |
| 16 | 3823 | 11480 |
| 17 | 4445 | 7996 |
| 18 | 2980 (at the coin) | 12606 |
| 19 | 3375 | 7038 |
| 20 | 5168 | 11795 |
| 21 | 4818 | 11185 |
| 22 | 4239 | 9371 |
| 23 | 4013 | 7099 |

After the split the inputs no longer fit the game, and the player dies to game over.

## Two differences explain all 17

The ROMs were diffed with a shift-aware window. ibarao's data from 0x0C16xxxx on lies 0x30 later: the seed is at
0x0C1F61A8, the pass counter at 0x0C2862C8, the player records at 0x0C2837C4 and the enemies at 0x0C26CD70. The code
from about 0x0C050D7E on is shifted by 0x40 to 0x60. Leaving out the pointer shifts, two changes touch play:

1. **Boot residue.** The boot copies the u4 program into RAM at 0x0C200000 too (RAM 0x0C2xxxxx is u4 offset xxxxx).
   Slot fields that no spawn sets keep those bytes (research/phase55, phase56). In ibarao the slots lie 0x30 later in
   a different program, so they hold other bytes.
2. **The shot volley table.** The volley spawner (ibara 0x0C0627D0, ibarao 0x0C062830) reads a per-type list. Ship
   types 5 and 6 share one list. At shot level 2 it holds 3 shots on ibara (count halfword 0x0C16CB0A) and 4 on
   ibarao (0x0C16CB3A). The 4th record is the 24 bytes after the third: `00000000 00000005 c8000000 00000002
   0000000a 00000000`.

Two more changes are in test mode only: a number display at 0x0C05127A reads byte +3, and a menu loop at 0x0C059D84
has an extra early out.

## Checks

- **Residue only.** ibarao RAM 0x0C200030..0x0C3FFFFE was overwritten at frame 3: every halfword that still equalled
  ibarao_u4 took ibara_u4's halfword 0x30 earlier. Runs 5, 6, 11, 12, 13, 15-23 then match their ibara logs on every
  column to the end. Run 7 still splits at 5045, on the shot count.
- **Residue plus count 3.** Also writing 3 at 0x0C16CB3A: run 7 matches to the end. Runs 1 and 4 match fresh ibara
  `-nodrc` playbacks to the end when both sides boot from the same ibara-made NVRAM. Their old logs came from other
  settings, and ibara's EEPROM differs from ibarao's at byte 22.

So, apart from these two differences, ibarao and ibara play the same for all 17 runs.

## The PS2 option

OPTION > GAME SETTING > GAME LOGIC is now PS2, ARCADE '05 or ARCADE '06. ARCADE '06 is the ibara rules as before.
ARCADE '05 is the ibara rules plus the two differences:

- Replay header `game_opts` bit 4. Format 1030; settings.c bit 24.
- At each game's start, `rng_arcade_logic05` (ps2/hooks/rng_arcade.c) writes the volley count. The PS2's volley is
  0x0013ACC0, its per-type lists are at 0x00212E50, and types 5 and 6 point to 0x00212E10. The level-2 entry is at
  0x002128F0: 4 under '05, 3 otherwise. The PS2 already holds the arcade's 24 bytes after the third record.
- The boot residue (the cover-grid bits, the bullet, shot and enemy fields, P2's position) comes from
  `grid_residue05`. The patcher fills it from the user's ibarao_u4 with every flash offset +0x30
  (apply_kuro_patch.py GRID05_TAG, `--ibarao-rom`, or ibarao_u4 inside ibara.zip, or ibarao.zip next to it). Without
  it, '05 starts from ibara's residue. A replay made from an arcade run carries its own residue, as before.

Noir is Black Label's program (2006 table) and ignores bit 4.

## Tools

- `tools/mame_record.lua`, `tools/mame_rows.lua`, `tools/mame_players.lua` and `research/phase56/mame_textures.lua`
  accept ibarao (data +0x30).
- `research/phase56/mame_gates.lua` also accepts it; the residency check is at 0x0C057AB0, with its exit at
  0x0C057B34.
- `research/phase56/run_pipeline.py` plays a run on the set its log names.
- `tools/mame_to_replay.py` makes an '05 replay (game_opts 31) from an ibarao log.
