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

## RNG split at update 622

The MAME 0.276 SH-3 debugger caught the extra RNG call in the original Ibara set
on native gameplay tick 941, between replay samples 621 and 622. At the raw RNG
entry `0x0C0AFE40`, PR was `0x0C0613B6` and the parent's saved PR was
`0x0C0A3A38`. The call instruction at `0x0C0613B2` is in the helper that places
an enemy on the Y axis. The type-13 plane pair's constructor calls that helper
at `0x0C0A3A34`.

Both games' helpers accept a signed script Y. When it is zero they assign
`448 + (random & 127)`. The generators differ at that fallback:

| Engine | Placement helper and call | RNG state used |
| --- | --- | --- |
| Arcade | `0x0C061380`, call at `0x0C0613B2` to `0x0C0AFE40` | Main 32-bit gameplay LCG at `0x0C1F6178` |
| PS2 | `0x00115A40`, call at `0x00115A6C` to `0x0015C228` | Separate 64-bit library LCG at the context pointer `[0x002176D0]` plus `0xA8` |

The arcade call advances `0x979ACDEB → 0xA6697748`. Its low seven result bits
are 105. The combat log records the plane and its companion at (368, 553),
agreeing with 448 + 105. The adjacent calls before and after this one are
normal shot draws through `rand(4)`. The PS2's main seed remains
`0x979ACDEB` across that spawn. Its separate generator accounts for the
split. The earlier type-13 residency miss at update 594 remains a separate event.
The 559 coordinate in the combat experiment above came from a different
initial seed.

### Reproduce the caller trace

Use the original Ibara, fresh MAME directories and the Phase 49 loader
diagnostic with both barriers. Use MAME 0.276 with `-nodrc -debug -debugger none`
and `-debugscript continue.mame` (one line containing `g`). Set
`RNG_OUT=callers.txt MAXUPD=636` and use
`-autoboot_script research/phase49/arcade_rng_trace.lua`. The default breakpoint
window is native ticks 936–952. The script records the raw RNG return address,
parent return address, previous seed and R4 argument without writing game state
at the breakpoint.

The local PS2 builder's `--arcade-lane-rng` flag changes only the zero-Y
helper's random source within the existing rank probe. It records the combat
window for export with `tools/arcade_trace_ps2.py --combat`. Play its replay
in the usual MAME loader-aligned fixture. Keep `TYPE13_LANE_TRACE` unset and
use the replay's own starting seed rather than writing it between updates.

On the 1,500-update PCSX2 2.8.2 and MAME 0.276 comparison, both type-13 objects
spawn at (368, 553) at update 622 with that single call change. The seed
matches through update **702**. Rank matches through 966 and score through
720. At update 703 another plane pair is created in both games. Starting from
`0x88BB8B42`, the PS2's end seed is five LCG steps later at `0x8C0755AF`
and the plane is at Y = 455. The arcade debugger logged 45 draws in the
interval, ending at `0x4102A987` with Y = 450. The last draw is the same
placement helper. Most preceding calls are in a type-23 effect constructor
around `0x0C0AB138`, `0x0C0AB1A2`, `0x0C0AB1B2` and `0x0C0AB1D0`,
interleaved with hit-effect draws near `0x0C05E994`. Use
`RNG_FIRST_TICK=1019 RNG_LAST_TICK=1026 MAXUPD=711` on the modified replay
to check that window. The equivalent PS2 effect calls still need to be traced.
The first type-54 population mismatch at 355 remains.

A released version would route just this call through the arcade generator
when `RNG = ARCADE` in base Arcade. Version the placement change for playback
so existing format 12 recordings made with K89/K90's `RNG = ARCADE` still
use their original library path. Other calls to the library generator need
individual attribution.

### Impact effects at update 703

A PCSX2 trace of both RNG streams confirms where the draws went. The two shot
contacts happen during PS2 tick 1268 / arcade tick 1022, before the sample at
update 703. Both versions add 20 to the score in that interval. The PS2 still
does the hit-effect work, but five of its call sites use the library generator.

