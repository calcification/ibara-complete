# Noir vs Black Label: the differences guide (2026-12-08)

Noir runs on the PS2 port's engine: the Arcade path plus Arrange pieces and our KURO hooks. This guide lists
every way it differs from the arcade Black Label (BL, MAME `ibarablk`) that we know of: what BL does, what Noir
does today, and where the fix goes. It is the worklist for the Noir splits. Replay-visible items come first,
because they also break sync with MAME runs.

**Sources.**
- **Booklet.** The 2006 INH DVD booklet (English translation in ibara360 `tools/book/ibarabook_en.txt`, BL system
  chapter, lines 705–930). It is the only first-hand rules text found.
- **Code.** A static reading of BL's program against original Ibara and against the Arrange rebuild, from
  ibara360's annotated SH-3 recompilations (`gen/ibarablk_drc`, `gen/ibara_drc`, `gen/ibaraarr_drc`). Routines are
  matched with research/phase11's function map. BL's data tables are LZSS-packed in U4 above 0x51000 (word-swapped;
  the decoder is at `0C002AC4`); unpacked, the image gives the tables' contents.
- **Run 1.** The user's Black Label run `ibarablk_run_20261208_154549` (81,942 frames, all six stages, spread D).
  It is used here for rank checks.

The detailed reports, each with its own gap table and per-claim confidence tags, are in `differences/`:

| File | Topic |
|---|---|
| [web_and_booklet.md](differences/web_and_booklet.md) | Booklet and web facts, with sources |
| [rank.md](differences/rank.md) | Every writer and reader of BL's rank |
| [player.md](differences/player.md) | Ship, shots, pods, bombs, Hadou, death, XTC |
| [scoring_items.md](differences/scoring_items.md) | Roses, medals, items, magnet, drops, extends |
| [enemies_bullets.md](differences/enemies_bullets.md) | Enemy bullets, emitters, bosses, stage code |
| [presentation.md](differences/presentation.md) | Music, sounds, voices, popups, HUD |

Tags used below:
- **[read]**: a code path read in BL's program.
- **[booklet]**: stated in the booklet.
- **[run1]**: seen in the user's run.
- **[?]**: inferred or unverified. Check it in MAME before porting.

Rank values are stored values: 0 is hardest, 0xFFFFFF easiest. "Harder by d" means the stored value drops by d.

## 1. The rules in one page (BL as the booklet states them)

- **Buttons.**
  - A: shot. Holding it gives super-rapid fire, slows the ship, and sends the options after enemies.
  - B: bomb, or the Hadou Gun when you hold a large bomb.
  - C: full auto.
  - D: option change.
- **Ships.** Either ship can be picked on either side, with types A–D. Shots and speeds are Ibara's (Phase 13).
  Ships are coloured by side.
- **Shot.** The Special Power-Up just takes enough shot items. **While not shooting, the ship pulls in nearby
  items**, from a wider range with the slower ship.
- **Options.** One option item gives all three pods. Other kinds go into a stock and D switches between them.
  - There are no special formations, and options no longer depend on the ship.
  - With every kind owned, every small air enemy drops an item. Ground enemies that drop a bomb item drop it
    however they die.
  - The Gatling leans with the stick and the Napalm against it.
- **Baradise.** Any bullet cancel turns each bullet into an Opal Rose worth 10. Each rose pays (rank multiplier
  1–300 + XTC/2) × its value, and only the rank multiplier is shown.
  - The cancels are bombs, mid-boss and boss form changes and kills, the Stage 1 large buildings and the Stage 2
    medium tanks.
  - Roses are collected automatically. Merging adds their values together.
- **XTC.** With pods out and A held, grazing counts up to 9999.
  - It is wiped by a bomb, by starting to aim the Hadou, or after about 3.5 s without a graze.
  - Death and rose pickups do not wipe it.
  - The graze range grows with rank. Graze points depend on the number of bullets inside the range, not on XTC.
