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

## Next

2. Per-routine cost: PC samples (`IBARA_PROBE_SAMPLE`) per update, split into game logic by object type, the
   draw-list builder (0x0C04F770) and emitter (0x0C062A70); fit each routine's cost to the work it does (objects by
   type, collision pairs, draw commands by size).
3. Lockstep runs (PS2 replay inputs, `tools/arcade_sync.lua`) and generated routes over every stage for training and
   held-out tests; then the PS2 counters that measure the same work, scored per update (cost error) and per event.