| Draws in the interval | Arcade | PS2 with placement fix only |
| --- | ---: | ---: |
| Two type-23 particle bursts, one count draw per burst and three per particle | 38 (12 particles) | 35 library draws (11 particles) |
| Two hit markers, three draws each | 6 | 4 gameplay draws and 2 library draws |
| Plane pair's lane | 1 | 1 gameplay draw |
| Total | 45 gameplay draws | 5 gameplay and 37 library draws |

The arcade burst's four raw callers are `0x0C0AB138`, `0x0C0AB1A2`,
`0x0C0AB1B2` and `0x0C0AB1D0`. Their PS2 counterparts are
`0x0011F9AC`, `0x0011FA60`, `0x0011FA74` and `0x0011FA98`.
The hit marker's random angle variation calls the library RNG at
`0x0012BA50` on PS2, equivalent to the arcade call at `0x0C05E9B6`.
The adjacent PS2 calls at `0x0012B984` and `0x0012BA70` already consume
the gameplay RNG. The burst count depends on the raw random value, so a
fixed 40-draw advance would synchronize only this particular sample.

Build the lane probe with `--trace-rng` and export the finalized replay state
with `tools/arcade_trace_ps2.py --combat --rng-calls` to reproduce the PS2
caller trace. The row kind is 0 for the bounded gameplay RNG, 1 for the library
RNG, and 2 for the diagnostic lane call. The gameplay seed is sampled after
advance for kind 0 and before advance for kind 2. For kind 1 the last column is
the library state low word before the draw. The argument column is the
bound for kind 0 only.

The optional `--arcade-hit-rng` build flag redirects those five calls to the
same raw 32-bit RNG already used for the lane in the diagnostic. In a fresh
930-update PCSX2 run compared against MAME with the same inputs and loader
barriers, update 703 now has seed `0x4102A987` and the new plane at
(368, 450) on both sides. The first two enemy bullets appear at the same
coordinates at update 704. Rank and P1 position match on all 930 updates.

The new first RNG mismatch is update 704. From `0x4102A987`, both games
consume two draws through `0xAD5CD4DD`. The arcade then consumes one more
draw to `0xD9502852`, through the caller at `0x0C0580DA` (return
`0x0C0580DE`, parent return `0x0C0A67D2`). The matching bullet positions
make that third draw the next call to isolate. The score first differs at
745 and the bullet count at 795 on this run. The hit changes remain local
diagnostics. A release would need Arcade RNG gating and replay versioning.

## One generator: RNG ARCADE redirects the library rand (K92)

The arcade has a single random generator. 0x0C0AFE40 is the C library's `rand` itself (gcc output, `srand` next to
it at 0x0C0AFE90; seed 0x0C1F6178, LCG 0x41C64E6D / 0x3039, result bits 16–30 of seed + 1), and every gameplay draw
goes through it: 102 literal pools in the program name it. The PS2 port added a gameplay generator with the same
LCG (0x00110FE0, seed 0x00337D08, the bounded `rand(n)`) but left 149 calls on the library's own `rand`
(0x0015C228: newlib's 64-bit LCG, a separate state). Every one of those that the arcade makes through its `rand`
puts the arcade's seed ahead. Codex's six call sites above are such calls, and so is the next one: at update 704
the arcade's target-player pick 0x0C0580D0 (`rand() & 1`, the other player if that one is not in play, stored at
enemy +0x9E) is the PS2's 0x00136DC0, which calls the library at 0x00136DCC.

So `ps2/hooks/rng_arcade.c` points the library `rand` itself at the gameplay seed with RNG ARCADE: its first word
becomes a jump to `rng_arcade_draw` (the arcade's raw draw) during Arcade stages (scenes 2–7, not the attract demo,
Arrange or Noir). Replay format 13 marks recordings made with it; format 12 recordings keep the library draws.

