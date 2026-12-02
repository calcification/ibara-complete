# Phase 51: arcade slowdown from exact CPU cost (Claude, 2 December 2026)

Takes over from Codex's [slowdown handoff](../../docs/HANDOFF_TO_CLAUDE_SLOWDOWN.md). Codex predicted held refreshes
from the previous update's object and draw counts and reached 12% event agreement. This phase measures the quantity
that decides a hold instead: the arcade CPU's time per update.

## Step 1: exact per-update cost in MAME

### Probe

`mame_cv1k_probe.patch` adds a research probe to the CV1000 driver of MAME master
`50a26b443865e03d4fd4f6c0291586fc3918b541` (docs/MAME_REFERENCE.md). It is off unless `IBARA_PROBE=path` is set:

* write taps on the game's loop points (Codex's from `research/phase22/cv1000_stage6.lua`): frame interrupt
  0x0C392964, setup done 0x0C27DC4C, update done 0x0C392E04, draw list 0x0C283C94 (0x19671010 = published), blitter
  submit 0x18000004, gameplay tick 0x0C21F880; logged with the CPU's exact cycle count (`total_cycles`, 102.4 MHz).
  `IBARA_PROBE_EVENTS="name:addr:pc,..."` replaces the list; pc 0 logs every write (needed with the recompiler,
  which does not keep the PC current on each access);
* `IBARA_PROBE_SAMPLE=cycles`: a PC sample every so many CPU cycles (for the per-routine split, step 2);
* with the probe on, main RAM is left off the recompiler's fast path so its writes reach the taps.

Apply with `git apply` in a MAME checkout at that commit and build as in docs/MAME_REFERENCE.md.

### The probe does not change timing

Stage 6 Bond fixture (`research/phase22/cv1000_stage6.lua`, `IBARA_CPU_ONLY=1 IBARA_POST_RELEASE=600 IBARA_SIDE=1
IBARA_RANK=0`), cadence files compared refresh by refresh:

| Core | Refreshes for 600 updates | Same as without the probe |
| --- | ---: | --- |
| recompiler (`-drc`, MAME's default; the PCB benchmark's) | 988 | yes, identical file |
| interpreter (`-nodrc`) | 602 | yes, identical file |

**The two cores disagree by 386 held refreshes on master.** The recompiler is the reference (it is what the PCB
benchmark measured and Codex's 0.289 runs used: 200 holds there). The interpreter's cycle accounting needs a look
before it is used for anything.

### Result: the cost decides every hold

`probe_costs.py` splits the log per update: start at the frame interrupt before its setup write, end when its draw
list is published. Bond, 449 updates from the Hadou release:

| Refreshes taken | Updates | Interrupt to published list | Logic (to update done) | List building |
| ---: | ---: | --- | --- | --- |
| 1 | 127 | 8.72 – 16.52 ms | mean 5.30 ms | mean 8.46 ms |
| 2 | 321 | 16.68 – 22.87 ms | mean 9.29 ms | mean 10.38 ms |

No overlap: an update is held exactly when its list is published after the blitter kick at about 16.57 ms after the
interrupt. No update took three refreshes. Logic and list building rise together (correlation 0.82).

So the slowdown model is: **estimate the arcade CPU's cost of each update; hold one refresh when it passes
~16.57 ms.** No hidden state or phase carries over between updates in this run.

## Step 2: where the time goes, and a first cost model

### MAME changes (in `mame_cv1k_probe.patch`)

* The PC sampler's timer is allocated at machine start. Sampling perturbs the recompiler slightly (Bond: 995 against
  988 refreshes), so samples split time between routines and the totals come from unsampled runs.
* The probe log is flushed at every gameplay tick (MAME exits without closing it).
* **Lua memory taps on master** (`luaengine_mem.cpp`): the 64-bit bus value is passed to Lua signed. Before, any tap
  whose value had bit 63 set aborted with "integer value will be misrepresented in lua", which broke Codex's blitter
  capture and event scripts on master. With it, the blitter capture runs and the cadence is unchanged (988, same file).

### Profile (Bond, 600 updates from the Hadou release at tick 12814; PC sample every 512 cycles)

36% of all samples are the idle wait (0x0C04A098). Of the busy time, the functions whose time varies from update to
update (share of the variance of busy time):

