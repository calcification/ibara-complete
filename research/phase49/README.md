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
