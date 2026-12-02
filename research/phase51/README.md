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

## Next

2b. Per-routine models: sample all routes, fit each varying routine's time to its own driver (emitter to draw
   commands; each collision routine to its hitbox bank and enemy count; the bullet routines to bullets), sum them,
   and find what the held-out bias of +1 ms comes from (rank changes bullet and enemy behaviour).
2c. Per-routine cost: PC samples (`IBARA_PROBE_SAMPLE`) per update, split into game logic by object type, the
   draw-list builder (0x0C04F770) and emitter (0x0C062A70); fit each routine's cost to the work it does (objects by
   type, collision pairs, draw commands by size).
3. Lockstep runs (PS2 replay inputs, `tools/arcade_sync.lua`) and generated routes over every stage for training and
   held-out tests; then the PS2 counters that measure the same work, scored per update (cost error) and per event.
