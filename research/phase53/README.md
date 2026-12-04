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
- `PORT_PART_WINDOW=1`: enemy types 9 and 12 do nothing while their y is negative or at least 0x3C00001, as the PS2 port did before replay format 26 (only that part of format 26; see below).

Stage entry now also carries the enemy slots' fire counters (`+0x9B`) and `+0x9E` (`counter`, `counter2` in `stage.state`). Neither machine's factories or slot init write them, and only game start clears them. So a later stage's type-6 enemies start from what Stage 1 left. Without them, Stage 2 of M1 split at update 639.

`tools/arcade_trace_ps2.py --partial` exports a playback that stopped early, for example a recording relabelled to a newer replay format so the PS2 plays it under the newer rules.

Results on M1 (recorded at format 24, 20,508 updates). The arcade loader waits are conformed in all runs (FF27 barrier, residency answers):

| Run | Seed matches through | y matches through |
| --- | --- | --- |
| Stage 1, MAME `PORT_LEFT=1` vs the PS2 at format 24 | 3456 | 5227 |
| Stage 1, MAME vs the PS2 with the card relabelled to format 25 | 1224 | 2663 |
| Stage 2 from entry, `PORT_LEFT=1`, slot counters imported | 692 | 2428 |

In the format 25 run the PS2 keeps firing the player's volleys every 8 updates from update 1081 while shot is held with no direction, but the arcade stops. The extra rank (−0x1E per volley) lets a type-13 enemy fire at update 1224.

### Replay format 26: three more port differences in Stage 1

With the card's own rules (format 24) the PS2 and the arcade first differ at update 3457. Three differences in the port's enemy and shot code explain every later Stage 1 split. RNG ARCADE now runs each as the arcade does, from replay format 26 (`rpl_part_window`; recordings before 26 keep the port's rules):

1. Enemy types 9 and 12 share the handler `0x0018D3B0` (arcade `0x0C06FF30`). The port's handler returns at once while the enemy's y is negative or at least 0x3C00001 (`0x0018D3D4`, `0x0018D3DC`). The arcade has no such test. On M1 a part spawned above the screen (update 3217, slot 69, y −16) never takes its direction, so its type-12 child never fires. On the arcade the child fires and retargets at update 3456. RNG ARCADE turns both branches into nops.
2. Type 75 (`0x00193A20`, arcade `0x0C078420`) turns toward the angle at +0x88 one step of +0x86 per update while its mode (+0x9F) is 1. Its 30-update event sets the mode to 1. The port then branches back to the mode test and takes the first step in the same update (`0x00194094`). The arcade goes to the frame update and takes the first step in the next update. Its frame (+0xC) and its next event then come one update early (M1 slot 6 from 3659: the event's draw at 3726 on the PS2, 3727 on the arcade). RNG ARCADE branches to the frame update (`0x00193B68`).
3. The player's second shot list (`0x0044D6C0`, 3 × 16 shots per player; arcade `0x0C21F8A0`) against the enemies (`0x0012B2D0`, arcade `0x0C05EAC8`). After any hit the arcade goes to the next shot (`0x0C05EBEA`). After a piercing shot (flag 0x800000) kills its enemy, the port adds the kill score and goes on testing the same shot against the remaining enemies (`0x0012B5B4` falls through). So it can hit a second enemy in that update, scoring 10 more and drawing for debris. On M1 at update 3828 shot 80 kills slot 1 and hits slot 0. RNG ARCADE jumps to the next shot (`0x0012B370`). The first shot list (`0x0012B660`) already goes to the next shot.

Playback no longer counts rank time creep during a replay hold. A hold runs the draw-only path `0x0012E1EC`, and that path passes the time creep at `0x0012E478`. The recording never ran those passes. Forced rank hid this, but a test with the game's own rank (`RPL_TEST_FREE_RANK`) lost 0x10 of rank per held pass (0x190 at update 322). `rpl_may_update` now restores the rank the hold began with.

Test defines for `build_trace_disc.py --define`: `RPL_TEST_PART_WINDOW` plays an older recording under the format 26 rules. `RPL_TEST_FREE_RANK` lets the game keep its own rank instead of the recorded deltas, which belong to the older rules' game once the two differ. `RNG_ARCADE_TRACE_SLOT=n` records slot n per tick at `0x01BD0000` (ticks T−400..T+31). With `--rng-tick T` the trace disc also logs rank events at `0x01BC0000` and player-shot hits (tick, shot, enemy, positions) at `0x01BF0000`, for ticks T−16..T+200.

| Run (M1 Stage 1, MAME `PORT_LEFT=1`) | Seed matches through | x, y, score, bullets, rank match through |
| --- | --- | --- |
| PS2 at format 24 | 3456 | 3456 (score), 5227 (y) |
| PS2 with format 26 rules and its own rank | 6862 | 6926 (end of the trace) |

From 6863, after the Stage 1 boss, the two machines draw the same seed values but hand one of them to a different consumer across an update boundary (the arcade's effect `0x0C0AB958` at the end of 6862, the PS2's player `0x00139148` at the start of 6863). From 6865 the end-of-update seeds stay apart. This does not change Stage 1 play. The Stage 2 fixture imports the PS2 seed at entry.


### Stage 2 of M1: replay format 27 and three more entry fields

Stage 2 runs from the Stage 2 entry fixture (`--sync-stage 2 --define RPL_TEST_FORMAT_STAGE=3 --define RPL_TEST_FREE_RANK`), so the card's format 24 rules hold through Stage 1 and the checkout's rules from Stage 2 entry. Four differences explained every split. Three are state the fixture did not carry, and one is a port difference:

1. **Camera scroll (update 690).** A list-B missile that leaves the screen is killed against the camera scroll (PS2 `0x00338DD4`, arcade `0x0C3929E0`). The entry state now carries it (`camera`).
2. **Item drop counters (update 821).** Every fifth kill drops an item (PS2 `0x00130B78`, arcade `0x0C06CB42`). The kill counter (PS2 `0x00338E58`, arcade `0x0C27DFF4`) and the index into the kind sequence `0x0020BF40` (PS2 `0x00338E54`, arcade `0x0C275DC8`) carry over from Stage 1. Each is a byte pair (in play, attract demo; selected by `0x00338E7C`). The entry state now carries both pairs (`drop_count`, `drop_kind`). Without the kind index the arcade dropped kind 0 where the PS2 dropped kind 3, with another hitbox.
3. **Burst allocator (update 1462, replay format 27).** The port's burst effect allocator `0x00120610` sets both of its cursors to 0x240 when it finds no free slot. The arcade's `0x0C0AA870` leaves them, so its next search starts where the last one did. RNG ARCADE now runs the arcade's search (`burst_alloc_arcade`, gated by `rpl_burst_alloc`; recordings before 27 keep the port's).
4. **The absent player's record (update 1541, seen at 1621).** As at Stage 1 (phase49, "Update 1900"), the arcade's absent P1 still holds the attract demo's ship and the PS2's is zero. Turrets that alternate their aim between the players (`0x0C057430`, PS2 `0x00136AD0`) turned down toward it on the arcade and up toward (0, 0) on the PS2. At 1621 slot 19's bullet spawned on screen on the arcade and above it on the PS2 (`0x0C0A81B0`, PS2 `0x00124310`), so the PS2 skipped its `rand_n(4)`. `arcade_stage_entry.lua` now zeroes the absent player's record at entry, as `CLEAR_P2` does at Stage 1.

The camera and counters sit at entry + 0x7F0 (mark `CAM3`); older traces without the mark export without them.
