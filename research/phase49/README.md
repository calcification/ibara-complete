# Phase 49: PS2 Arcade replays in lockstep with the original arcade (2 December 2026)

Goal: play a PS2 Arcade replay's inputs in MAME's original Ibara (`ibara`, U4 CRC `d5fb6657`, MAME master `50a26b44`,
docs/MAME_REFERENCE.md) with no drift, so that every remaining difference is a port difference (and the same run gives
the arcade's slowdown).

## Tools

* `ps2/hooks/rpl.c` `RPL_XTRACE` (test define): per recorded update, 32 bytes from `TRACE_LO`: RNG seed,
  scene << 24 | stage tick, P1 x << 16 | y, P1 score, live enemies, live enemy bullets, the sum of the live enemies'
  types, stored rank.
* `tools/replay_inputs.py`: also reads a bare REPLAY.DAT (e.g. from RAM at 0x01D00000) and writes the start state the
  arcade needs (`seed0`, `frames0`, `xy0`, `rank0`, `fire0`).
* `tools/arcade_sync.lua`: coin, start, hold the first recorded input through the opening, and at the arcade's first
  Stage 1 update (scene 2) give it the PS2 start state; then one recorded update per arcade game update (gameplay
  tick 0x0C21F880), logging the same columns as `RPL_XTRACE`.
* `tools/arcade_sync.py`: the first update where each value differs, and the rows around the first difference.

## Arcade addresses (ibara)

| What | Address |
| --- | --- |
| RNG seed (same LCG as the PS2: `x * 0x41C64E6D + 0x3039`; `rand` 0x0C0AFE40 returns `((seed+1) >> 16) & 0x7FFF`) | 0x0C1F6178 |
| `rand(n)` | 0x0C050D70 |
| scene / stage byte (2 = Stage 1) | 0x0C392B08 |
| gameplay tick | 0x0C21F880 |
| stored rank | 0x0C27DFF8 |
| P1 record (stride 0x280; the PS2's is 0x290 with 0x10 more before +0x250) | 0x0C283794 |
| enemies (192 x 0xB4), enemy bullets (256 x 0x54) | 0x0C26CD40, 0x0C27E0FC |
| stage script pointer; script clock (s16, compared with each record's time) | 0x0C2859A0; 0x0C283CA4 |
| script command table (by the command's low byte); a handler returning 0 retries next update | 0x0C163354 |
| auto-fire bytes (fired, hold, counter, period, rapid timers) = PS2 player +607..+613 | P1 +600..+606 |

The program ROM is stored as little-endian 16-bit words (32-bit literals have their halves swapped).

## Findings

1. **Determinism.** Both games use the same generator. The arcade resets the seed at every game start (seed 0, first
   value 0x3039), so an arcade game is fully determined by its inputs. The PS2 does not reset it: its seed comes from
   the boot and menu path (the same 0x69D8BD19 in two cold-boot PCSX2 runs with the same menu inputs).
2. **With the PS2 start seed, rank, position and auto-fire state injected, the RNG stays in step for 277 updates**,
   score to update ~371, and position to ~840. Without the auto-fire state it split at update 1 (the arcade saw a new
   press of shot and fired at once).
3. **Disc loading (the main source of drift).** In the PS2 run the Stage 1 script waited 342 updates (5 to 346) on
   FF27 (texture queue empty), and 34 enemy spawns found their textures not yet resident. The arcade's script has no
   such command. Its first enemies (three type 54) appear at update 36; the PS2's at update 355. The first RNG split
   (update 278) is a timed object drawing 2 updates earlier on the arcade. For lockstep, the arcade must repeat the
   PS2's recorded waits: every replay already records each FF27/FF28 answer and residency miss per update (format 4+
   loader gates). Next step: stall the arcade's script at the same point (the script is in RAM: a barrier record time,
   or a stub on the table entry) and skip the spawns the PS2 missed.
4. **Rank creep.** From the first update the arcade's stored rank creeps by 0x10 per update (time creep); the PS2
   Arcade rank stays flat at the start (0xCFE3B4 for the first ~600 updates in run b1) and the replay's per-update rank
   field is 0. Possibly paused during loading on the PS2, possibly a port difference; to check once loading is matched.

## K88: the PS2 seeds each game as the arcade does (K89: with OPTION > GAME SETTING > RNG ARCADE)

Since K89 this is the RNG ARCADE setting (PS2, the port's carried-over seed, is the default). `game_start.c`
`game_seed_reset`: on a game's first update (and after a retail restart, `rpl_restart_loaded`) the seed
is 0x3039 in Arcade and Arrange (original Ibara: the value at the opening's tick 0) and 0 in Noir (Black Label). MAME
0.264 `-nodrc`, both sets: the arcade writes it on the update the gameplay tick restarts at 0, and nothing draws a
random number during the opening. PCSX2 checks:

| Run | Stage 1 start seed |
| --- | --- |
| Arcade, no input until Stage 1 (c2) | 0x3039, as the arcade; P1 at (66, 480), as the arcade |
| Arcade, shot held from the menu (c1) | 36 steps after 0x3039: the opening's volleys (`rand(4)` per shot) |
| Noir, select confirmed, no shooting (ni) | 0, as Black Label |
| Noir, shot held through the takeoff (nz) | 206 steps after 0 |

For lockstep recordings, set RNG to ARCADE. With no state injected at all (`INJECT=0`), run c2 against the arcade matches as far as the injected runs did: seed to
update 277, score to ~405, position to ~560; the first differences are again the disc wait (enemies from update 36) and
rank (the PS2's stored rank at Stage 1 is 0xCFE52C, the arcade's 0xCFEC00; the arcade creeps 0x10 per update).
Replays keep their recorded `seed0`, so older recordings play as before.

## Runs

| Run | Updates | Result |
| --- | ---: | --- |
| a1 (PCSX2 Arcade NORMAL, shot held, weaving) | 2,351 | seed in step to update 277 after the auto-fire fix |
| b1 (same route, wider trace) | 2,375 | seed to 277; enemies differ from 36 (loading); rank from 1 |

## Stage 1 loading diagnostic

A fresh 1,500-update Arcade Normal recording on PCSX2 2.8.2 reproduced the FF27 wait and the 34 failed
residency checks. The route holds shot and makes four brief direction changes. The arcade runs use
MAME 0.276 and the verified original `ibara` set. Each column reports the first differing update.
Updates are zero-based.

| Start state aligned to PS2 | Stage scroll | RNG seed | Live enemies | Score | Enemy bullets |
| --- | ---: | ---: | ---: | ---: | ---: |
| Start-state injection only | 32 | 278 | 36 | 315 | 376 |
| Add FF27 wait | 544 | 597 | 355 | 679 | 679 |
| Add FF27 wait and type-76 retry | Matches all 1,500 | 622 | 355 | 679 | 704 |

* **FF27:** The PS2's script cursor remained at `0x001EB03E` with zero scroll while FF27 returned busy
  on updates 5–346. Success is also in the update 346 gate list because the next pre-update loader poll
  is stored with the preceding update. Holding the arcade script command at `0x0C1EEFDC` through 346
  moved first scroll from update 32 to 351 and the first type-54 spawn from 36 to 355. The PS2 had two
  type-54 enemies on update 355 and three on 356. The arcade created one per update and caught up at 357.
* **Residency:** Type 76 retried the same PS2 script record `0x001EB064` once per update from 413
  through 444. Its check succeeded at 445, and the wave was live at 446. With FF27 matched but no
  residency barrier, the arcade's five type-76 enemies arrived at 414. Delaying the equivalent arcade
  record `0x0C1EEFF0` until update 445 aligned their arrival, their disappearance and the scroll through
  the entire sample. The remaining misses (type 13 at 594 and two type-15 checks at 1400) require
  their individual factory sites to be mapped.
* **First remaining RNG difference:** At update 622 both runs have two type-13 enemies and the same
  integer scroll (520) and P1 position (66, 389). The PS2 type-13 check was ready at 621. The arcade
  seed is exactly one LCG step ahead (`0x979ACDEB → 0xA6697748`). At 627 both advance twice and the
  one-step difference persists. Trace the type-13 creation path and the arcade RNG caller before
  changing spawn or seed behavior. The first score difference at 679 remains open.
* **Rank:** The PS2 loader flag is still set through update 376, even after the FF27 cursor advances.
  The retail EE rank path at `0x0012E478` reads the flag and branches past time creep when it is set.
  In this run the stored rank first falls at update 378. The arcade starts its `0x10` per-update
  decrement at update 1, including when its script is held. A script barrier reproduces command
  timing while the rank update remains native on the arcade.

The injected baseline and two-barrier runs each produced byte-identical logs on repeat. A separate
`INJECT=0` run kept the native arcade seed, rank, position, auto-fire state and script. It had one
game update per refresh throughout this route on MAME 0.276. Use the pinned CV1000 build documented
in [MAME_REFERENCE.md](../../docs/MAME_REFERENCE.md) for slowdown measurements.

### Reproduce the loading diagnostic

Build a local source disc with `RPL_XTRACE_LOADER` using the EE cross toolchain on PATH. The trace has 12 little-endian words
per update at `0x01900000` and room for 13,000 updates. Use the normal game-over or pause exit to finalize
the replay, then save a PCSX2 state before starting another run. The trace and replay stay local.

```sh
python3 -c 'import sys; sys.path.insert(0, "scripts"); import build_black_label_iso as b; b.build_ee_hooks.HOOKS["kuro"]["defines"].append("RPL_XTRACE_LOADER"); raise SystemExit(b.main())' \
  'Ibara (Japan).iso' --no-noir --output trace.iso
python3 tools/arcade_trace_ps2.py arcade.p2s local-trace
```

Use fresh cfg and nvram directories for each MAME run:

```sh
REPLAY=local-trace/inputs.txt OUT=arcade.txt \
LOADER_GATES=local-trace/gates.tsv MATCH_RESIDENCY=1 \
mame ibara -rompath ROMS -nothrottle -video none -sound none -skip_gameinfo \
  -noreadconfig -cfg_directory FRESH_CFG -nvram_directory FRESH_NVRAM -nonvram_save \
  -autoboot_delay 0 -autoboot_script tools/arcade_sync.lua
python3 tools/arcade_sync.py local-trace/ps2.txt arcade.txt
```

To repeat the control, omit both loader variables. For the native cadence control also set `INJECT=0`.
The last MAME column is the refresh index. The optional barriers target only these two opening
commands. The Lua script checks the cursor at each barrier endpoint so a different route or build
that reaches the gate at a different update fails instead of silently shifting the result.

## Rank and the first combat differences

The [arcade rank-rule handoff](../../docs/HANDOFF_TO_CLAUDE_ARCADE_RANK.md) documents the
follow-up PS2 prototype, its matching rank trace through update 746 and the global-option integration.
Its [Stage 1 entry experiment](../../docs/HANDOFF_TO_CLAUDE_ARCADE_RANK.md#stage-1-entry-normalization)
matches native Arcade Normal entry rank using the actual rank sampled at gameplay tick 320.

Both loader barriers were enabled in every run below. On two Arcade Normal replays, feeding
the PS2's recorded rank to MAME left the early combat differences at the same updates.
`RANK_TRACE` writes the PS2 rank after each MAME sample. The next update can still apply its
native rank changes. Around the first combat differences, the sampled rank with this correction was
one stored unit above the PS2's. Without it, the gap was about 6,700 units on a 24-bit scale.

| Replay | First PS2–MAME score difference, either rank | First PS2–MAME bullet-count difference, either rank | First combat change in MAME when feeding PS2 rank |
| --- | ---: | ---: | --- |
| Original 1,500-update run | 679 | 704 | Enemy count at 1216, bullet count at 1217 |
| New 1,501-update combat trace | 681 | 704 | Bullet count at 1014 |

On each replay the two MAME combat logs for updates 600–799 were byte-identical with and without
rank correction. A separate sensitivity control held MAME's stored rank at zero (hardest) and
advanced its first volley to update 632 on the original route. The small measured rank gap
can affect later play. It did not explain the first kill or volley differences.

The new trace records individual enemies and bullets. The first type-13 plane appears at update
622 with 1 HP, a 200-point base value, and X = 368 in both engines. Its Y is **448 on PS2 and
559 in MAME**. The initial position already differs before the plane starts moving. MAME's
rank correction leaves both the plane and its companion record at Y = 559.

To isolate the position, the `TYPE13_LANE_TRACE` run moved just that plane and its companion
to Y = 448 at creation. It left subsequent spawn positions and the RNG seed under native control.

| New combat trace | First score increase | First two enemy bullets | First differing cumulative score | First differing bullet count |
| --- | ---: | ---: | ---: | ---: |
| PCSX2 | 681 (+210) | 726 | — | — |
| MAME, either native or PS2-matched rank | 693 (+210) | 704 | 681 | 704 |
| MAME, first plane Y matched | 681 (+210) | 726 | 693 | 799 |

The changed Y is sufficient to reproduce those two event timings in this route. The volley at
726 still originates from different coordinates, and the seed difference at update 622 remains.
The trace does not establish which calculation chose the different lane.

### Reproduce the combat comparison

Add both `RPL_XTRACE_LOADER` and `RPL_XTRACE_COMBAT` to the local source builder's KURO defines.
After recording a game and saving state, export with `python3 tools/arcade_trace_ps2.py arcade.p2s
local-trace --combat`. Use the loader run above with `COMBAT_OUT=arcade-combat.txt`, then rerun in
fresh MAME directories with `RANK_TRACE=local-trace/ps2.txt`. For the position experiment, add
`TYPE13_LANE_TRACE=local-trace/combat.txt` and repeat with both rank settings. The detail logs
cover updates 600–799. Enemy rows contain slot, flags, type, subtype, HP, X, Y and base score.
Bullet rows contain slot, flags, type, X and Y. Coordinates are signed 16.16.
