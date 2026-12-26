# Phase 60: Teresa Rose's cut-in art, as the arcade draws it

OPTION → GAME SETTING → TERESA ROSE: PS2 (default) or ARCADE. The PS2 port repainted Stage 6's boss, Dr Teresa
Rose, in two texture pages: her chest and torso are painted over (white) in her full figure and in the close-up panels
of the defeat cut-in ("Dr TERESA / DEFEAT THE ENEMY"). ARCADE puts the arcade's pixels back, built by the patcher from
the user's own original Ibara ROM (`--ibara-rom`). Nothing else changes: the game, its timing and replays are the same
either way (the option is not recorded in replays and does not need to be).

## What the PS2 changed

Run 12 in MAME (arcade frame ~80580-80735) against the same replay in PCSX2 (update 76754): every piece of the cut-in
matches except the figure and two panels.

The arcade draws the cut-in from two 256 x 256 blitter VRAM pages:

| Page | VRAM | Uploaded (run 12 frames) | PS2 resource (IBARAR.PDM) |
| --- | --- | --- | --- |
| full figure | (3840, 2048) | 75285-75316 (Stage 6 boss entrance) | 849 |
| close-up panels | (5888, 2560) | 59732-59739 (late Stage 5; the page also holds Stage 5's boss panels) | 871 |

Both PS2 resources are 256 x 256 TIM2s, 8-bit indexed (image type 5) with a 32-bit CSM1 CLUT (type 3), the image at
offset 64 and the CLUT at 65600. Each is the arcade page turned a quarter turn: PS2 (row, col) = arcade (col, 255 - row)
(numpy `rot90(arcade, 1)`). Compared piece by piece (4-connected opaque areas), the mean RGB error is ≤ 17 everywhere
(the CLUT's rounding is 7-9) except panel 7 (chest, 56) and panel 8 (hips, 85), and the whole figure in 849.

The boss texture groups are u16 resource lists in the executable at 0x00223190.. (0x20 apart). Teresa's,
0x00223210: `868 849 861 873 855 172 832 862 871`; the Stage 5 boss's (0x002231F0) also lists 871.

## How the art was found

`page_uploads.lua` (MAME) logs every blitter upload into one VRAM rectangle, with its frame, from the list the game
publishes each frame at 0x0c392dd8. Run on run 12 with each page's rectangle, then
`research/phase20/map_uploads.py` maps the uploaded strips to `ibara_u2` offsets. Keep the last upload per place, in
upload order: the panels page is reused by other art before and after. The result, `patcher/teresa_atlas.json`, is
ten rectangles (coordinates and u2 offsets only); both pages rebuild from u2 exactly (every pixel equal to the
upload capture).

## The patcher (`patcher/teresa_art.py`)

With `--ibara-rom` (u2 checked by size and CRC), for each page it reads the retail TIM2 from the disc, builds the
arcade page from u2, turns it, and writes the arcade's colour into each pixel as the nearest opaque CLUT colour:

* 849: every pixel opaque in both;
* 871: only the pieces whose mean error is over 30 (the chest and hip panels); Stage 5's panels and Teresa's other
  panels keep the PS2's pixels.

The two pages are added to the archive as new entries (`bl_music.inject_entry`, the mechanism of the Black Label
select theme: the zero gap below IBARAR.PDM, which then starts lower, and one more 16-byte IBARAR.TBL record each;
with the theme they are entries 1131 and 1132). Their indices go after the tag `TERESA-ART-01` in the executable.

`inject_entry` used to take the top of the largest gap below the archive; once one entry had moved the archive's start
below the IOP files, that gap had no extent above it, so a second entry found no room. The archive's own extent now
closes the gap.

## The hook (`ps2/hooks/game_options.c`)

First try: point the Stage 6 group's 849 and 871 slots (0x00223212, 0x00223220) at the new indices. The group loaded,
but the cut-in drew the figure as a dark shape and no panels, and it did the same with exact copies of the retail
pages at the new indices: the game cannot draw a texture from an index past the retail ones (the Black Label theme
at 1130 is a sound stream, which works).

So 849 and 871 keep their indices and their disc positions are swapped. The game keeps IBARAR.TBL in RAM (pointer at
0x004FCA10, at 0x00503700 in a run): `+20 + 4 * index` is the entry's record (relative), the record's first word the
entry's offset slot (relative), and the slot its disc position (converted at load). `teresa_apply` reads the four
slots once (849, 871 and the two new entries) and writes 849's and 871's with the arcade copies' positions when the
option is ARCADE (and the new entries' with the retail ones), retail's otherwise. It checks the table's signature and
size first, and does nothing without the patcher's indices. It runs when the option is confirmed in the menu and
when the settings load (`settings.c`, bit 23 of the options word). Loads read the slot when queued, so the choice
applies from the next stage load. The Stage 5 boss also loads 871; its panels in the copy are the PS2's own.

## Checks (PCSX2)

* Run 12's replay with ARCADE set on its card (options bit 23): the defeat cut-in draws the arcade's figure and
  chest and hip panels (compared with the same frames of the retail disc); the replay plays on in sync (159 of its
  checkpoints, no difference).
* OPTION → GAME SETTING shows the TERESA ROSE row with ARCADE / PS2 like the rows above it.
* `release.sh`: both patch paths give the same disc; the new entries are 1131 and 1132 with the theme (1130 and 1131
  without NOIR MODE's theme).

## Resource 855 (the Stage 6 boss entrance banner): not altered

The Stage 6 group's 855 is the entrance banner: the "Rose Garden" strip, the purple panel with the rose, Teresa's
portrait (head and shoulders) and her name. It was checked against the user's own u2 the same way, with no MAME run:
rows of the page (turned to the arcade's layout) were searched in u2 within a colour tolerance. They are one
256-pixel-wide page there, row after row 0x200 bytes apart; the strip, panel, portrait and name match it at the
CLUT's rounding (mean RGB error 7-15 per band, the worst 8 x 8 block 26, against 56 and 85 for 871's repainted
panels). The leaf at the page's left edge has the same pixels per colour as u2's, in other colours (green on the PS2,
purple in u2): a colour change of the whole leaf, not a repaint. So 855 needs no arcade copy and the TERESA ROSE
option keeps to 849 and 871.

## Resource 840 (the bosses' group picture in the Stage 1 opening)

Found later: 840 (256 x 256, 8-bit, picture 240 x 224) also has Teresa repainted. Its rows, turned to the arcade's
layout, were searched in u2 within a colour tolerance: the page is there as 240 rows of 256 pixels from byte offset
110257136 (one rectangle). Over the whole picture the median RGB error is 15 (the CLUT's rounding); the only area over
it is PS2 rows 92-113, columns 84-105, where the arcade has her skin colour and the PS2 a pale lavender. The patcher
takes the box of rows 88-116, columns 82-106 from the arcade and keeps the rest. It is the third added entry, swapped
with 840 by the same option.