| Function | Share | What drives it (correlation over the updates) |
| --- | ---: | --- |
| 0x0C062A70, draw-list emitter | 24% (26% of busy time) | draw commands 0.86 |
| 0x0C05ED70, player shot vs enemy collision: each active hitbox in the table 0x0C217A04 (two banks by tick parity, 128 x 80 bytes, flag 0x08000000) against all 192 enemy slots | 13% | the active hitboxes of the bank it tests |
| 0x0C06C3D0 | 10% | enemy bullets 0.92 |
| 0x0C05E6E0, 0x0C05EAA0, 0x0C05F072, 0x0C05EF5A, 0x0C05F680 (the 0x0C05E-F collision group) | ~20% | hitboxes (0x0C05F072: 0.95) |
| 0x0C0AEA10 | 5% | enemy bullets 0.72 |
| 0x0C0A6810 | small | enemies 0.93 |

`features.lua` logs per update: active hitboxes in both banks, enemies, enemy bullets, player shots; the fixture's
blitter capture gives draw commands.

### The pinned master slows down much more than 0.289

| Route (600 updates) | Held refreshes, master 50a26b44 `-drc` | Codex, 0.289 |
| --- | ---: | ---: |
| Bond, max rank | 386 | 200 |
| Dyne, max rank | 188 | 4 |
| Bond, rank 0x200000 | 448 | 166 |

### First linear model (trained on Bond and Dyne)

cost ≈ 6.43 + 0.308 hitboxes + 0.211 hitboxes_next + 0.012 enemies + 0.031 bullets + 0.002 shots + 0.0024 draws (ms)

| Route | R² | Mean error | Bias | Held refreshes | Hits / misses / extra | Per-update accuracy |
| --- | ---: | ---: | ---: | ---: | --- | ---: |
| Bond (training) | 0.91 | 0.77 ms | +0.25 | 386 | 373 / 13 / 34 | 92.2% |
| Dyne (training) | 0.82 | 0.75 ms | −0.25 | 188 | 116 / 72 / 15 | 85.5% |
| Bond 0x200000 (held out) | 0.52 | 1.29 ms | +1.05 | 448 | 439 / 9 / 33 | 93.0% |
| Stage 1 control | | | | 0 | no false holds | 100% |

**Event score (research/phase22/score_slowdown.py) is still 0% on all three.** Bond's reference has four events (long
runs separated by short quiet gaps: 50–146, 159, 166–920, 929); a few predicted holds inside the gaps merge them into
one event, which the scorer counts as all missed. Getting events right needs the cost to be accurate to well under a
millisecond near the 16.57 ms line, in the quiet gaps above all.

## Step 2b: per-routine models and more routes

### Per-routine models (`aggregate.py`, `routine_select.py`)

Sampled profiles of all routes (`IBARA_PROBE_SAMPLE=512`, streamed per update into function times). Each function's
time is fitted to its own drivers by forward selection from the counts, the blitter statistics and products of
counts. The summed model explains the busy time with R² 0.95 (training) and 0.93 (held out), against 0.52 for the
single model. Drivers found: the emitter to the area drawn, 0x0C05ED70 to hitboxes x enemies, 0x0C05E6E0 /
0x0C05EAA0 (one per tick parity) to hitboxes x player shots, 0x0C06C3D0 to bullets.

The blitter statistics describe the list submitted at tick t + 1: that is update t's list (lag tested).

The leftover error was strongly autocorrelated (0.8 at 8 updates), mostly in the emitter: a slowly varying state was
missing. The emitter (0x0C062A70) walks each object's sprite definition piece by piece (loop head 0x0C062AC8);
pieces that end up offscreen or culled cost time but add no draw command. The probe now counts events named `#name`
and writes their totals at each tick (`C name count`): `#objects` = byte writes to 0x0C1F6110 (once per emitter call),
`#pieces` = writes to 0x0C392B0C (once per piece loop pass). Cadence unchanged (988 / 790 / 1050).

### Seven routes, leave one route out (`fit_routes.py`, `route_cv.py`)

Stage 6 Bond at rank 0, 0x080000, 0x100000, 0x200000, 0x300000; Dyne at 0 and 0x100000. Linear model on: hitboxes
(both banks), enemies, bullets, shots, their collision products, emitter objects and pieces, area drawn. Each route
is predicted by a model trained on the other six (600-update window from the Hadou release):