- **Hadou.** The shockwave still cancels bullets but makes no roses. Bullets cancelled by the **tip** turn into
  medals. It bursts on weak enemies too.
- **Rank.** A gauge sits under the high score. Rank moves much faster than Ibara's, and **high medals push it up
  hard**. Collecting roses brings it down.
- **Death.** All stocked options are released and the equipped one is lost. The bomb refill is 1 large stock
  (Ibara: 20 small). Released items bounce off the screen sides instead of leaving.
- **Extends.** Every 10,000,000 (Ibara: every 1,000,000).
- **Bullets.** Enemy bullet hitboxes are much smaller than Ibara's (web). BL has its own bullet art.

## 2. Worklist, replay-visible (fix in this order as splits reach them)

| # | Item | BL | Noir now | Fix | Src |
|---|---|---|---|---|---|
| R1 | Start y | 469 | 480 | stage-start hook | [run1][read] |
| R2 | RNG cadence | seed advances every other update; draws per shot, per death drop, 8 per Hadou update | every update | RNG hook | [run1][read] |
| R3 | Bullet trail particles | removed from the bullet update | PS2 spawns one per period per bullet, with a rand() each (`0x00124FC4`) | KURO word `0x00124E40`: branch to the exit `0x00125214` [?] | [read] |
| R4 | Retail graze score | none: points come only through XTC (+10, +110 at rank 0); touching an enemy gives no points | done: both adds sit in 0x0012A680, which Noir replaces whole (`noir_graze_entry`) | — | [read] |
| R5 | XTC side | one player per frame, (tick + 1) & 1 | own toggle in xtc.c | use the game tick | [read] |
| R6 | Slow while firing | counter 0..4 while A is held, speed × (1 − n/10) (60% after 4 frames) | none | move-routine hook | [read] |
| R7 | Shot slot cap | 16 tapping, 32 holding, 10 with two players | done (format 1017): `0x0013AD14..0x0013AD28` pick 16 or 32 by the held-frame counter | — | [read][measured] |
| R8 | Start rank | rank = cap = 0xFFFFFF at game start | probably Arcade's 0xD00000 [?] | KURO game start | [read][run1: Stage 1 starts at ffffff] |
| R9 | Harder clamp | a step ≥ rank lands on 0 | Arcade helper `0x00129DF0` skips the step | take Arrange's store-0 path | [read] |
| R10 | Full-bomb item (type 5) | harder by 0x400000 on every pickup | Arcade amount | `0x0012F570` literal | [read] |
| R11 | Boss part kills | harder by 0x100000 per part while the boss gauge is live (11 sites) | none | per-boss hook | [read] |
| R12 | Boss kill | harder by 0x40000 + 16 × score word (+0x40), under a score limit (9 sites); boss parts −0x100000 while the gauge state is 3 (11 sites) | done (format 1017): the PS2's Arrange code has both (gauge state `0x00338B5C`, machine `0x00128960`); Noir takes it | — | [read][measured] |
| R13 | Stage-adjusted rank in three more readers | rank − stage × 0x100000 (floor 0) in the Stage 4 boss spread `0C09CB10`, the Stage 5 boss pattern choice `0C0B5BF0` and `0C0B2E90` | done (format 1018): `bl_s4_rank` (0x001A667C), `bl_s5_rank` (0x001718EC), `bl_s2_burst` (0x001A2C70) | — | [read] |
| R14 | Boss intro | emitters silent from the intro object's spawn until its timer passes 0x807; on Stages 1 and 6 the leftover non-boss enemies are killed (0xFF damage) | done: wipe (format 1017), emitter silence and the damage bypass (format 1018, `bl_intro_flag`) | — | [read] |
| R15 | Emitters during boss cancel | the twelve emitters (`0C0BA480`..) return 0 at entry while the cancel counter (`0C2B07FC`) runs | done (format 1012): `noir_fire_gate_*` refuse while `bc_left` > 0 | — | [read][measured] |
| R16 | Rose scoring for all roses | 10 × (rank part + XTC part); popup delay 1 + ordinal / ((bullets/16) \| 1); merges add up | only boss-clear roses (`bl_boss_roses.c`); bomb, shot-cancel and drop roses pay 100/200/400/800 | drop the boss-only condition | [read][booklet] |
| R17 | Rose motion | frozen until the popup; then fall (gravity −0x800 to −3.0); after 32 frames home on the nearest player at 7 px/frame, 1/4 easing; wobble after the script ends | arcade rose motion | rose-update hook (type 7) | [read][booklet] |
| R18 | Item magnet | items of types 0–6 home at 5 px/frame (1/4 easing) while the player is alive and not shooting, radius (0x60 − speed >> 12) << 17 ≈ 80–124 px | none | item-motion hook | [read][booklet] |
| R19 | Item bounce and fall | bounce at x 372/652; terminal velocity −3.0 fixed | removed at the sides; rank-based terminal velocity [?] | same hook (Arrange already does both) | [read][booklet] |
| R20 | Weapon drop choice | first unowned weapon in the order MG, 5WAY, gatling, rocket, burner, napalm, homing; random once all are owned | done (format 1018): the PS2's Arrange path of 0x001306D0 has this rule; KURO drops its Arrange gate (0x00130904) | — | [read] |
| R21 | Drops with full stock | every kill drops an item | no [?] | enemy-drop hook | [read][booklet] |
| R22 | Pod formation per weapon | per-weapon table, copied on every change | BL's pod turn uses it (format 1010, `noir_pod_turn`) | other pod code | [read][measured] |
| R23 | Pod fire volume | reference | homing −19.7 %, 5-way −11.9 % (phases 40/41) | open | [run] |
| R24 | Death | all pods lost, −1 shot level; one-player stock cleared, one item per other owned weapon (2 RNG each); always a type-4 drop, 0xD when no weapon dropped, 4 and 5 at 0 lives | drops done (format 1017): Noir takes the PS2's Arrange path of 0x00139050 / 0x00139260 (BL's drops, at once; no 90-frame explosion); pods and shot level unverified | — | [read][booklet][measured] |
| R25 | Respawn | +40 fragments (= +1 bomb, max 4), 240 frames invincible; a game starts with 1 bomb, 0 fragments | fragments done (format 1009: 0x0012D5E0 adds 40; replays carry BL's start bytes); rank = cap on respawn done (format 1017: the PS2's Arrange path of 0x00138F60); the rest unverified | respawn hook | [read][booklet][measured] |
| R26 | Auto-bomb | not in BL | option spends the stock | forced off in Noir replays | [read] |
| R27 | Stage 6 boss | `0C0A3800` is a 4,315-instruction rewrite; first core ~55 % longer | PS2 type-74 code | decode | [read][phase37] |
| R28 | Streak secrets | streaks written, never read | the arcade type-0 secret may still fire | skip it | [read][?] |
| R29 | Full-medal moan voice | `0xAE` (P1) / `0xB4` (P2) by player; random only with 0 or 2 players | random (uses the RNG?) | item-removal hook | [read] |
| R30 | Player hit box | half 1.0 × 1.0 at x + 2.0 for every ship (0C17E12C) | done (format 1014): `noir_graze` uses it; the PS2 lists have 2.0 × 1.0 at x ± 2.0 | — | [read][measured] |
| R31 | Bomb-piece damage (object types 1 and 2) | set 1 (flying) 20, set 3 (stuck to an enemy) 2 (table `0C185B78`) | done (format 1016): the PS2 table's 50 and 3 patched to BL's | — | [read][measured] |

