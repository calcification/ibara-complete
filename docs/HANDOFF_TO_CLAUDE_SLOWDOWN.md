# Ibara: Full Bloom slowdown handoff

The slowdown research is on `codex/arcade-loader-sync`. The rank and predictor commits
are [a3ea283](https://github.com/calcification/ibara-complete/commit/a3ea283) and
[6b6e9ae](https://github.com/calcification/ibara-complete/commit/6b6e9ae).
Claude's branch was at `2d20e96` when this was written. K90 already has
`RNG = ARCADE` and `RANK = ARCADE`. The automatic behavior for
`SLOWDOWN = ARCADE` remains pending.

## Results to carry forward

| Question | Result |
| --- | --- |
| Does rank creep charge for held video refreshes? | The three Stage 6 Bond traces each recorded 600 creep charges across 600 gameplay updates. They contained 165, 166, and 59 held refreshes. Individual refresh samples can show a rank charge before or after the adjacent gameplay counter increment. |
| What misses the deadline? | On the earlier 204-hold sample, the blitter was ready and the SH-3 had yet to publish the draw list. The interrupted PC frequently landed in the draw-list emitter at `0x0C062A70` or its builder at `0x0C04F770`. |
| Can the previous update predict the next hold? | The draw-only model trained on Dyne identified 169 of Bond's 200 held ticks, added 17 false holds, and matched 0 of 6 slowdown events. |
| Do object counts help? | The best result on the reserved Bond `0x200000` route combined previous draw and object counts with a training-only threshold. It matched 3 events, missed 13, and added 9, for 12%. All tested variants kept the Stage 1 control at full speed. |

The 12% result uses MAME's own counts as proxies for the work a PS2 hook could observe.
No PS2 predictor or release build was produced. The test uses the project scorer's
four-refresh onset tolerance and 20% event hold-count tolerance. Keep event scores
alongside individual held-tick hits so a broad slowdown estimate cannot pass by
covering an entire busy section. [Rank traces](../research/phase22/README.md#rank-during-arcade-slowdown) ·
[Predictor results](../research/phase22/README.md#predict-using-work-available-before-the-hold-decision)

## Next experiment

1. Run the same fixtures on pinned MAME `50a26b443865e03d4fd4f6c0291586fc3918b541`.
   The upstream CI artifact's download was blocked in Codex's workspace, so the
   results above use Debian's MAME 0.289 with DRC. Pin each new result by build and
   ROM set. The original Ibara U4 CRC is `d5fb6657`. [MAME reference and build](MAME_REFERENCE.md)
2. Trace the few updates leading into the first Bond and Dyne hold events. Record
   emulated time and gameplay tick at update completion, draw setup, entry and exit
   of the emitter, list publication, and IRQ2. Begin with the probes in
   `cv1000_stage6.lua` and `cv1000_deadline.lua`. The game's TMU checkpoints quantize
   to about 1 ms near the threshold. If the DRC build drops RAM taps, add diagnostic
   instrumentation to the pinned emulator and confirm its cadence against an
   uninstrumented run of the same executable revision. Use the existing interpreter
   taps for identifying call sites. [Deadline and PC measurements](../research/phase22/README.md#check-the-draw-deadline-in-mame)
3. Determine which cost changes at the deadline, then choose a PS2-side counter that
   observes that work before the hold decision. Keep the Stage 1 quiet control and
   a fresh Stage 6 holdout. Score onset and duration before integrating a predictor.
   The release target is 80% event agreement with no false Stage 1 holds on the
   tested control.
4. When wiring a validated predictor, charge time creep once per accepted update,
   including if its work spans multiple refreshes. The S01 manual hold path has a
   skip at `0x0012E47C`. K90's rank patch changes the preceding load at
   `0x0012E478`. Check how those paths compose and verify pad edges, continue and
   replay holds before a hardware tester.

## Reproduce the baseline

Use fresh cfg and NVRAM directories for each run. For each fixture set
`IBARA_DEADLINE` to its own deadline CSV, `IBARA_TRACE` to its own workload CSV, and
`IBARA_DRAW_LIST=1 IBARA_DEADLINE_OBJECTS=1`. Use
`research/phase22/cv1000_stage6.lua` with `IBARA_CPU_ONLY=1 IBARA_POST_RELEASE=600`.
Run Bond with side 1 and rank 0, Dyne with side 2 and rank 0, then Bond with rank
`200000`. Use `research/phase22/cv1000_stage1.lua` for the 300-update control.

```sh
python3 research/phase22/assess_causal_deadline.py \
  --train bond bond-deadline.csv --train dyne dyne-deadline.csv \
  --test rank200000 rank200000-deadline.csv --test stage1 stage1-deadline.csv
python3 research/phase22/assess_rank_cadence.py rank200000-workload.csv \
  --event-residue 0 --event-residue 75
```
