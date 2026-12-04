# Phase 54: slowdown parity on lockstep runs (Claude, 4 December 2026)

SLOWDOWN ARCADE (research/phase51, `ps2/hooks/arcade_slowdown.c`) holds a refresh when its model predicts that the
arcade's update cost passes 16.57 ms. This phase compares its holds with the original arcade's, update by update, on
runs where the PS2 and MAME play the same game (the lockstep runs of phases 49 and 53). The comparison only means
something where the games match: the cost depends on the objects on screen.

## Two problems with measuring slowdown on a lockstep run

1. **The interpreter's timing is wrong.** Lockstep runs use `-nodrc` (the SH-3 interpreter) because the Lua harness
   patches the arcade's code at run time (`arcade_gate_match.lua`: the residency stub, `BATCH_EFFECTS`, `PORT_LEFT`,
   `PORT_PART_WINDOW`), and the recompiler keeps running the code it compiled before. But phase 51 found the
   interpreter's cycle accounting far off (602 refreshes against 988 for the same 600 updates). The arcade's slowdown
   has to be measured under `-drc`. Run under `-drc` as is, M1 Stage 1 split from the PS2 at update 499 (y).
2. **MAME's strict-verify option changes the timing.** `SH2DRC_STRICT_VERIFY | SH2DRC_STRICT_PCREL` makes the
   recompiler notice patched code, and the game matched the lockstep run again, but the measured costs differed from
   a plain `-drc` run from the first update after boot (4.74 ms against 5.13 ms at update 1, on a run that patches
   nothing). Stage 1 of M1 measured that way had 135 held refreshes, against 72 with the flush below. Not usable.

## The fix: a cache flush the harness asks for

`mame_cv1k_drc_flush.patch` (apply after `research/phase51/mame_cv1k_probe.patch`, same MAME commit): with
`IBARA_DRC_FLUSH=1`, a write to 0x0C7FFFF8 marks the recompiler's cache dirty and ends the timeslice, so the next
timeslice recompiles from the patched code. `arcade_gate_match.lua` writes that word back unchanged after each code
patch when `IBARA_DRC_FLUSH=1` (off: nothing changes; the `-nodrc` Stage 2 check still matches on every field).

Check on an unpatched run (`tools/arcade_sync.lua`, M1's inputs, `INVINCIBLE=1`, 3,120 updates) with a flush every
37 frames against none: the game rows are identical, no update's refresh count changes, and each update's measured
cost moves by at most 0.10 ms (where the timeslice ends). A lockstep run flushes only a few times (at install and at
each patch).

## Tools

- `ps2/hooks/arcade_slowdown.c` `SLOWDOWN_TRACE` (test define): every prediction SLOWDOWN ARCADE makes, at
  0x01C80000: a count and the signature SDT1, then from +16 one 8-byte row per prediction (scene << 24 | gameplay
  tick of the state after the update; hold << 31 | predicted cost in µs), 57,342 rows. Above `rpl.c`'s bullet hashes
  and `rng_arcade.c`'s item trace, below the pad-gap buffer. Needs a run with SLOWDOWN ARCADE on (M1 has it).
- `slowdown_compare.py`: joins both sides to the lockstep rows by tick and reports per-update agreement, held
  refreshes, hold events, held refreshes per 60 updates and the cost error, per scene, the first differing holds,
  and optionally a CSV of every update.

## Commands (M1 Stage 1; Stage 2 below)

```sh
# PS2: the Stage 1 trace disc with the prediction trace, playback, export
python3 research/phase53/build_trace_disc.py "$I" $S/t2.iso $S/t2.json --bl-rom $S/blk/ibarablk.zip \
  --ibara-rom $S/ibara_rom/ibara.zip --define RPL_TEST_PART_WINDOW --define RPL_TEST_FREE_RANK --define SLOWDOWN_TRACE
WORK=$S python3 tools/replay_check.py $S/sync/M1.card $S/t2.iso --syms $S/t2.json --out $S/out2 --limit 20600
python3 tools/arcade_trace_ps2.py --partial $S/out2/A0.p2s $S/L1
# MAME (the probed build, recompiler, flushes on): the lockstep run, measured
EV=irq:0c392964:0,setup:0c27dc4c:0,update:0c392e04:0,list:0c283c94:0,submit:18000004:0,tick:0c21f880:0
IBARA_DRC_FLUSH=1 IBARA_PROBE_EVENTS=$EV IBARA_PROBE=$S/probe1.txt REPLAY=$S/L1/inputs.txt \
  GATE_MATCH=$S/L1/gates.tsv LOADER_GATES=$S/L1/gates.tsv MATCH_RESIDENCY=1 CLEAR_FREE=1 CLEAR_P2=1 PORT_LEFT=1 \
  MAXUPD=6926 OUT=$S/arcd.txt cv1k-probe ibara -drc -rompath $S/ibara_rom -cfg_directory $S/cfgd \
  -nvram_directory $S/nvd -noreadconfig -noplugins -video none -sound none -nothrottle -skip_gameinfo \
  -autoboot_delay 0 -autoboot_script research/phase53/arcade_gate_match.lua
python3 tools/arcade_sync.py $S/L1/ps2.txt $S/arcd.txt          # still the lockstep game?
python3 research/phase51/probe_costs.py $S/probe1.txt $S/costs1.csv
python3 research/phase54/slowdown_compare.py $S/L1/ps2.txt $S/out2/A0.p2s $S/arcd.txt $S/costs1.csv --csv $S/slow1.csv
```

Stage 2: the trace disc as in STATUS.md (`--sync-stage 2 --define RPL_TEST_FORMAT_STAGE=3 --define
RPL_TEST_FREE_RANK`) plus `--define SLOWDOWN_TRACE`; `export_stage.py ... --count 2227`; MAME with the Stage 2
options (`START_STAGE=2 STAGE_STATE=... MATCH_STAGE_LOADER=1 BATCH_EFFECTS=1 EXTEND_BATCH=1 MAXUPD=2227`) and the
three probe/flush variables, `-drc`; then `slowdown_compare.py fx/ps2.txt out/A0.p2s arc.txt costs.csv`.

Under `-drc` both runs stay the lockstep game: Stage 1 matches the `-nodrc` run (seed to 6862; x, y, score, bullets
through 6926), Stage 2 matches on every field but rank. Rank splits where the holds first differ (Stage 1 update 3143,
Stage 2 update 1089): a held refresh runs the rank's time creep on both machines.

## Results (route M1)

| Run | Updates | Agreement | Held refreshes PS2 / arcade / both | Events matched | Per 60 updates | Cost error | Bias |
| --- | ---: | ---: | --- | --- | ---: | ---: | ---: |
| Stage 1 | 6,573 | 99.62% | 71 / 72 / 59 | 4 of 5, 1 extra | 0.23 | 0.66 ms | −0.18 ms |
| Stage 2 (first 2,227 updates) | 1,729 | 96.47% | 107 / 46 / 46 | 3 of 3, 3 extra | 2.03 | 0.72 ms | +0.10 ms |

The PS2 makes no prediction in each stage's opening (Stage 1 updates 0-352, Stage 2 0-497; the arcade's cost there
stays under 12.1 ms and it holds nothing), so those updates are not scored.