## 3. Worklist, presentation (no effect on sync)

| # | Item | BL | Noir now |
|---|---|---|---|
| P1 | **Rose multiplier popups** (the big numbers after bombs, boss kills and stage ends) | every rose pops its rank part, (0x1000000 − rank) >> 16 (1–255, 300 above 255): 8×8 digits up to 99, 16×8 to 199, 24×16 colour-cycling to 255, big 32×24 digits plus an extra glyph at 300; wobble 79 decaying by 1 per frame, 47 frames then a 31-frame fade | only boss-clear roses, Arrange's renderer `0x001D3D60` |
| P2 | Boss gauge | always on: grows 1 px/frame to 222, shrinks 2 px/frame on death, blue → green → red; the HUD row slides 16 px | optional, Arrange art, no animation |
| P3 | HUD | lives and bomb/fragment icons on the rank-bar row; BL weapon-stock icons | PS2 text HUD, Arrange stock bar, extra "XTC nnnn" and weapon-name lines |
| P4 | Bullet art and colours | BL's own art; colour is passed by each enemy and the family by a design byte | Arcade art. Try Arrange's COLOR design first, then compare with a BL capture |
| P5 | Boss and mid-boss death cry | one random of `0x9E`, `0x9F`, `0xA5`, `0xA6`, `0xA8`, `0xA9` with the cancel | none |
| P6 | Music | script column b everywhere; select theme in track 1; louder music (volume 0x6C–0x7F against 0x46–0x5A) | column b and select theme done (K53/K54); volumes are retail |
| P7 | Voices | bomb `0xAA`/`0xB0`, respawn `0xAC`/`0xB2`, full medal `0xAF`/`0xB5`; start `0x85` + `0xC1`, no `0x5B` | retail |
| P8 | Explosions | chained emitter `0C0BE680` | retail, not compared |
| P9 | Rank bar, select screen, graze sphere, XTC popup, rank glow, XTC sound | done (K28–K53) | — |

