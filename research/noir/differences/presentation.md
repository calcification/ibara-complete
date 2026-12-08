# Black Label: audio and visual presentation (BL vs arcade Ibara vs PS2 Arrange vs Noir)

Sources: BL recompilation `gen/ibarablk_drc` (function `blk_f_<addr>`), arcade `gen/ibara_drc` (`f_<addr>`), the
BL program image decompressed from `ibarablk_u4` (a sibling's `sc/ram.bin`, RAM 0C000000 + offset) and the
arcade image (`ibara_u4`, plain copy, 16-bit swapped) for table contents. Phase 11 pairing csv for BL<->arcade.
Static reading only. Tags: [read] = code path read, [inferred], [unknown].

---------------------------------------------------------------------------------------------------------------

## 1. Sound driver API (BL), and how it maps to arcade Ibara

All game sound goes through a small request layer at the end of the BL program (arcade: same code at 0C0AFxxx).
Requests are bytes in a per-code table **0C28EC84 + code** (value = pan/channel class); a per-frame driver turns
them into YMZ770 commands queued by the low-level enqueuers at 0C05F8F4..0C0600B8 (queue 0C05DB0C, 0x1C-byte
entries, 0x100 entries, lock 0C05F714/0C05F718). Every request routine is gated: nothing is queued when
0C3C848C (sound enabled) is 0, or during attract with demo sound off (0C22E015 / 0C2860FC). [read]

| BL routine | arcade | args | what it does |
|---|---|---|---|
| `0C0C20A0` | `0C0AFBA0` | (side, code) | SFX panned by player side: pan byte from 0C2074CC[0C2074D0[side]] (values 1 / 2); falls back to the other side's slot when that player record is empty. 25 call sites. |
| `0C0C2110` | `0C0AFC10` | (code) | SFX centred (pan byte 3). 53 call sites (enemy, boss, system, voices). |
| `0C0C2020` | `0C0AFB20` | (pan_index, code) | SFX with pan 0C2074C8[i] (1, 2); code 0 = stop channel 0C2074C8[i] (0C05FED8). |
| `0C0C2160` | `0C0AFC60` | (code) | request with byte 7 (channel 7 class); code 0 stops channel 7. |
| `0C0C21F0` | `0C0AFCF0` | () | random SFX: one of table 0C2074D4 = **0x9E, 0x9F, 0xA5, 0xA6, 0xA8, 0xA9** (random 0..5 via 0C062780), centred. Same table in arcade (0C1F60DC). |
| `0C0C22E0` | **BL-only** | (code, vol) | direct "play phrase `code` on YMZ channel 7 with volume/param" (0C05FD2C(7, code, vol, 0)), bypassing the request table. Used for menu/UI sounds only (below). |
| `0C0C21A0` | `0C0AFCA0` (changed) | (n) | **BGM request**: n = 0 stops channel 0 (0C05FED8(0)); else plays sequence record n of table **0C206924** (arcade 0C1F5520) on channel 0 (0C05FE4C(0, start, len)). **BL adds**: stores n in 0C3CA6F4 (current track; script `FF26` clears it). |
| `0C0C22B0` | `0C0AFDB0` | (n, x, y) | draws the "♪ title" text of track n (title table 0C2070C8; colour 0x0C040C000) via 0C0626E0. |
| `0C060078` | `0C04E7E8` | (ch, rate) | fade command (type 5) on channel ch; script `FF26` = (0, 16); also 0C0726E0/0C072750/0C072810/0C072880, boss scripts 0C0A2440, BL-only boss 0C0A3800. |

Sound codes = YMZ770 phrase numbers (phase 28). PS2 equivalent: `0x001372B0(side, code)` (request byte at
0x00497650+code; per-code cooldown 0x00497350, priority 0x00497450, volume 0x00497550), and `0x001370E0(code, vol)`
for menu sounds (= BL `0C0C22E0`'s role). PS2 bank entry = code - 57, -2 from code 128, -5 more from e>=101, -1 more
from e>=104 (phase 28): the voice codes below are in the PS2 bank.

## 2. Music

### 2.1 Track table (sequence records) [read: table bytes from both ROM images]

Record = 12 bytes per phrase: (phrase u16, volume u16, 0, loop u16). Two records = intro phrase, then loop phrase.

| n | arcade Ibara (0C1F5520) | **Black Label (0C206924)** | PS2 title (0x00211760) |
|---|---|---|---|
| 1 | phr 0x0F/0x10 vol 0x46 | **phr 0x00 vol 0x3D, looped** (the 48-s select-screen theme, phase 23) | Show Time |
| 2 | 0x11/0x12 vol 0x5A | 0x11/0x12 **vol 0** (muted; no BL stage uses it) | Sky High |
| 3 | 0x13/0x14 vol 0x46 | 0x13/0x14 vol **0x6D** | Like a Rolling Stone |
| 4 | 0x15/0x16 vol 0x46 | 0x15/0x16 vol **0x6C** | Endress Train |
| 5 | 0x17/0x18 vol 0x46 | 0x17/0x18 vol 0x64 (unused by BL scripts) | Robot No28 |
| 6 | 0x19/0x1A vol 0x50 | 0x19/0x1A vol **0x7F** | Rose Garden |
| 7 | 0x02/0x03 vol 0x46 | 0x02/0x03 vol 0x78 | (ending) |
| 8 | 0x09/0x0A vol 0x46 | 0x09/0x0A vol 0x70 | Guardian Angel (boss) |
| 9 | 0x07/0x08 vol 0x46 | 0x07/0x08 vol 0x78 | Rose of Zeal (stage-6 boss) |
| 10 | 0x06 once, vol 0x46 | 0x06 once, vol 0x6E | Game Over |
| 11 | 0x04/0x05 vol 0x46 | 0x04/0x05 vol 0x6E | Ranking (name entry) |
| 12 | 0x1B/0x1C vol 0x5A | 0x1B/0x1C vol 0x77 | Bonds of Steel |
| 13 | 0x1D/0x1E vol 0x5A | 0x1D/0x1E vol 0x7F | The Family's Work |
| 14 | 0x1F/0x20 vol 0x5A | 0x1F/0x20 vol 0x76 | Air Pollution |
| 15 | 0x21 loop vol 0x5A | 0x21 loop vol 0x7F | Mother Teresa |

Findings: (a) BL replaced track 1 (Show Time) with the select-screen theme and silenced track 2 (Sky High);
(b) BL plays every track much louder (0x6C-0x7F vs 0x46-0x5A, roughly +50-80% on the YMZ volume scale); the
relative mix vs SFX therefore differs from arcade/PS2 (phase 28 measured PS2/BL ≈ 1.4 for SFX). (c) The arcade ROM
already holds the "Arrange" tracks 12-15.

### 2.2 Who requests music [read]

| Event | BL site | track | arcade |
|---|---|---|---|
| Stage music: script `FF0F a b` | handler `0C072620`: **always plays b** (the second word), then `0C0C22B0(b, 4, 1)` title text | per stage | `0C061720`: plays **b only when mode byte 0C27DC50 = 1, or = 2 and stage 0C392B08 > 6 (2nd loop)**, else a. So arcade Ibara's 2nd loop already used the "arrange" tracks. |
| Select screen | BL-only controller `0C0B9590` (calls `0C0C21A0(1)`, sets 0C238014 = 0xE10 = 3600-frame/60-s timer) | 1 (phrase 0) | none (no select screen) |
| Game over | `0C06D950` @0C06DDAA, with SFX 0x81 then 0xC0 and a 480-frame (0x1E0) wait | 10 | `0C05DE00`, same |
| Name entry / ranking | `0C06AAD0` @0C06AEE2 | 11 | `0C059060`, same |
| After stage 6 (cutscene) | `0C06BD80` @0C06C0F2 | 7 (ending) | `0C05A280`, same |
| Stop | `0C060750`, `0C0627E0`, `0C067660`, `0C06A3C0`, `0C06AAD0`, `0C06BD80` | 0 | same set |

Per stage (phase 25, BL scripts + this table): S1 Bonds of Steel (12), S2 Air Pollution (14), S3 Like a Rolling Stone
(3), S4 Endress Train (4), S5 The Family's Work (13), S6 Rose Garden (6); boss 8 (Guardian Angel), stage-6 boss 9
(Rose of Zeal). Mid-bosses: no music change found (no `FF0F` in mid-boss sub-scripts) [inferred]. Stage clear: the
script fades with `FF26` (0C060078(0,16)) — no jingle [inferred]. Track 15 (Mother Teresa): no BL caller found in code;
only reachable from a script `FF0F` [unknown which].

PS2 Arrange: handler 0x001152E0 plays b in Arrange (phase 25). **Noir now:** Arrange column forced
(`0x00115338` -> `li v0,1`), select theme streamed as entry 1130 (phase 23, `bl_select.c`), fade 0x0010F570(0,16).
**Gap:** music assignment done; only the BL mix (louder BGM) differs — PS2 retail volumes are kept (track records
0x002FCF70 + 16(n-1), volume field) [inferred, low priority].

## 3. Sound effects and voices

### 3.1 Voice codes (both games; the per-player pairs are P1 / P2 = Bond / the second pilot) [read]

| Code(s) | When | BL site | arcade site | difference |
|---|---|---|---|---|
| 0xAC / 0xB2 | player (re)spawn, after the 0x5A launch SFX (by side) | `0C06D170` (table 0C1740F8) | `0C05B260` (0C161AC8) | none |
| 0xAA / 0xB0 | bomb start | `0C073600` (0C17E288[side]) | `0C062550` (0C16BF4C) | none (BL drops arcade's 3 rank-harder calls here) |
| **0xAE / 0xB4** | **"moan": a medal leaves/dies while no other medal is on screen and the medal ladder is at its top (next medal 0C3C53E0 == 0x12)**; the ladder resets to 0 | `0C07C910` (table 0C189BCC) | `0C06B480` (0C17783C) | **arcade picks 0xAE or 0xB4 at random; BL picks by who is playing: P1 only -> 0xAE, P2 only -> 0xB4, both -> random.** Same trigger. |
| 0x85 then 0xC1 | game start | `0C06A3C0` | `0C0588C0` | arcade also plays 0x5B on pan 1 and pan 0 (0C0AFB20) here; **BL dropped 0x5B** (its select screen plays 0x5F/0x63 instead) |
| 0x81 then 0xC0 | game over | `0C06D950` | `0C05DE00` | none |
| random 0x9E,0x9F,0xA5,0xA6,0xA8,0xA9 | big explosion / death cry (0C0C21F0) | `0C0A3290`, `0C0B5040` (x2) and **new in BL: `0C0AFF20` @0C0B022E** — boss / mid-boss death: after the death explosion (0C0BD6F0) BL plays a random one and sets the bullet-cancel window 0C2B07FC = 16 | `0C09A6D0`, `0C096790` | **BL adds the random explosion/cry on boss death** |

### 3.2 SFX that are new or changed in BL [read]

| Code | BL routine / condition | arcade |
|---|---|---|
| 0x59 (89) | graze, per grazed bullet, by side (`0C06EF50` @0C06F112); also `0C06ECD0` | the paired arcade routines (0C05F460 / 0C05F1E0) also play 0x59 (bomb-related use); the graze trigger is BL's |
| 0x4A (74) | weapon change, `0C0C22E0(0x4A, 0x40)` in BL-only `0C075AA0` | none (no weapon change); PS2 Arrange plays 74 too |
| 0x5D, 0x5E, 0x5F | item pickups type 0 / 1 (BL-only handlers `0C07CEC0`, `0C07D100`) | arcade `0C06B850`/`0C06BB60` play 0x5D, 0x5E, 0x5F and **0x9D (x4) + a table code** for the option-formation pickups; **BL drops 0x9D** (formations replaced by weapon stock) |
| 0x63 (99) | rose pickup (`0C07E440`, tail call, by side) | same |
| 0x61 / 0x60 + 0x9A | medal pickup (`0C07E5C0`, `0C07E4C0`) | same |
| 0x5F, 0x63 (ch 7) | select screen cursor / decide (`0C0B8210`) | — |
| 0x63, 0x5F, 0x4C (ch 7) | `0C06B1B0` (paired with arcade `0C0596B0`, which has **no** sounds): name-entry-type input screen — cursor 0x63, decide 0x5F, 0x4C | none [inferred: name entry] |
| 0x6C | BL-only boss `0C0A3800` (+ music fade) ; `0C0B5040` (extra call vs arcade `0C096790`) | — |
| 0x6D | BL-only enemy routine `0C090DC0` | — |
| table code | BL-only explosion emitter `0C0BE680` (code from effect byte +0x33) | — |
| 0x80 + 0x47 | `0C077230` | arcade `0C064BB0`, same |

Everything else (≈70 sites: enemy/boss SFX 0x69, 0x6A, 0x67, 0x70-0x79, 0x7B, 0x98, 0xBF, script SFX via
`FF` commands in 0C0726E0/0C072750, shots 0x4E/0x51/0x52/0x55/0x56/0x7C, 0x53, 0x54, 0x62+0x9B, 0x7D) is identical.
There is **no multiplier sound**: rose popups (section 4.1) are silent; pickups use 0x63.

**Noir now:** retail PS2 Arcade SFX + graze 89 (xtc.c, volume byte 40), weapon change 74 (Arrange path), rose 99
(bl_boss_roses.c). **Gaps:** (1) medal-chain-lost moan voice choice by alive player (PS2 retail = arcade random)
[check PS2 0x0013xxxx counterpart; visual/audio only]; (2) random explosion cry on boss/mid-boss death
(`0C0AFF20`), PS2 has no call there — add `0x001372B0`-style centred request of a random code from {158,159,165,166,
168,169} (check the PS2 bank keeps them) when Noir's boss cancel starts (`bl_boss_cancel_frame`); (3) 0x5B at game
start should be absent; (4) the BL-only bosses/enemies' 0x6C/0x6D come with their ports; (5) menu sounds of the
select/name entry (Noir's select uses its own); (6) volume mix (BGM louder in BL).

## 4. Visual flairs

### 4.1 The big numbers after bombing / boss kills = rose score popups [read]

* **Spawn.** Every rose item (type 7) gets, in the item constructor `0C07CD80`:
  `+0x54` = **(0x1000000 - rank) >> 16** (1..256; 0 -> 1; **> 255 -> 300**), `+0x58` = the larger player XTC
  quarter count (+0x280) / 8, `+0x5C` = popup delay = 1 + R32(0C239484) / ((R16(0C2974C6) >> 4) | 1). 0C239484 is
  the clear ordinal: the boss cancel `0C0BC310` counts it up, **the bomb cancel `0C06EAC0` and the enemy-kill
  routine `0C0BD880` reset it to 0**, so bomb / kill roses pop after 1 update, boss-clear roses staggered.
  The item update `0C07BA40` counts +0x5C down and at 0 calls `0C0715D0(x, y, +0x54)`. Pickup awards
  10 x (+0x54 + +0x58). So the number players see is the rank component ("multiplier"), max 300 at rank 0.
* **Popup list** (`0C0715D0`, BL-only): 256 records at **0C3CA708**, stride 0x1C, count 0C3CA704:
  {state 1, x, y (16.16), phase timer 0x2F, wobble 0x4F, value, age 0}.
* **Draw/update** (`0C06C1E0`, BL-only, from the frame routine 0C06C630; skipped while paused/attract):
  state 1 for 47 frames then state 2 for 31 frames (fade: blend 0x2040000 | timer x 0x808), then freed.
  Moves +0x2000 / +0x4000 per frame (0.125 / 0.25 px in blitter landscape axes: a slow diagonal drift). Wobble
  amplitude starts at 79 and drops by 1 per frame; each digit is offset by sine table 0C0C4468[(2i + amp) x 4]
  x amp x 4 (a decaying wave through the digits). Glyph size and colour by value:
  - <= 99: 8 x 8 digits (sprite descriptor rewritten in RAM at 0C173E80: page 4, offset -4,-4, size 0x707), fixed colour;
  - 100..199: 16 x 8 digits (0xF07), colour row animated by (age & 0xE);
  - 200..255: 24 x 16 digits (0x170F), colour cycling (age >> 1 & 7) x 0x18;
  - **300: big 32 x 24 digits** from descriptors 0C173E1C + 10 d (page 3, u 0xE0, v 0x18 d), 21-px spacing, plus
    glyph 10 (0C173E12: page 4, u 0xE8, 24 x 24 — the extra "MAX"/"x" glyph [inferred]).
  Texture list 0C173E08 (sprite ids 0x369 / 0x370 / 0x371 [inferred from the list words]).
* **Arcade Ibara:** none (no BL-only counterpart). **PS2 Arrange:** a port exists — spawn `0x001D41C0(x, y, v)`,
  renderer `0x001D3D60` (Arrange-only group loop 0x0012E370). **Noir:** `bl_boss_roses.c` uses Arrange's renderer,
  but **only roses made by Noir's boss clear get a delay; ordinary (bomb / enemy-kill) roses get none, so no
  popup** -> GAP (the most visible "big numbers after bombing" are missing). Fix: in `bl_roses_init`, give every
  type-7 rose delay 1 (ordinal 0) when Kuro is on, and keep the value 1..255/300 (already computed). Check the
  Arrange renderer's size/colour bands against the four above.

### 4.2 XTC display [read; phase 21/28]

BL shows XTC only near the player: `0C071110` (timer + "+nnnn" popup; 8 x 8 digits <= 999, 16 x 16 above) and the
rank-coloured graze sphere/glow (0C0713F2-0C071500). No BL-only routine prints a fixed XTC counter in the HUD
[inferred]. **Noir:** popup (bl_rankbar.c `bl_xtc_popup`, done), sphere + glow (done), **plus a HUD text line
"XTC nnnn" and the weapon name (xtc_hud.c) that BL does not have** -> extra, cosmetic.

### 4.3 HUD layout (all BL-only routines, drawn from 0C06C630 at 0C06CA14..0C06CA2A) [read]

| Element | BL | arcade | Arrange / Noir |
|---|---|---|---|
| **Boss gauge** | `0C0709B0`: state 0C175064 set by the boss handlers (0C09xxxx/0C0Axxxx/0C0Bxxxx); 1 = reset, 2 = width grows 1 px/frame to 222, 3 = shown (HP 0C3CC310, max 0C3CA700; displayed value 0C175068 chases by diff/8+1), HP <= 0 -> 4 = shrinks 2 px/frame then off. Built from 44-px tiles + end caps, centred; fill tint from r = HP x 255 / max: R = max(0, 255 - 2r), G = min(2r, 255), B = max(0, 2r - 255). While shown sets 0C3CC308. | none | PS2 Arrange has the port (state 0x00338B5C, gauge texture page 35). **Noir:** `boss_health.c` draws Arrange art from its own HP scan, **only if the health-bar option is on**, no grow/shrink animation, colour red/green -> partial |
| **Rank bar** | `0C0703C0` (phase 19); its y slides 1 px/frame between 0x124 and **0x114 while the boss gauge is up** | none | Noir done (bl_rankbar.c, K28), incl. the 16-px slide |
| **Lives** | `0C070650`: up to 5 ship icons 16 px apart (icon by ship +0x04 & 0xC from 0C174FF0: four 16 x 8 sprites), P1 from the left, P2 from x 0xE0 leftwards, same sliding row as the rank bar (0C3CC30C) | arcade HUD (different) | Noir: PS2 text-cell icons (row 38) -> visual gap |
| **Bombs / fragments** | `0C070730`: bomb icons (+0x25D) and fragment gauge (+0x25E), sprites 0C175014.., same row | arcade HUD | Noir: PS2 HUD -> visual gap |
| **Weapon stock** | `0C070DC0`: 7 icons (descriptors 0C17506C + 10 k: page 1, u 0x98, v 16 k, 16 x 16), order table 0C186870 = 5,6,2,0,1,4,3 (MG, 5WAY, GATLING, ROCKET, BURNAR, NAPALM, HOMING), 17-px pitch, owned/current tinted (0x5F/0x60 rows) | — | Noir: Arrange stock bar 0x001285C0 (same slots, Arrange art) + weapon name text -> art differs |
| Credits text | `0C06FDC0`: " n COIN(S) " / " FREE PLAY " strings 0C174A08.. | arcade equivalent elsewhere | PS2 own |
| Debug overlays | `0C063C36` ("typ act cde bnk hitno hitx hity hitdx hard shscr bmscr mat rev dx dy"), `0C06D830` (rank "R", gated by 0C238029) | — | not needed |

### 4.4 Explosions, flash, bullet erase [read unless noted]

* **Boss / mid-boss death** (`0C0AFF20`): death explosion 0C0BD6F0, random cry (0C0C21F0), cancel window
  0C2B07FC = 16 -> `0C0BC310` erases every enemy bullet into erase animations + one rose per hit-flagged root
  (phase 17). Noir: `bl_boss_cancel_frame` + `bl_boss_roses.c` (K68): done except the random cry and some rose drops.
* **Chained explosion emitter** `0C0BE680` (BL-only, effects list 0C28F65C, stride 0x38): each tick picks a random
  angle/radius (radius table 0C1FFFA8 by size class & 7, offsets 0C1FFEF0), spawns a child explosion through
  0C0BCA00 if on screen (x within 0xA00000+..., y window 0x780000), plays its sound code (+0x33) and counts +0x30 down
  — the long spreading explosion on big enemies/bosses. Callers via the effect table [inferred]. Noir: PS2 retail
  explosions -> likely gap [inferred; compare in MAME].
* Effect-list renderers `0C0BF790` (0C28EDBC) and `0C0BF850` (0C2975F8), both with sprite table 0C1FFD24, and the
  layer-list builders `0C07B7C0` (object banks 0C229004, lists 0C3C3FD0/0C2AC168), `0C07CA30` (items 0C3BC7CC),
  `0C07CB20` (0C22E260), `0C0AEAB0` (enemy layer lists 0C3C546A / 0C234C06 by enemy +0xA9/+0xAD): BL moved drawing
  into per-layer passes. Draw order may differ from PS2 (e.g. items over/under explosions) [inferred].
* Screen flash: no BL-only flash routine found [unknown]; `0C0C1500` is a fragment of the background line-copy
  routine (320 rows, list 0C3C415C), not a flash.

### 4.5 Select / result / name-entry screens

* Select screen `0C0B8210` + controller `0C0B9590` (60-s timer, music 1): Noir done in part (bl_select.c, phase 20).
* Name entry: BL `0C06B1B0` adds channel-7 menu sounds [inferred]; layout not examined [unknown].
* Stage clear / result tally: no BL-only result-screen code (stage end goes through the shared scene scripts and
  `FF26` fade) [inferred].

## 5. Classification of BL-only functions that are not enemy-specific

| BL addr | size | class | note |
|---|---|---|---|
| 0C002AC4, 0C002B7C, 0C051838, 0C05C030, 0C05C670..0C05C6CC | 3-57 | boot / hardware init stubs | called from reset 0C000000 / small setters (0C002C04) |
| 0C055ED8 | 12 | init | clears 500 entries at 0C05202C |
| 0C0627B0 | 14 | system flag | toggles 0C228BF4 (1/2), clears 0C28F610 |
| 0C063C36 | 425 | debug overlay | hit/rank debug text |
| 0C06A380 | 26 | math helper | octagonal distance max+min/2 (item attraction) |
| 0C06C1E0 | 396 | **visual: score popups** | section 4.1 |
| 0C06D6E0 | 18 | game start | rank = 0C237C0C, clears 0C3C4164/5, 0C3CA6FC, 0C3C86D4 |
| 0C06D830 | 77 | debug overlay | rank text, gated by 0C238029 |
| 0C06E0E0 | 90 | text helper | number printing (debug, attract) |
| 0C06FDC0 | 73 | HUD text | credits / FREE PLAY |
| 0C0703C0 | 212 | **HUD: rank bar** | Noir done |
| 0C070650 | 78 | **HUD: lives icons** | gap (visual) |
| 0C070730 | 249 | **HUD: bombs / fragments** | gap (visual) |
| 0C0709B0 | 363 | **HUD: boss gauge** | Noir partial |
| 0C070DC0 | 296 | **HUD: weapon stock icons** | Noir uses Arrange bar |
| 0C071110 | 418 | gameplay+visual: XTC timer, popup, glow | Noir done |
| 0C0715D0 | 34 | **visual: popup allocator** | section 4.1 |
| 0C072520, 0C073730, 0C0ADA50/60/70, 0C0B1BFC | 1-7 | stubs / tail fragments | — |
| 0C0734D0, 0C075AA0, 0C075C00, 0C077140 | — | gameplay: weapon stock / change (0C075AA0 plays 0x4A) | other topic |
| 0C076380, 0C0779B0, 0C07C160 | — | gameplay: shots, pods, item update | other topic |
| 0C07B7C0, 0C07CA30, 0C07CB20, 0C0AEAB0, 0C0BF790, 0C0BF850 | — | render passes (layered draw) | section 4.4 |
| 0C07BA40 | 307 | item update incl. popup delay | section 4.1 |
| 0C07CEC0, 0C07D100 | — | item pickups type 0/1 (sounds 0x5D/0x5E/0x5F) | section 3.2 |
| 0C07E92C, 0C07E9A0, 0C07FA90 | — | enemy drop helpers | enemy topic |
| 0C0B8210, 0C0B9590 | — | select screen + controller | section 4.5 |
| 0C0BC310 | 77 | bullet cancel-all into erase animations / roses | phase 17 |
| 0C0BE680 | 159 | **visual: chained explosion emitter** | section 4.4 |
| 0C0C1500 | 62 | background line-copy fragment | — |
| 0C0C22E0 | 10 | **sound: direct channel-7 phrase** | section 1 |

## Gap list

| Feature | BL | Noir now | Gap | Priority | Where to implement |
|---|---|---|---|---|---|
| Rose score popups for bomb / enemy-kill roses | every rose pops its rank value (1..255, 300) after 1 update; boss-clear roses staggered | only boss-clear roses (bl_boss_roses.c) | **missing for bomb roses** | medium (visual, very visible) | `bl_roses_init`: delay 1 for every type-7 when kuro_on |
| Popup look (sizes 8x8 / 16x8 / 24x16 / 32x24 at 300, colour cycling, decaying wobble, 47+31 frames) | 0C06C1E0 | Arrange renderer 0x001D3D60 | verify / tune | medium | compare 0x001D3D60 with section 4.1 |
| Boss gauge | always on for bosses, grow/shrink animation, BL colours, HUD row slides 16 px | optional, own HP scan, Arrange art | partial | medium | boss_health.c: default on in Noir, BL state machine and colours |
| Lives / bombs / fragment HUD | 0C070650 / 0C070730 sprite icons on the rank-bar row | PS2 text-cell HUD | different | medium (visual) | new HUD hook with BL art via bl_tex.c |
| Weapon stock icons | 0C070DC0 BL icons | Arrange stock bar + name text | art differs | medium | bl_tex.c page + 0x001285C0 hook |
| XTC fixed HUD line | none | "XTC nnnn" + weapon name (xtc_hud.c) | extra | low | option to hide in Noir |
| Boss-death random cry/explosion SFX | 0C0AFF20: random of 0x9E,0x9F,0xA5,0xA6,0xA8,0xA9 | none | missing | medium (audio) | with bl_boss_cancel_frame |
| Medal-chain-lost moan | 0xAE if only P1 plays, 0xB4 if only P2, random if both | PS2 retail (arcade: random) | minor | low | PS2 counterpart of arcade 0C06B480 |
| Game-start 0x5B | absent | PS2 retail plays it [inferred] | minor | low | skip the request in Noir |
| Chained explosion emitter | 0C0BE680 | PS2 retail explosions | unverified | medium (visual) | MAME vs PCSX2 compare first |
| Music assignment | b-column; select theme | done (K53/K54) | done | — | — |
| BGM / SFX mix | BGM vol 0x6C-0x7F (arcade 0x46-0x5A) | PS2 retail volumes | louder BGM in BL | low | PS2 track record volume field |
| Menu sounds (select, name entry) | ch-7 0x5F/0x63/0x4C | Noir select uses PS2 menu sounds | minor | low | bl_select.c |