| Held-out route | Held refreshes | Cost error | Bias | Per-update hold accuracy | Events matched / missed / extra |
| --- | ---: | ---: | ---: | ---: | --- |
| Bond, rank 0 | 386 | 0.60 ms | −0.05 | 95.2% | 2 / 2 / 1 |
| Dyne, rank 0 | 188 | 0.69 ms | −0.04 | 83.8% | 1 / 11 / 18 |
| Bond 0x200000 | 448 | 0.63 ms | +0.08 | 95.8% | 0 / 4 / 3 |
| Bond 0x080000 | 479 | 0.67 ms | +0.12 | 96.7% | 0 / 4 / 1 |
| Bond 0x100000 | 496 | 0.63 ms | −0.17 | 98.2% | 0 / 2 / 2 |
| Bond 0x300000 | 346 | 0.53 ms | −0.08 | 94.0% | 1 / 3 / 5 |
| Dyne 0x100000 | 158 | 0.66 ms | +0.24 | 82.0% | 1 / 9 / 17 |

Mean per-update accuracy 92.2%; the rank bias of the two-route model is gone with routes at several ranks (rank as a
feature adds nothing). **Event score 5.7%**: Dyne's slowdown is many short bursts at the 16.57 ms line and a 0.6 ms
error splits and merges them; Bond's long events break on a few holds at their edges.

Held refreshes per second of gameplay (60 updates), reference vs held-out prediction: Bond routes within 0.7–3.4 of
60 on average (e.g. Bond 0x100000: 3 46 51 60 60 60 60 60 60 36 vs 8 46 50 60 60 60 60 60 60 37); Dyne 6 of 60.

## Step 2c: loop counts from the routines themselves

The leftover error was traced routine by routine (`routine_residuals.py`: each routine's sampled time fitted to the
features, one route held out, ranked by its share of the summed error), and each top routine disassembled to find
what its loops actually iterate over. `features2.lua` logs those counts per update:

| Routine | What it does | Count that sets its time |
| --- | --- | --- |
| 0x0C05ED70 | shot hitboxes (table 0x0C217A04, flag 0x08000000) vs enemies | rectangles of the active hitboxes (each sweeps all 192 enemy slots) and rectangle x enemy pairs passing the flag mask (0x01000000 / 0x03000000 by hitbox bit 15) and byte +0xA9 >= +0xAB, times the enemy's rectangles |
| 0x0C05F020 | hitboxes flagged 0x04000000 vs bullets (256 x 0x54 at 0x0C27E0FC) | their rectangles (each sweeps 256 bullets) x bullets flagged 0x01000000 x bullet rectangles (list at +32) |
| 0x0C05E6E0 / 0x0C05EAA0 | player shots (16 per tick-parity bank at 0x0C285318; 48 per bank at 0x0C21F8A0) vs enemies | shot rectangles (through the sprite tables at 0x0C16BEAC) x enemies flagged 0x02000000 |
| 0x0C06C730 | handler of group entries (256 x 0x54 at 0x0C38C064) in state 3 | one 256-entry sweep per state-3 entry |
| 0x0C0AA550 / 0x0C0AA630 | effect allocator (512 x 56 at 0x0C275E1C) | scans from the cursor 0x0C275DC4 for free slots; once the table is full, a second pass from 0x0C393082 evicts entries: new slots, highest new slot, both cursors |
| 0x0C06C850, 0x0C0AD2A0, 0x0C0AEA10 and more | sweep a whole table and work on the entries whose flags (and layer byte) match | per-bit counts of word 0 over each table's in-use entries (enemies, bullets, groups, effects, both hitbox banks) |

`aggregate.py` dropped routines averaging under 0.02 ms over the whole 13,800-update run; a routine busy only in the
600-update window (0x0C06C730 on six of seven routes) vanished from the profile. The cutoff is now 0.0005 ms.

`cost_cv.py` tests the cost model on the exact (unsampled) costs, each route predicted by a ridge model trained on the
others; `--lag` adds the previous update's counts (routines see the tables partway through an update).

