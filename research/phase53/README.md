# Later-stage Arcade parity fixture

The trace build captures the beginning of Arcade Normal stages 2, 4 and 6. Test a recording from the main replay menu. An older replay keeps its recorded rules up to the requested stage. At entry, `--sync-stage` switches to the checkout's RNG rules in RAM. Use the original replay format to validate the stream checksum when exporting.

```sh
python3 research/phase53/build_trace_disc.py CLEAN.iso TRACE.iso trace-syms.json \
  --ibara-rom ibara.zip --bl-rom ibarablk.zip --sync-stage 2
python3 research/phase53/export_stage.py TRACE.p2s 2 RUN --count 1200 --recorded-version 15
```

In the example, save the PCSX2 state at least 1,200 updates after Stage 2 entry. The trace build records up to 2,400 updates per supported stage. Add `--rng-tick N` at build time to export the draw trace around native PS2 tick N. Output includes an entry state, a replay input slice, gameplay rows and the loader answers from the original recording.

Use fresh cfg and NVRAM directories for each MAME run. The fixture selects the Normal stage by its position in the level list. It imports the active player's seed, rank, position, fire state, score, ship, lives, bombs, shot level, fragments and pods. It supports the P1 and P2 routes with one active player. The capture omits active effects and enemies carried across the stage boundary.

```sh
START_STAGE=2 STAGE_STATE=RUN/stage.state REPLAY=RUN/inputs.txt OUT=RUN/arc.txt \
  MATCH_STAGE_LOADER=1 MAXUPD=1200 MAME ibara -rompath ROMS -nodrc \
  -video none -sound none -nothrottle -skip_gameinfo -noreadconfig \
  -nonvram_save -cfg_directory RUN/cfg -nvram_directory RUN/nvram \
  -autoboot_delay 0 -autoboot_script tools/arcade_sync.lua

python3 research/phase53/compare_stage.py RUN/ps2.txt RUN/arc.txt
```

Omit `MATCH_STAGE_LOADER` to leave the arcade's opening loader untouched. For the Stage 2 timing experiment, use `research/phase53/arcade_stage2_probe.lua` as the autoboot script and add these environment variables.

```sh
BATCH_EFFECTS=1 BYPASS_TEXTURE=1 EXTEND_BATCH=1 MATCH_WAVE_GATES=RUN/gates.tsv MATCH_TYPE6=1
```

This temporarily batches the opening secondary events, bypasses the arcade texture check on the first type-38 group, matches the recorded FF00 type-76 wait, and reproduces the first two failed type-6 texture checks while still consuming their script records. Use the SH-3 interpreter (`-nodrc`) for these temporary opcode writes. Use the native replay path to measure slowdown.

## Gate-matched lockstep (route M1: P2, Dyne, Stages 1 and 2)

`arcade_gate_match.lua` wraps `tools/arcade_sync.lua` (same options) and makes the arcade's texture-residency check (`0x0C057A50`) return the PS2's recorded answer (loader gate kind 0) for every type the PS2 checked in that update. It needs the SH-3 interpreter (`-nodrc`). Options:

- `GATE_MATCH=gates.tsv`: required. `GATE_LOG=path` lists the arcade's calls next to the PS2's answers.
- `BATCH_EFFECTS=1` / `EXTEND_BATCH=1`: the Stage 2 opening-event batching from `arcade_stage2_probe.lua`.
- `RNG_OUT=path RNG_FIRST_TICK=t RNG_LAST_TICK=t`: every arcade draw in those gameplay ticks.
- `PORT_LEFT=1`: the arcade's Left step moves by its argument, as the PS2 port did before replay format 25. Use it to compare against a PS2 trace of an older recording.

Stage entry now also carries the enemy slots' fire counters (`+0x9B`) and `+0x9E` (`counter`, `counter2` in `stage.state`). Neither machine's factories or slot init write them, and only game start clears them. So a later stage's type-6 enemies start from what Stage 1 left. Without them, Stage 2 of M1 split at update 639.

`tools/arcade_trace_ps2.py --partial` exports a playback that stopped early, for example a recording relabelled to a newer replay format so the PS2 plays it under the newer rules.

Results on M1 (recorded at format 24, 20,508 updates). The arcade loader waits are conformed in all runs (FF27 barrier, residency answers):

| Run | Seed matches through | y matches through |
| --- | --- | --- |
| Stage 1, MAME `PORT_LEFT=1` vs the PS2 at format 24 | 3456 | 5227 |
| Stage 1, MAME vs the PS2 with the card relabelled to format 25 | 1224 | 2663 |
| Stage 2 from entry, `PORT_LEFT=1`, slot counters imported | 692 | 2428 |

In the format 25 run the PS2 keeps firing the player's volleys every 8 updates from update 1081 while shot is held with no direction, but the arcade stops. The extra rank (−0x1E per volley) lets a type-13 enemy fire at update 1224.