### Finding: the upload schedule starts at the first prediction, not the stage's first update

Most differing holds are the PS2's: a +7 ms graphics upload every 7 updates, 3 updates after the arcade's (Stage 1).
The schedule (`arcade_upload_runs.h`) counts from the stage's first update. `cost_over_deadline` takes its origin
(`scene_tick`) at the first prediction of a scene. Every pass that does not predict calls `cost_forget()`, which
clears `cost_scene`, so the origin moves to the first prediction after any such pass, here the end of the opening:
Stage 1 tick 823 instead of 470 (353 updates; 353 mod 7 = 3), Stage 2 tick 8955 instead of 8457. The arcade's Stage 1
upload run ends at update 580, schedule offset 581 from update 0 (the `{2, 49, 7, 77}` run); the PS2's ends at 933.

With the origin at the stage's first update (computed offline from the traces: the upload term moved, nothing else):

| Run | Agreement | Held refreshes PS2 / arcade / both | Cost error | Bias |
| --- | ---: | --- | ---: | ---: |
| Stage 1 | 99.62% -> 99.71% | 65 / 72 / 59 | 0.66 -> 0.53 ms | −0.24 ms |
| Stage 2 | 96.47% -> 99.31% | 58 / 46 / 46 | 0.72 -> 0.57 ms | −0.21 ms |

**Fixed in replay format 28** (`rpl_upload_origin`). `arcade_slowdown_update()` runs on every gameplay update,
from `game_start.c` right after `rpl_update()`, whether or not the option is on, and takes the tick when the scene
(and attract flag) changes. It has to run there: the frame hook does not run during a stage's loading opening, the
slowdown gate only while the option is installed, and before a replay plays the game runs its own opening in scene 1
to tick 566, and `rpl_update()` then loads the recording's start state (scene 2, tick 470) on that same update. Before
format 28, playbacks keep the old origin. `SLOWDOWN_TRACE` stores the origin at +8 (tick) and +12 (scene key), and
the last 32 scene changes (tick, key) at 0x01CEFE00. `RPL_TEST_UPLOAD_ORIGIN` applies format 28's origin to an older
recording.

Measured on the PS2 (M1 Stage 1 with `RPL_TEST_UPLOAD_ORIGIN`, Stage 2 with the format switch at its entry), against
the same MAME runs; the PS2 game is unchanged (same inputs, same lockstep fields):

| Run | Origin | Agreement | Held refreshes PS2 / arcade / both | Events matched, extra | Per 60 | Cost error | Bias |
| --- | --- | ---: | --- | --- | ---: | ---: | ---: |
| Stage 1 | tick 470 | 99.71% | 65 / 72 / 59 | 4 of 5, 0 | 0.17 | 0.53 ms | −0.24 ms |
| Stage 2 | tick 8457 | 99.31% | 58 / 46 / 46 | 3 of 3, 0 | 0.40 | 0.57 ms | −0.21 ms |

The holds the PS2 still misses (Stage 1 from update 3143: the arcade at 16.8-17.9 ms, the PS2 at 14.7-16.3 ms)
and the slight negative bias are the model's own error, left for more stages and the PCB.

## Next

- Compare new runs (format 28) stage by stage.
- Every new lockstep stretch: add `SLOWDOWN_TRACE` to the trace disc and run the `-drc` measurement next to it.
- The PCB, once the input player is built, for the same updates.