| Features | Cost error | Per-update hold accuracy | Events (score) | Slowdown per second, mean difference |
| --- | ---: | ---: | --- | ---: |
| step 2b (counts, emitter objects / pieces, area) | 0.60 ms | 92.2% | 5.7% | 2.7 of 60 |
| + collision loop counts | 0.47 ms | 94.8% | 5.3% | 2.3 |
| + effects table | 0.44 ms | 95.2% | 10.4% | 2.3 |
| + per-bit flag counts, previous update | **0.36 ms** | **96.2%** | 14.3% | **1.8** |

Per route (last row): Bond routes 97–99% per update and within 0.5–1.2 held refreshes per second; Dyne routes 91%
and about 4 per second.

**Only Stage 6.** Trained on these seven routes, the model misses a Stage 1 stretch from a replay by 4.3 ms (bias
+2.7 ms): the fixed costs differ between scenes. `features2.lua` with `AREA=path` now logs the blitter statistics
itself, so any run can be used, and `cost_cv.py` keys updates by (occurrence, tick) because the gameplay tick restarts
and counts down between scenes. Whole-game runs from replays (`tools/arcade_sync.lua` as the fixture) are the next
training data: a run that drifts from the PS2 game is still a valid arcade run for the cost model.

### Whole-game training runs

`tools/arcade_sync.lua` with `INVINCIBLE=1` keeps P1 invincible (+0x269 = 240, as the Stage 6 fixture does), feeds
through the scenes between stages and counts updates by tick changes, so a replay that has drifted from the PS2 game
still plays to its end. With `FIXTURE=tools/arcade_sync.lua` under `features2.lua` (and `AREA=`) and the probe, the
user's 84,618-update Arcade replay gives 85,304 measured updates through Stages 1–5 (scenes 2–6; 676 held
refreshes), plus two Stage 1 replays.

Stage 1 showed a spike every 7 updates (+7 ms): the CPU copying ~132 KB of graphics into the draw list (blitter upload
commands). The draw list's size is now a feature (`list_bytes`; `features2.lua` also logs `upload_bytes`); with it the
Stage 1 error fell from 1.5 to 0.5 ms.

Leave-one-out over the Stage 6 routes, the two Stage 1 replays and the long run cut into six stretches
(`cost_cv.py --whole ... --split wlong:6 --lag --lam 3`):

| Held out | Held refreshes | Cost error | Per-update accuracy | Slowdown per second, mean difference |
| --- | ---: | ---: | ---: | ---: |
| Stage 6 Bond routes (5) | 346–496 | 0.35–0.54 ms | 93.7–96.8% | 1.3–2.9 of 60 |
| Stage 6 Dyne routes (2) | 158–188 | 0.60 ms | 86.5–86.8% | 6.7 |
| Stage 1 replays (2) | 2 | 0.47–0.57 ms | 99.9% | 0.1 |
| Long run, stretches 1–6 | 0–217 | 0.30–0.77 ms | 97.4–100% | 0.0–1.6 |
| All | | 0.71 ms | 96.3% | 1.8 |

The model carries over between stages. What is left: Dyne's short bursts at the line, one stretch of the long run
biased +0.9 ms, and a slight loss on Stage 6 once the other stages share the model.

## Step 3: the counts on the PS2, and SLOWDOWN ARCADE

### The counts from PS2 RAM (`ps2/hooks/arcade_cost.c`)

The port keeps the arcade's tables and record layouts, so `features2.lua`'s counts come from PS2 RAM:

| Arcade | PS2 |
| --- | --- |
| hitboxes 0x0C217A04, 2 banks x 128 x 0x50 | 0x0044EA40, bank 0x2800 (bank by gameplay tick parity) |
| enemies 0x0C26CD40, 192 x 0xB4 | 0x0045A840 |
| bullets 0x0C27E0FC, 256 x 0x54 | 0x00462F40 |
| items ("groups") 0x0C38C064 | 0x00453A40, 256 x 0x58 |
| shots 0x0C285318, 2 x 16 x 0x34 | 0x0044C9C0, 2 x 32 x 0x34, bank 0x680 (routine 0x0012B660) |
| shots 0x0C21F8A0, 2 x 48 x 0x34 | 0x0044D6C0, bank 0x9C0 (routine 0x0012B2D0) |
| sprite rectangles 0x0C16BEAC | 0x00211BB0 |
| effects 0x0C275E1C, 512 x 56 | 0x00468340, 576 x 60 (0x00120F20 sweeps all 576; the count takes the first 512) |