## 4. The last boss and "zero to full in one Hadou"

The user reports that a single Hadou at the last boss takes the rank gauge from empty to full. Our reading:
- Roses are BL's only easing source, and the Hadou makes no roses. So the jump runs toward hardest (stored value
  to 0).
- The Hadou tip turns cancelled bullets into medals. Each medal is harder by level × 0x20000, up to 0x240000 at the
  top of the ladder.
- Boss parts destroyed under the live gauge add 0x100000 each (R11).
- The clamp (R9) lands the total on exactly 0.

Noir has the medals (phase 32) but neither the clamp nor the part kills. Run 1 shows sharp drops in Stage 6, for
example frames 72215–72270, from a38c7f to 160fff in 55 frames.

**To confirm:** run a MAME write tap on `0C297A3C` that logs the caller of each write over that window (phase 24's
`bl_rank_bomb.lua` pattern).

## 5. Rank in run 1 (measured)

- **Stage 1** starts at 0xFFFFFF (R8).
- **Big easing jumps.** Rank often rises in one frame from 0 or the middle of the scale to 0xFFFFFF. These are rose
  pickups capped at the maximum, for example the four steps 0 → 0x300000 → 0x840000 → 0xCC0000 → 0xFC0000 at
  frames 13990–14004.
- **Time at rank 0, by stage:**

  | Stage | 1 | 2 | 3 | 4 | 5 | 6 |
  |---|---|---|---|---|---|---|
  | Frames at rank 0 | 628 | 570 | 3,470 | 0 | 929 | 2,256 |

  The clamp makes this common, so R9 matters early.

## 6. Open questions

- Whether the kill-rank epilogues (R12) fire in practice. Phases 13 and 24 never saw them in Stage 1; a rank tap
  over run 1 settles it.
- BL's bullet art and its pod-formation table. Both need the unpacked U4 image or captures.
- Death in BL: does rank change? The code says no (only the select-screen flag resets it); the web says it resets.
  Check run 1's deaths.
- The type-55/56 intro objects: BL places 18, the PS2 6 (phases 14–15; stale: run 1's enemy counts now match).
- Name entry, continue and result screens: not read.
- Kill scoring: not analysed.
