# Phase 59: NOIR MODE's in-game HUD drawn as Black Label draws it

NOIR MODE draws Black Label's in-game HUD with Black Label's own sprites: the top texts, the lives icons beside the
RANK bar, the bomb and fragment stock, and the weapon-stock rail along the bottom. Retail's NOIR HUD texts and
sprites and Arrange's stock bar are hidden while it draws. Arcade and Arrange are unchanged: every change is a KURO
runtime word (build_ee_hooks.py "dynamic") or gated by `kuro_on`.

Code: `ps2/hooks/bl_hud.c` (drawing, hiding retail's HUD), `ps2/hooks/bl_tex.c` (`ktex_hud_draw`, the page's texture
object), `ps2/hooks/bl_rankbar.c` (bar at BL's row, Arrange's bar off), `patcher/bl_hud.py` (art from the user's ROM),
`patcher/bl_hud_atlas.json` (coordinates and ibarablk_u2 offsets only). Nothing from the ROM is in the repository.
`build_hud_atlas.py` rebuilds the atlas from a capture made with `hud_capture.lua` (MAME ibarablk, `-autoboot_script`).

## What Black Label draws (MAME ibarablk; 0C06DB50 and the routines it calls)

Coordinates: BL's HUD routines place sprites at (gx, gy) plus a per-descriptor offset; frame x = gx + 32 + ox,
frame y = gy + 136 + oy; screen row = 351 - frame x, column = frame y - 136. On the PS2 the same sprite is at game
x = gx + ox (its bottom edge; screen row 319 - x) and y = gy + oy (its left edge) — the same 240 x 320 screen.

* Text layer rows 39 (frame x 340, screen rows 4-11) and 38 (rows 12-19), 8 x 8 cells, cell c at column 8c. Font:
  character c (0x20-0x7F) at blitter (1776 - 8 ((c >> 5) - 1), 8 (c & 31)). Colours are BL tints (0x80 neutral).
  * row 39: `" PLAYER-1 "` col 0 (C04040), `HIGH-` col 11 (40C040), the table's top name col 16 (C040C0),
    `"  PLAYER-2"` col 20 (4040C0);
  * row 38: scores via 0C06E0E0, right-aligned in cells col + 1..col + 8 (a ninth digit at col), white 808080:
    player 1 col 0, high score col 10, player 2 col 21. The high score is the table's top, set when the HUD is set
    up (not updated during play); its colour comes from the entry (green for an all-clear).
  * a side not in play (record +0 = 0): 11-cell messages at col 0 / 19 (0C06FFC0 and its coin-mode variants):
    `PRESS START` / `  TO PLAY  ` green 40C040 when a game can be joined, `PRESS START` / `TO CONTINUE` yellow C0C040
    for a continue (both with enough credits), `  PLEASE!  ` / `INSERT COIN` magenta or ` 1 CREDIT ` / `TO CONTINUE`
    without, ` GAME OVER ` white when the side is out.
* Lives (0C070650): count +0x25A; icon 0C174FF0[side * 2 + ship bit] (16 x 16, offset (-8, 0); blitter (1600, 0x30),
  (1600, 0x80), (1600, 0x40), (1600, 0x70)); player 1 at (row, 16 i), player 2 at (row, 224 - 16 i); row 0C3CC30C =
  292, sliding 1 px a frame to 276 while a boss gauge is up (the RANK bar shares it). With more than 5 lives BL draws
  2 icons (n > 5 -> n = 2).
* Bombs and fragments (0C070730, per side): alpha 255, lowered near a player (d1 = |yref + 40 - py|, yref 8 / 0xAC,
  d2 = |24 - px|; inside 47 x 31: ((d1 - 32)+ + (d2 - 16)+) << 3), at least 128. Bomb (blitter (0x6C0, 0xF8), 16 x 8,
  offset (-16, 0)) at (32, 8 i) / (32, 232 - 8 i); fragment ((0x6C0, 0xF0), 8 x 4, offset (-8, 0)) j = 20 q + r at
  (24 + 8 q, 8 bombs + 4 r) / (24 + 8 q, 236 - 8 bombs - 4 r).
* Weapon stock (0C070DC0; not while 0C3C86AC, the ship select): alpha 255, lowered to |12 - px| << 3 near a player,
  at least 96; blink b = min(7, |((frame >> 1) & 15) - 8|). Rail (0x14E4, 0x700) 12 x 240 at (0, 0). Slot k = 0..6
  shows weapon {5, 6, 2, 0, 1, 4, 3}[k] (M.G., 5WAY, GATLING, ROCKET, BURNAR, NAPALM, HOMING; ids 0 rocket, 1 burner,
  2 gatling, 3 homing, 4 napalm, 5 M.G., 6 5way): not owned -> empty plate (0x14F0, 0x7D0) 8 x 32 at (2, 2 + 34 k);
  owned -> highlight (0x14F0, 0x7B0) under it if in use, plate (0x14F8, 0x7D0) at (2 + xo, ..) (xo = 2 in use)
  tinted 606060 + player 1 in use (b << 20 | b << 9) + player 2 (b << 4 | b << 9), name (0x14D9, 0x700 + ...) 6 px wide
  at (2 + xo, 1 + 34 k + its offset), and each user's marker (0x14F8, 0x7A3 / 0x7BB) 6 x 19 at (10, 34 k + 17 s).
  The stock is one array for both players.

All verified against MAME draw lists (hud_capture.lua D lines) and snapshots of the t4 (co-op), t3 (player 2 alone)
and run1 (player 1 alone) recordings, frames 10200 / 11000 (boss gauge, row 276) / 13500 / 21000 / 24300 and a run
with player 1's lives, bombs and fragments forced to 7 / 5 / 33.

## PS2 side

* Art: one 256 x 128 PSMCT16 page (`HUD_PIXELS` 0x018D0110, after a 16-byte tag at 0x018D0100 in the ranking's
  segment: the retail ELF's program header table has no room for another segment), screen orientation (page row
  py + i = blitter column x + w - 1 - i, page column px + j = blitter row y + j): weapon block (blitter (5337, 1792)
  39 x 240) rows 0-38; font rows 40-63; lives icons (16 k, 64); bomb (64, 64); fragment (72, 64).
  `patcher/bl_hud.py` fills it and writes `BLHUD-ON` + a rotate-add checksum over the page; `bl_hud.c` draws only
  when both are right (else retail's HUD, as before).
* Texture: object 19 of bl_tex.c, under the page-table entry row 6 / col 18. Its index is not a slot of the object
  table (the loader fills empty slots during play): it names the word `HUD_SLOT` 0x018E0110 after the page, which
  holds the object; the draw path reads objects + 4 * index only. Registered on every draw, removed by `ktex_off`.
* KURO runtime words (`build_ee_hooks.py` HOOKS["kuro"]["dynamic"]):
  * 0x0012E450 `jal 0x0012C2E0` (the HUD pass's per-frame HUD update) -> `noir_score_hud`: the update runs as before
    (it also handles joins and continues), then, while ours draws, its text cells are blanked — rows 35-39 (scores,
    TOP, HIGH- line, PRESS START with or without a boss gauge, the stage name) and the bomb / fragment glyph rows
    ($gp-28076 + 3, + 4) — and BL's HUD is drawn. Retail's PRESS START for an absent side (cell row 38 / 36, column
    $gp-32320[side], C040C0 'P') selects BL's PRESS START message (TO CONTINUE when the side has a score); a side out
    with a score shows GAME OVER.
  * 0x0012C4FC / 0x0012C55C `jal 0x0010FE30` (retail's lives sprites) -> `noir_lives_stub`: skipped while ours draw.
  * `kuro_weapon_bar` (0x0012E434) skips Arrange's bar 0x001285C0 (draw only: its one store is its own blink timer
    $gp-29052).
* The RANK bar sits at BL's 292 when BL's HUD draws (301 before, to clear retail's higher text line).
* Drawing only: nothing the game logic reads is written (the text buffer is written after the update read it).
* Differences from BL: more than 5 lives show 5 icons (BL shows 2); bombs are capped at 30 and fragments at 80 for
  the drawing; the absent-side messages are BL's free-play forms (the PS2 has no credits); the song title (row 5)
  stays, as BL also shows one.

## Checks

* Offline simulation (a scratch script, not committed): the layout code ported to Python and drawn from the patched page over MAME
  snapshots matched BL's positions (texts, lives, bombs, fragments, rail, slide) for the t4 / t3 / run1 frames.
* `scripts/make_patch.py` on a disc built without ROMs: 134,871 literal bytes of hook image (limit 163,840),
  2,149 other, longest run 34,560 (limit 40,960); the disc does not grow.
* Test define `BL_HUD_COUNTS_TEST` (test discs only): player 1 shows 7 lives / 5 bombs / 33 fragments, player 2
  4 / 3 / 25.
