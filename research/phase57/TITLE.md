# Phase 57: the Black Label title screen

The KURO executable shows Black Label's title art as the attract loop's default title, with Ibara's band,
silhouettes and logo over it (`ps2/hooks/bl_title.c`). Only with the user's Black Label ROM (`--bl-rom`): the
patcher builds the art from `ibarablk_u2`; without it the titles are retail.

## Retail: how the PS2 picks its title

0x00165630 runs once per pass of the attract loop: `rand(100)` (0x00110FE0); under 10 it calls 0x00165690 (the
red-sky title), otherwise 0x001657F0 (the green robot title, the usual one). Both return 1 once spawned and 0 while
their texture group (0x0012D280: 5 red, 6 green) is still loading; the selector runs again next frame then, with a
new `rand`. The earlier note that the red title comes on "the 4th loop" was one run's luck.

The titles are objects of kind 0x3E (object table 0x0045A840, 180 bytes each: +0 flags, 0x40000000 live; +4 kind;
+8 subtype; +24 sprite list; +36/+40 position; +56 tint; +169 layer) in the fixed slots listed at 0x00494920 (0-7):

| Title | Spawn table | Subtypes (layer) |
| --- | --- | --- |
| red | 0x00223100, 20-byte rows | 0 sky (PDM 900), 1 skin (871), 2-4 (all layer 23) |
| green | 0x00223070, 24-byte rows | 6, 7, 5 robot (layer 4), 2-4 (layer 23); then 0x00185F20 adds the kind 0x42 pieces |

Subtypes 2-4 are the shared overlay: the translucent band (872), the silhouettes and the logo (874).

The frontend's layer loop (0x0013D700, and the same shape at 0x0013C2xx / 0x0013DCxx) runs layers 0-23: for each it
calls 0x00116B70 (texts; the copyright line is one) when the text count 0x004774E0[layer] is nonzero, then 0x001283F0
(objects: 0x0013A390 per object, which calls the sprite routine 0x00110B70) when the object count 0x00477520[layer] is.

Found with a test build that logged every 0x00110B70 and 0x0013A390 call (caller, arguments) in a ring, read from
PCSX2 savestates of the green and red titles.

## The hook

* 0x00165638 (`jal rand`) -> `bl_title_select`, and the branch after it skipped: `rand(100)` is still called once
  per pick, so the RNG sequence is retail's. Under 20 (twice retail's odds for its rarer title, under 10): green and red take turns, green first.
  Otherwise: the red title's spawn, its sky and skin objects (slots 0, 1) cleared, our pages claimed.
* 0x001283F0 and 0x00116B70 entries -> `bl_title_layer`: at the first draw call of the frame's layer loop (the lowest
  layer with a nonzero text or object count; texts before objects), the three pages are drawn, so the copyright line
  and the overlay stay on top. (Drawn at layer 23 the art covered the copyright line, which the red title's sky
  leaves uncovered; layer 4 is not drawn at all when empty.)
* While the logo object (subtype 4) lives, the pages are registered (row 6, cols 10-12, borrowed empty texture-object
  slots, as the select screen's cols 0-7); once it is gone (`bl_title_frame`, every frame) they are given back.

## The art

The arcade (MAME `ibarablk`, `bl_title_capture.lua`: blitter uploads and per-frame job lists) draws its attract title
from frame ~1800 on. At frame 1900 (`render_blits.py log.txt 1900`) blits 397-400 are the background alone, into the
frame buffer x 32-351, y 136-375, from VRAM (688..767, 1792) and (272..511, 1792); 401-403 are BL's silhouettes,
404-405 its logo and band, 406 on the texts. `research/phase20/map_uploads.py` maps the uploads to two
`ibarablk_u2` rectangles (`patcher/bl_title_atlas.json`). The patcher turns the frame portrait (the select screen's
transform: screen row = frame column 351 - row) into three 256 x 128 PSMCT16 pages (rows 0-127, 128-255, 256-319;
240 wide), written after the tag `BLTITLE-ART-01` of a segment of its own at 0x0184FFF0 (pixels 0x01850000-0x0187FFFF:
above the carried low-RAM part, below the test traces; the phase 47 RAM map shows the game never writes there). The
tag becomes `BLTITLE-ON` plus a checksum of the pages; the hook checks both at each pick and keeps the retail titles
if either is wrong.

## Checks (PCSX2)

* Boot: the Black Label title, the copyright line on top; the attract loop runs on.
* `BL_TITLE_TEST_ALT` (test define: every other pick counts as retail's rarer one): BL, green, BL, red, BL, green.
* Start at the Black Label title: Mode Select; NOIR MODE > GAME START opens the ship select screen with its art.
