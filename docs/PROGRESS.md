# Progress report — 25 November 2026

Where Ibara Complete stands: the retail PS2 Ibara (SLPM-66301) plus **KURO**, the Black Label rules switched on
from Mode Select. Arrange stays as on the original disc, with two additions: a PRACTICE row and the
CONFIG rows PLAYER STOCK, BOMB STOCK, EXTEND, CONTINUE (K48; defaults play as retail). Delivered as `patcher/` (an
18 KB patch; no game data in the repository). Black Label art comes from the user's own `ibarablk`
ROM (`--bl-rom`).

## How far along

The percentages below are an estimate from the feature checklist (`docs/BLACK_LABEL_FEATURES.md`) and the test
matrix. They are not a measurement.

| Area | Done | Estimate |
|---|---|---|
| Disc, menus, delivery | KURO row in Mode Select, switched on instantly without a reload; patcher (Windows drag-and-drop / Python); `--bl-rom` art injection; byte-identical rebuild check; repository safety check | ~95 % |
| Video | Yoko interlaced without filtering, Tate 240p progressive, switched live and kept on the memory card | done; passed on an original PS2 (K41) |
| Player rules (F1–F7, F10) | XTC graze counter + HUD + bomb wipe; weapon stock + change button; shot levels to 6, no secret; held fire every 2 frames; 32-shot cap; pod aiming, pod fire rules, no rank per pod shot; BL hit sparks; bombs (no rank, type D by ship); straight/spread A–D; bullet cancel after bosses and mid-bosses | ~85 % |
| Rank (F8) | stored-rank format, fragment / medal / rose / item rules at BL's amounts, no time creep or shot cost (K43), bombs as BL, enemy fire timer from rank, RANK bar | ~95 % (Hadou drops done, K56) |
| Enemies and stages (G5–G7) | BL enemy HP, part HP all stages, fire timer, bullet cancel; stages 1–5 compared enemy by enemy and matching (bosses differ only by random attack choices); stage scripts diffed for all six stages, stage 5's extra waves ported (K44) | ~65 % — open: stage-6 rose form (BL type-79 roses), player-side damage |
| Presentation (F11, A1) | BL RANK bar (exact colours); BL select screen (ship → type → confirm, 60-s timer, BL layout and art, two players with the join panel (K46), BL ship-select theme from the user's sound ROMs); graze sphere and XTC popup | ~65 % (title logo; select screen: launch pad behind it K51, animation and confirm K52) |
| Arcade slowdown (phases 22, 51) | OPTION > GAME SETTING > SLOWDOWN ARCADE (default PS2): every mode (Arcade, Noir, Arrange) holds a refresh when the original arcade's predicted CPU cost passes 16.57 ms (K91; counts from the PS2 tables, the arcade's graphics uploads per stage) | ~60 % — held-out per-update accuracy 96.4 %, slowdown per second within 1.8 of 60, cost within 0.20 ms (sd) of MAME on lockstep routes; short hold bursts (event score 18 %), Noir against MAME's Black Label (no BL board; Ibara model provisional) and the real board still open |
| Game flow (G1–G3) | KURO enters through Arcade's menu; single 6-stage loop as BL (K45: no difficulty choice); stage order, opening and post-stage-6 sequence match BL (research/phase25) | ~70 % (side select) |

**Overall: roughly 70 %** toward a Black Label mode that plays like the arcade. Nearly everything the player touches
directly is done and checked against MAME. Most of what's left is enemy and stage behaviour, plus presentation.

Tests: 70 entries in `TEST_MATRIX.csv`, 44 PASS (K02–K42 pass; the S-rows are the slowdown research and console checklist, mostly READY / PENDING). Every KURO row from K02 to K30 passes; K01 (the early attract-demo
check) is superseded by K03. The rest are older optional or hardware rows. Unit tests: 64 pass.

## Done since the last report

* **KURO select screen** (K29), stage one, art from the user's ROM. The freezes on the way came from a stack-alignment
  bug in all hook code (8-byte o32 frames; a thread switch corrupted `gp`). Hooks are now built as n32 with
  16-byte frames, and a test checks every frame.
* **Hit sparks as BL** (K30). This was the "MG pod margin" item. MG pod shots per 1,000 frames: 317 → 209 (BL 208).
* Carry-over notes for the next project (`docs/NEXT_MUSHIHIMESAMA.md`).

## Next, in order

1. XTC is complete: graze sphere (K31), number popup (K32), deployed-pod requirement, graze sound (K49) and rank glow (K50).
2. Pod shot counts still apart from BL: 5-way, homing, napalm (targeting / fire rules).
3. Hadou drops: done (K56, research/phase32).
4. Stage-6 rose form: BL spawns roses ≈15 % faster and adds a type-14 barrage, so its rose core lasts ≈40 % longer (research/phase25); port from the type-74 handler. Then player-side damage.
5. BL title logo.
6. Game flow: side select done (K53).

## Since 23 November

* **Black Label ship-select theme** (K42). Decoded from the user's sound ROMs (`u23`/`u24`) and added to the
  disc's resource archive without growing it. It loops while the selector is up and stops at takeoff
  (research/phase23). It still needs a listen on hardware.
* **Rank rules** (K43). Noir dropped four Arcade rank rules that Black Label doesn't have: a harder step every
  frame, a cost per shot, a cost per item pickup, and half-size rose amounts. Rank now moves only on BL's
  events, with BL's amounts (research/phase24).
* **Stage comparisons** (K44). Stages 3–6 were compared with Black Label, and all six stage scripts were diffed.
  Stage 3 matches. Stage 5 was missing six enemy waves, and Noir now has them. Stage 4's mid-boss and boss
  timelines match (random attack choices only). After stage 6 both games run the same cutscene and staff roll (research/phase25).

## Latest (25 November)

Full update, the Codex handoff list and the hardware test list: `docs/HANDOFF_2026-11-25.md`.

* K45 fix: Noir's direct start now begins a player-1 game (the first version started player 2).
* Stage 6 measured in full: it matches BL up to the boss; the rose form differs (BL rose core ≈40 % longer).
* Two-player select (K46): player 2 joins on the select screen with Start and picks their own ship and type, as
  in BL; a mid-game join still uses CONFIG (BL shows no screen then).

## Known gaps

* The K40 build passed the full checklist on an original PS2 (K41, 23 Nov 2026).
* Fixed: the select screen shows the stage behind it (K51); Noir plays BL's music and titles (K54).