Lockstep routes (Arcade NORMAL, RNG and RANK ARCADE, loader gates; PCSX2 against MAME master `50a26b44`, recompiler;
the same script, but each run's inputs differ a little, so rank and score are per route):

| Build | Seed identical through | Rank through | Score through |
| --- | ---: | ---: | ---: |
| Before (L3) | 621 | 853 | 682 |
| Codex's six call sites (L4) | 703 | 720 | 740 |
| Library rand redirected (L5) | 706 | 973 | 740 |
| Arcade bounded draw (L6) | 990 | 1,135 | 1,074 |

### Update 707: a type-4 effect the PS2 does not spawn

`research/phase49/arcade_rng_tap.lua` logs every arcade draw (a write tap on the seed; on master, where
`arcade_rng_trace.lua`'s debugger console is gone). In update 706 → 707 the arcade makes 252 draws. The PS2 makes
the same first 248, in order, through 0xBDFADF78; the arcade's last four are one effect constructor
(0x0C0AC8C0: `rand & 7` + 8, `rand & 15` + 4, a raw draw at +32, `rand & 63` − 32 at +36). The PS2 has the same
constructor (spawner 0x0011DD00, draws at 0x0011DE48–0x0011DE84, same on-screen bounds ±0xA00000 / ±0x780000 and
the same 512-slot allocation 0x00120AB0) but does not run it then. The effect counts show it: from 707 on, the arcade
adds one type-4 effect per update and the PS2 none (PS2 130 effects at 707 with two of type 4, arcade 131 with three;
the table is far from full on both). Something in the arcade emits a type-4 effect each update from 707 on and the
PS2's counterpart does not call the spawner; the PS2 has 111 call sites into it. Next: a PS2-side call trace of
0x0011DD00 around tick 1273 against the arcade's spawner calls.

### Update 707 explained: the bounded draw (K96)

The update-707 effect comes from an enemy's explosion. The arcade handler 0x0C0A0E20 draws `rand_n(6)` and switches
on it. Case 1 calls the effect constructor 0x0C0AC800, which makes four more draws. Cases 2–4 call other spawners,
and 0 and 5 another. On the PS2 the same draw names the same seed but picks another case.

* **Arcade.** `rand_n` (0x0C050D70) scales: `(rand() * n) >> 15`, the top bits of the 15-bit draw. 276 call sites
  use it.
* **PS2.** `rand(n)` (0x00110FE0) takes the remainder: `(seed >> 16) % n`, through 0x00160310 at 0x00111050.

K96 guessed that the PS2's power-of-two `rand(n)` calls were the arcade's masked raw draws (`rand() & (n - 1)`),
because n = 4096, 8192 and 16384 seemed missing from the arcade's `rand_n` calls. That was wrong (see update 991
below). K96's `rng_arcade_bound` replaced the remainder:

* n a power of two keeps the low bits of the arcade's draw (`(seed + 1) >> 16`);
* any other n scales.

It is active from replay format 16 on. On a new route (L6) the seed stays identical through update 990.

### Update 991: power-of-two bounds scale too (K97, replay format 17)

At update 991 the arcade makes one draw more. A type-9 segment dies: the death handler 0x0C0A1FF0 draws
`rand_n(4)` (0x0C0A2028) and switches on it:

| Case | Arcade call | Draws after |
| --- | --- | --- |
| 0 | 0x0C0AB240 | |
| 1 | 0x0C0AC800 | |
| 2 | 0x0C0AD970 | |
| 3 | 0x0C0AD830 (calls 0x0C0AB240, then one `rand_n` more) | one more |

The arcade scaled the draw and took case 3; the PS2 kept the low bits and took another case. The arcade has
`rand_n` calls for every power of two the PS2 uses: 128 power-of-two sites, including `rand_n(0x400)` through a
register at 0x0C0ADD82. The PS2 has 112 sites with a constant power-of-two n. So from format 17 every bounded draw
scales (`rpl_rng_scale_all`); format 16 playback keeps its low bits. For n = 32768 both give the draw itself.

**Result.** On L6 the seed, score, enemy and bullet counts stay identical through update 1117 (990 before).

### Update 1118: the cover grid's boot residue (K98, replay format 18)

At update 1118 two type-19 parts (slots 36 and 37, sub 33: a volley of three shots) fire on the PS2 and not on the
arcade. Their fire path, arcade and PS2:

| Step | Arcade | PS2 |
| --- | --- | --- |
| Parent walk | 0x0C0A03F0 | 0x00127F80 |
| Parent flag (copies 0x100 from the parent) | 0x0C0A0670 | 0x00127B80 |
| Timing (counter +0x9B, threshold `a2 + (a1 * (rank >> 16) >> 8)`) | 0x0C0A9E40 | 0x00122120 |
| Cover check | 0x0C0A9BB0 | 0x001247F0 (twin 0x00124690) |
| Target pick (raw draw & 1) | 0x0C0580D0 | 0x00136DC0 |

The cover check walks 8 background layers (arcade 0x0C26CAE0, stride 76; PS2 0x00470A40, stride 0x54). A layer
counts when it is active (bit 29) and its priority (+0x42) is above the enemy's (+0xA9). Its cell in the cover grid
(arcade 0x0C221068, PS2 0x004734E0; 8 layers x 256 words) is at `column * 16 + row`, with
`column = ((layer x + x) >> 21) & 15` and `row = ((y - 0x01600000) >> 21) & 15`. A nonzero cell hides the enemy: it
does not fire.

At update 1117 the layer records match, and grid rows 0-9 match. Rows 10-15 differ: the PS2's are zero, and the
arcade's hold 647 nonzero words of 768. A MAME write tap on those rows (to update 1120, `-nodrc`) saw one writer:
0xA0000098, the boot loader, at tick 16. It copies 0x39508C bytes from flash (0xA0000000) to RAM (0x0C000000). The
flash is 2 MB, and above 2 MB it repeats (MAME: `ROM_RELOAD(0x200000, 0x200000)`). So the grid starts as program
bytes from flash 0x021068 on. The background writes rows 0-9 only (0x0C0AED90: 16 columns x 10 rows), so rows
10-15 (y from 0x02A00000 down, below the screen) keep the program bytes for good. All 768 words match the flash.

With RNG ARCADE the PS2's two cover loads (0x00124864 and 0x001246FC: the add and the load) become a `jal` to
`cover_fire_entry` / `cover_seen_entry` (rng_arcade.c), with the add in the delay slot. A zero cell in rows 10-15
reads as 1 where the arcade's is nonzero. The hook keeps a 128-byte mask, a bit per row (10-15) for each layer and
column, not the bytes. The patch carries zeros there: the patcher computes the mask from the user's `ibara_u4`, which
it now requires (`--ibara-rom`), and writes it after the tag `IBARA-GRID-02` (`build_black_label_iso.py --ibara-rom`
does the same; the tag was `IBARA-GRID-01`, 128 bytes, before K99). Without the mask the hook acts as the port. It is switched each frame like the draws, from replay format 18 (`rpl_grid_residue`).

**Result.** On L6, seed, score, enemy and bullet counts stay identical through update 1368 (1117 before). A trace
build that wrote the flash words into the PS2 grid gave the same 1368.

### Update 1369: the depth grid's boot residue (K99, replay format 19)

At update 1369 the PS2 scores 10 points the arcade does not. Draws, enemy and shot tables (trace disc at stage tick
1928; MAME dumps of the enemies, both shot tables and the hitbox table at ticks 1688/1689):

* The first six PS2 draws of 1369 are the arcade's six of 1370, then the PS2 adds a type-23 burst and a hit marker.
* One enemy differs: slot 37, a type-19 sub-33 part from update 1118, loses a hit point on the PS2 only.
* Its position matches (x 0x00DE4000, y 0x02A64000: row 10). The eight player shots match too (in other slots).

The arcade's shot test 0x0C05E6E0 (shots 0x0C285318 against enemies 191 down to 0) skips an enemy unless flag
0x02000000 is set and byte +0xA9 >= +0xAB. Slot 37 has +0xA9 = 4 on both sides; +0xAB is 3 on the PS2 and 10 on the
arcade. A MAME write tap shows 0x0C0A6934 (in 0x0C0A68C0, every update for every enemy) storing +0xAB =
0x0C065A70(x, y). That lookup (PS2 0x00137B20) walks the layers and returns a layer's priority where its cell in a
second grid, 0x0C393084 (PS2 0x004754E0, right after the cover grid), is nonzero. The boot loader's copy ends at
0x0C39508C, just past this grid, and the background writes its rows 0-9 only, so rows 10-15 hold flash bytes from
0x193084 on, as in the cover grid. On the arcade slot 37 is "behind" layer 10 and shots pass through it; on the PS2
it is not.

The arcade reads the grid in two places: 0x0C065A70 (two loads, PS2 0x00137CAC and 0x00137D30) and 0x0C07F800 (PS2
0x00179F48). With RNG ARCADE all five PS2 loads of the two grids go through one cell routine (`cover_cell`, which
saves what it uses so it fits any site), and the mask doubles to 256 bytes (`IBARA-GRID-02`): grid 1 from flash
0x021068, grid 2 from 0x193084. The grid-2 sites are switched from replay format 19 (`rpl_depth_residue`).

**Result.** On L6, seed, score, enemy and bullet counts stay identical through update 1499 (1368 before).

### Update 1500: effect slots when the table is full (K100, replay format 20)

At update 1500 the arcade makes 142 draws and the PS2 133; the PS2 makes the missing 9 at the start of 1501. Both
start the same type-23 burst (arcade 0x0C0AAFE0, PS2 0x0011FB60): a count `n / 2 + (rand() * n >> 16) + 1`, then the
effect-slot allocator for that many slots (arcade 0x0C0AA710, PS2 0x00120890: free slots from a cursor up to 0x1FF).
The table is nearly full here and the allocation fails. The two games then part:

| | Arcade | PS2 |
| --- | --- | --- |
| Allocator, scan runs off the end | returns 0, cursor unchanged | returns 0, cursor set to 0x200 ("full") |
| Burst, allocation failed | retries with half the count until 0 (0x0C0AB020, 0x0C0AB158) | gives up (0x0011F9EC, 0x0011FBE0) |

So the arcade gets 3 particles (9 draws) at the second try, and the PS2 none. With RNG ARCADE (replay format 20,
`rpl_effect_retry`) both PS2 bursts call `effect_alloc_retry` (rng_arcade.c), which halves and retries as the arcade
does, and the allocator's failure path no longer stores 0x200 (0x0012091C becomes a nop).

**Result.** On L6 the seed stays identical through update 2034 (1499 before), and seed, score, enemy and bullet counts
through 2019 (enemy counts also differ at 355-356: the type-76 residency spot, see above).

**Next: update 2020.** The enemy counts differ for two updates (2020-2021), then bullets from 2027 and the seed from
2035.

### Update 2020: movement-script op 3 and the wrapped scroll term (K101, replay format 21)

At update 2020 the PS2 removes enemy slots 7 and 8 (type 12, subs 16 and 40), the arcade at 2022. Both run the same
movement script (arcade 0x0C0A1700, PS2 0x00126970; opcode tables 0x0C0B2BC0 and 0x00205E70, 28 entries in the same
order). The last op before the remove (op 7) is op 3 with argument -32: wait until x reaches -32. Its handler
(arcade 0x0C0A6F50, PS2 0x00126730) is done when `|arg - x_px| <= 2 * |step_px|`. For an enemy that scrolls with its
layer (flag 0x10), the step subtracts a scroll term, and the two compute different ones:

| | Arcade | PS2 |
| --- | --- | --- |
| Term | `layer[+0xB0].rate (+16) * scroll (0x0C220C2C)`, 32-bit, then `>> 16` rounded toward 0 | `step (+0x2C) * scroll ($gp-28440)`, then `/ 65536` |
| Slot 7 after 2019 | `0x10000 * 0x8000` wraps to `0x80000000`: term -0.5, step -0.5 + 0.5 = 0 | `-0x8000 * 0x8000`: term -0.25, step -0.25 px, i.e. -1 when shifted |
| Done at x = -30 (distance 2) | no (2 > 0) | yes (2 <= 2) |

The arcade's product overflows (layer rate 1.0 times scroll rate 0.5 is 2^31), so its step is 0 and the op waits
until x is -32, two updates later. With RNG ARCADE (replay format 21, `rpl_script_scroll`) the table entry for op 3
points to `script_op3_arcade` (rng_arcade.c), the arcade's handler with the wrapped product.

**Result.** On L6 the enemy counts now match through update 2198 (2019 before). The seed still matches through
2034, and score through 2124. The bullet count first differs at 2027, but an order-free hash of the live bullets
(sums of x, y, subtype, +0x08 and +0x0C; rpl.c trace rows at 0x01C00000, and a MAME tap of the pool 0x0C27E0FC)
differs from update 1868. That turned out to be the arcade's attract leftovers, below.

### Updates 1868 and 1987: the attract demo's leftovers (not PS2 differences)

Two bullet differences before 2027 come from state the arcade's attract demo leaves behind. The PS2 starts a game
with that state zeroed, and on the arcade it depends on how long the attract ran (`COIN_AT`), so neither is emulated.
The comparison clears both on the arcade side instead (`arcade_sync.lua` `CLEAR_FREE=1 CLEAR_P2=1`).

* **Update 1868 (from 1863): free enemy slots.** A type-10 enemy spawns at 1863 in slots 52 and 58, which the attract
  used (type 66) and this game had not. The spawner does not reset the byte counter +0x98, and the routine
  0x0C077A20 (PS2 0x00192D94) re-aims (`+0x88 = +0x8A + rand_n(256) - 128`, 0x0C077BB0) once the counter passes 29.
  With 69 and 150 left there, the arcade draws twice at once, the PS2 30 updates later. Every draw after that in the
  update goes to another consumer: at 1868 the two bullet spawns 0x0C0A81B0 (`+0x08 = rand_n(4) + 5`, PS2
  0x00124484) get other values. With `CLEAR_FREE=1` the arcade makes the PS2's draws, role for role.
* **Update 1987 (from 1900): P2's record.** The type-15 turrets turn (0x0C057430, PS2 0x00136AD0, 4 per update)
  toward a player chosen by +0x9E. When the chosen player's record lacks flag 0x04000000 the routine switches to the
  other, and in a one-player game neither has it, so the aim alternates between P1 and P2 every call. The PS2's P2
  record is zero, the arcade's holds the attract demo's P2: at (149.5, 571.8) with `COIN_AT` 2400, (102.8, 584.5)
  with 7000, (115.7, 511.6) with 15000. At update 1900 turret slot 1 turns down on the arcade and up on the PS2, and
  at 1987 it fires at another angle (205 against 348). `CLEAR_P2=1` zeroes P2 at Stage 1 as the PS2 has it.

So on a real board the turrets' aim in a one-player game depends on the attract before the coin. Matching one
session's leftovers would need the attract emulated frame for frame; the PS2 keeps its zeros.

**Result.** Against the arcade with `CLEAR_FREE=1 CLEAR_P2=1`, the bullet sets match through update 2056 and the
bullet counts through 2232. The seed still differs from 2035, score from 2123 and enemy counts from 2199.

### Update 2035: the other two effect allocators (K102, replay format 22)

The draws of both sides, aligned by seed (PS2 draw log with `RNG_ARCADE_TRACE`, MAME tap with stack and R13), agree
role for role until update 2034 (arcade tick 2354, PS2 tick 2600). There the effect burst 0x0C0AABB0 (PS2 0x00120130)
draws a count, `n = r/2 + (rand * r >> 16) + 1`, and asks the allocator 0x0C0AA630 (PS2 0x00120960) for n slots of
the effect pool (512 slots; arcade 0x0C275E1C, 56 bytes; PS2 0x00468340, 0x3C). Each slot it gets costs 5 draws. The
PS2 got none and went on to the next burst; the arcade got some, and from then on every draw went to another
consumer. P1 dies here (its x is off screen from 2035).

The arcade has three allocators, the PS2 the same three:

| Arcade | PS2 | Scans | Callers retry |
| --- | --- | --- | --- |
| 0x0C0AA710 | 0x00120890 | free slots from the free cursor (0x0C275DC4, `$gp-28172`) | yes (2, fixed in format 20) |
| 0x0C0AA630 | 0x00120960 | free slots, then live slots with flag bit 0 from a second cursor (0x0C275440, `$gp-28168`) | yes (3) |
| 0x0C0AA550 | 0x00120AB0 | free slots, then live slots with flags & 3 (0x0C393082, `$gp-28160`) | no (18 call sites; PS2 14) |

All are all-or-nothing. On a failure the arcade leaves both cursors as they were, and the three callers of 0x0C0AA630
(0x0C0AABB0, 0x0C0AAD10, 0x0C0AAE80; PS2 0x0011FD9C, 0x0011FFA0, 0x001201AC) retry with half the count until it is 0.
The PS2's sets each cursor whose scan ran out to 0x200 (full), so later requests fail too, and its callers do not
retry. Format 20 fixed the first allocator at its two bursts. With RNG ARCADE (format 22, `rpl_effect_pools`) the
entries of the other two jump to `effect_alloc2_arcade` and `effect_alloc3_arcade` (rng_arcade.c): the arcade's
scans, cursors left on a failure, and for the second the halving retry. The stage-start resets of the cursors are the
same on both (arcade 0x0C05A336/0x0C05A7F0, PS2 0x0012E190/0x0013C214).

**Result.** Against the arcade with `CLEAR_FREE=1 CLEAR_P2=1`, the seed now matches through update 2219 (2034
before), enemy counts through 2311 (2198) and bullet counts through 2320 (2232). Score still differs from 2123
(12180 on the PS2, 12580 on the arcade), the earliest difference left.

### Update 2123: roses and P1's death spill (K103, replay format 23)

The 400 points at 2123 are a rose (type-7 item) picked up at update 2122 on the arcade, 2124 on the PS2 (pickup
dispatcher 0x0C06D0B0, handler 0x0C06D370: rank -= 0x300 and the score). Per-tick dumps of the item pools (arcade
0x0C38C064, 256 x 0x54; PS2 0x00453A40, 256 x 0x58; slots and x, y, vx, vy at +0x28..+0x34 agree) showed two causes.

* **The rose float.** Each update a rose's y moves by `0xC000 * sin((phase + slot) * 4)`, the phase the byte +0x4F
  (arcade 0x0C06A990, PS2 0x00132BC0). The port takes the slot as `(item - 0x00453A40) / 88` and then divides by 88
  again (multiply by 0xBA2E8BA3, `>> 6`, 0x00132C30..0x00132C54), so its slot term is 0 below slot 88 and all roses
  bob in step. A rose spawned in slot 3 at update 1991 moved 0x1C2C on its first update on the arcade and not at all
  on the PS2; from then on its y differed by up to 8 pixels, so P1 touched it two updates later.
* **P1's death spill.** At P1's death 0x0C0649F0 spawns items with `vx = rand_n(0x20000) + 0x58000`. The arcade's
  rand_n 0x0C050D70 keeps 16 bits of `(raw * n) >> 15` (`extu.w`), so for n above 0xFFFF it drops bit 16;
  rng_arcade_bound did not. At update 1974 the item's vx was 0x66CE4 on the arcade and 0x76CE4 on the PS2.

With RNG ARCADE (format 23: `rpl_rose_phase`, `rpl_rng_wide`) the second division is skipped (0x00132C44 becomes
`move v1,a0`, 0x00132C54 a nop) and the bounded draws keep 16 bits.

**Result.** Against the arcade with `CLEAR_FREE=1 CLEAR_P2=1`, score and enemy counts now match through the last row
compared (update 2512), the bullet counts through 2511, and the seed through 2386.

### Update 2387: kind 18's explosion size (K104, replay format 24)

The draws agree role for role into update 2386 (arcade tick 2706). There the explosion 0x0C0ADBC0 (PS2 0x0011D5C0)
calls two bursts with a size from the u16 table 0x0C1EEB80 by kind (PS2 0x00201110): `n = s/2 + (rand * s >> 16) + 1`
effects from 0x0C0AABB0, then `2s` from 0x0C0AAFE0. The arcade asked for 4 and 6, the PS2 for 1 and 1. Snapshots of
the effect pool (both sides, every slot) and a log of every allocation showed the pools identical at the start of
the tick and the same requests until then.

The size table has 18 entries in both programs, but kinds 18 and 19 exist (the radius table 0x0C1EEE14 and the
table after the sizes, 0x0C1EEBA4, have them). For kind 18 the arcade reads on into that next table, whose first word
0x00040000 gives the halves 4 and 0; the PS2 puts 12 bytes of padding between the two tables (0x00201134) and reads
0. The table has four readers on each side (arcade 0x0C0AB32A, 0x0C0AC48C, 0x0C0ADA8A, 0x0C0ADC62; PS2 0x0011D7EC,
0x0011DAB8, 0x0011E3E4, 0x0011F8B8), and nothing else reads the padding. With RNG ARCADE (format 24,
`rpl_burst_kind18`) the padding holds the high half of the PS2's own 0x00201140, as the arcade reads it.

**Result.** Against the arcade with `CLEAR_FREE=1 CLEAR_P2=1`, seed, score, enemy and bullet counts are identical on
every update of route L6 (to update 2513, the end of the recording). The next step is a longer route.

### Stale enemy fields depend on how long the attract ran

Enemy spawners leave some fields from a slot's last user. In the type 18/19 sub-24 part these are:

* the parent +0x7C, written before the game by the formation spawner 0x0C07FEB0;
* +0x50, the distance accumulator (arcade 0x0C0A1590, PS2 0x00126A40, which add the speed +0x8C);
* +0x0C = (+0x50 >> 16) & 3.

At update 1437 the arcade has residue in 154 free slots, the PS2 in 3. The arcade's residue at game start depends
on how long the attract ran: with `COIN_AT` 2400 and 7000 the state is the same, with 15000 it differs. So these
fields are session-dependent on the arcade itself. Clearing free slots at Stage 1 (`CLEAR_FREE=1`) or zeroing the
parents did not move the update-1118 split, so they did not cause it. They are not emulated.

### Reproduce

`tools/arcade_sync.lua` options for these runs (off by default):

* `COIN_AT=n`: the frame of the first coin (2400 before). The finish bound follows it.
* `CLEAR_FREE=1`: zero the free enemy slots at the first Stage 1 update, as the PS2 has them.
* `CLEAR_P2=1`: zero P2's record at the first Stage 1 update, as the PS2 has it (one-player games).

The PS2 trace build defines `RPL_XTRACE_PLAY` (rpl.c): the per-update rows also during playback.

```sh
# PS2: a trace disc with RNG ARCADE (RPL_XTRACE_LOADER), the lockstep route, then
python3 tools/arcade_trace_ps2.py L5.p2s L5/
# MAME: the arcade's draws in ticks 1020-1030
IBARA_PROBE=probe.txt IBARA_PROBE_EVENTS=tick:0c21f880:0 RNG_OUT=draws.txt RNG_FIRST_TICK=1020 RNG_LAST_TICK=1030 \
  MAXUPD=712 REPLAY=L5/inputs.txt LOADER_GATES=L5/gates.tsv MATCH_RESIDENCY=1 OUT=arc.txt \
  cv1k ibara -drc ... -autoboot_script research/phase49/arcade_rng_tap.lua
```