A trace disc (`RPL_XTRACE_SLOW` in `rpl.c`, with `RPL_XTRACE_LOADER`) stores the counts of every update. On two
lockstep routes (L2, L3: PS2 recordings replayed in MAME with the PS2's loader gates, identical game to update 621)
every count equals the arcade's on every update to 621, except enemies (99%: the known type-76 residency spot).

Not readable on the PS2: the arcade's draw counts (`draws`, `objects`, `pieces`). The PS2's own sprite counter
(0x00338AFC) stays near 323 while the arcade's draws run 745–951 (correlation 0.58), so it is no stand-in; the model
does without them (with them the leave-one-out cost error is 0.56 ms instead of 0.80).

### Graphics uploads (`upload_schedule.py`)

The PS2 streams graphics from disc; the arcade copies them into the draw list (+7 ms for a 131,904-byte upload). The
hook adds them back from a per-stage table, by update offset from the stage's first update. Stage 1 comes from a run
with the loader gates (L2), which puts the uploads on the PS2's timeline: the 131,904-byte stream is the same as in
an ungated run, but the 16-update burst comes at 602 instead of 259 and the 8-update bursts ~245 updates later.
`features2.lua`'s logic tick runs 4 behind during Stage 1's opening run (its cost spikes come 3 updates after the
logged tick, not 1 before), so that run is shifted by 4. Stages 2–5 come from the ungated whole-game run, Stage 6
from the fixture.

### The model on the PS2 (`fit_ps2.py`)

The ridge model of step 2c on the PS2's counts (tables, effects, uploads, each with its previous-update copy: 85
terms), fitted on all twelve routes (L2 and L3 added) and written as integers, nanoseconds per count; the PS2 sums
them in 32 bits (no 64-bit multiply on the R5900; every term stays under 2^30 at four times the training counts).

Leave-one-out, `--keep` these counts: cost error 0.79 ms, per-update accuracy 96.4%, slowdown per second 1.8 of 60
(0.80 ms, 95.5%, 2.3 before L2 and L3 were added); L2 and L3 held out: 0.65 ms, 99.1–99.5%.

A player's Arcade replay recorded with GAME SETTING all ARCADE (AUTO BOMB off; 15,367 updates, Stage 1 into Stage
2; route `u2`, played in MAME with `INVINCIBLE=1`: 99 held refreshes in 16,053 updates), held out: cost error 0.69 ms
(bias -0.34), per-update accuracy 99.8%, 24 of 46 hold events matched with 1 extra, slowdown per second within 0.1 of
60. The model is now fitted with it (thirteen routes, 116,438 updates).

Applied to the PS2's own counts (`ps2/hooks/arcade_cost_model.h` + `arcade_upload_runs.h` on the trace), against
MAME's measured cost:

| Route | Updates 0–621 (same game) | After 621 (the games differ) |
| --- | --- | --- |
| L2 | cost error 0.20 ms, no holds in either | 24 holds in MAME, 29 predicted |
| L3 (not in the upload table) | cost error 0.20 ms, no holds in either | 73 holds in MAME, 39 predicted |

### SLOWDOWN ARCADE (`ps2/hooks/arcade_slowdown.c`)

OPTION > GAME SETTING > SLOWDOWN ARCADE, in ARCADE MODE only (Arrange has no arcade counterpart; Noir needs the Black
Label board measured). Before each update the hook counts the tables, predicts the arcade's cost of the update and
holds the refresh when it passes 16.57 ms: at most one held refresh in a row, shot and bomb edges carried over as
before, also while a ship respawns (the arcade slows then too). It follows the recording during playback (`rpl_game_opts`).

PCSX2 (trace disc, GAME SETTING RNG, RANK and SLOWDOWN ARCADE; Arcade NORMAL, weaving fire through Stage 1 to the
game over, 2,013 updates): the probe reads enabled 1, 41 held refreshes, last prediction 13.8 ms; the trace's counts
put 37 updates over the deadline (the trace counts at a different point of the update than the gate). No crash or
desync of the game; the shot and bomb edges carry over as in the earlier fixed-cadence tests.

## Next

* Training data from more players and stages, Dyne-heavy runs above all; gated runs for Stages 2–6 (only Stage 1's
  uploads are on the PS2's timeline so far).
* The real board, once it arrives: the same probe points against MAME.
