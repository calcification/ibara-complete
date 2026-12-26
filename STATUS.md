# Project status

Updated 2026-12-04 (UTC) after commit `7c57b20`, branch `claude/ibara-black-label-ps2-rm9qnw`.

**Rule for every session (Claude or Codex):** read this file and `git log --oneline -20` before reporting status, and
update this file in the same commit as any change it describes. Facts here must be checkable against a commit. The
full dated list of every commit, by whom and on which branch, is in [docs/HISTORY.md](docs/HISTORY.md)
(regenerate with `python3 scripts/history_log.py > docs/HISTORY.md`).

## The 1.0 plan (revised 2026-12-04: 1.0 is close to final)

Players cannot receive updates once they have patched their disc, so 1.0 must already feel dialled in against both
MAME and a real PCB. Parity is the bar again, now including the PCB. (Superseded earlier the same day: "parity is not
the bar; Stages 5-6 slowdown and one Noir run".)

**Release criteria**

1. **Arcade game logic matches MAME on every stage.** With GAME LOGIC ARCADE and RANK ARCADE on, each of Stages 1-6
   (and the second loop if reached) matches MAME on every compared field (seed, position, score, enemies, bullets,
   enemy types, rank) from stage entry to stage end, on at least three different runs. The runs cover different
   ships and both sides (P1 and P2). Stage entry is the PS2's state (research/phase53), so one stage's difference
   does not spoil the next. Each difference found is fixed under a new replay format.
2. **Whole runs match MAME end to end.** At least three complete runs recorded on the final build play from the
   start to the end in MAME in lockstep (no per-stage injection), every field matching.
3. **Slowdown matches.** SLOWDOWN ARCADE's holds match MAME update by update on those runs, and match the PCB within
   an agreed tolerance on every stage. Where MAME and the PCB disagree, the PCB decides.
4. **The PCB agrees.** Runs fed to a real Ibara PCB through the input player (tools/pcb_tap, `2d20e96`) give the same
   game as MAME and the PS2 (position, score, stage end times), and its measured slowdown is the reference for 3.
5. **Noir matches Black Label.** Noir with ARCADE settings matches MAME's Black Label on every stage, on at least one
   complete run. There will be no Black Label board (decided 2026-12-11): Noir's game logic is judged against MAME
   alone, and its slowdown comes from the Ibara PCB. Both sets run on the same CV1000 hardware and engine, so the
   per-update cost model fitted to the Ibara board's measured holds (criterion 3) is applied to Black Label's object
   counts. Stock MAME shows almost no Black Label slowdown, so it is not a reference for Noir's holds.
6. **Release freeze.** One final replay format. Every replay recorded on 1.0 or later plays back identically forever:
   from 1.0 on, each replay-visible change gets a new format and older 1.0+ replays keep their rules. Replays from
   test builds (formats 8 to the last before 1.0) are not kept: at the freeze every pre-1.0 format check in
   `ps2/hooks/rpl.c` is removed, leaving only the current behaviour (see "Replay formats"). The patcher, tests and
   both patches verified as usual.

**Why MAME parity alone is not enough.** MAME runs the arcade program itself, so game logic that matches MAME should
match the PCB when each input reaches the same game update. Two things can still differ: MAME's CV1000 timing is an
approximation (slowdown shifts which update an input lands on), and the PCB keeps state from before the coin (the
attract demo's leftovers, research/phase49 "Update 1900"). Both are only settled on a real board.

**Needed from the user**

- Runs recorded on the latest build: three or more complete Arcade runs (different ships, P1 and P2), and at least
  one complete Noir run.
- PCB access for criteria 3-4 (and Noir's slowdown, criterion 5): an Ibara PCB only, the input player built and wired
  (tools/pcb_tap/README.md: Pico, level shifters, sync separator; the firmware is not yet tested on hardware), and a
  direct video capture for timing the holds.

## Done toward 1.0

| Date | Who | Commit | What |
| --- | --- | --- | --- |
| 12-02 | Claude | `9013d7e` | Each game starts from the arcade's random seed (K88) |
| 12-02 | Claude | `a77b080` | OPTION > GAME SETTING with three rows, each PS2 / ARCADE (K89) |
| 12-02 | Claude | `302b0e4` | RANK ARCADE: the original arcade's rank (K90) |
| 12-02 | Claude | `a2da6e7` | SLOWDOWN ARCADE: per-update arcade cost model decides each hold (phase 51) |
| 12-02 | Claude | `dde1021` | SLOWDOWN ARCADE in Noir and Arrange too (K93) |
| 12-02 to 12-03 | Claude | `67de154` to `6cbca88` | RNG ARCADE draws as the arcade (K92, K96-K101, formats 13-24) |
| 12-03 | Claude | `b8cc120` | ARCADE MODE > CONFIG: EXIT works again (row number after the SLOWDOWN row was removed; test added) |
| 12-03 | Claude | `3bab2da` | Stage 2 freeze fixed (any ship, RNG ARCADE on): the cover-grid hook overwrote a leaf routine's return address |
| 12-03 | Claude | `d0b319b` | Format 25: the arcade's full-speed Left step on diagonals |
| 12-03 | Claude | `9ef907e` | Format 26: three enemy/shot rules; **Stage 1 parity on route M1** (seed to 6862, play fields to 6926) |
| 12-04 | Claude | `d9ba3a1` | Format 27: burst allocator; **Stage 2 parity on M1 for the first 2,200 updates** (every compared field) |
| 12-04 | Claude | `98de97f` | GAME SETTING row renamed RNG -> GAME LOGIC (menu text only) |
| 12-04 | Claude | `ac3d61c` | Format 28: SLOWDOWN ARCADE's upload schedule counts from the stage's first update (phase 54) |
| 12-04 | Claude | next commit after `96212d7` | Format 29: the opening fade no longer runs the background layers twice; **N1 whole run compared stage by stage** (phase 55) |
| 12-04 | Claude | next commit after `8673abf` | Format 30: the arcade's stage-script timing (Stage 3 opening, `FF11`, `FF2A`); N1 Stage 3 split 752 -> 791 (phase 55) |
| 12-04 | Claude | next commit after `d59e3be` | Format 31: SLOWDOWN ARCADE streams Stage 6's boss textures from its FF0C request, as the arcade does; N1 Stage 6 slowdown 94.60% -> 99.56% of updates agree (phase 55) |
| 12-04 | Claude | `4792f17` | Format 32: RNG ARCADE starts each game with the bullets' emitter counters (+0x51) as the arcade's boot copy leaves them, read from the user's ibara_u4; N1 Stage 4 first split 914 -> 3953 (phase 55) |
| 12-04 | Claude | `e7a4719` | Format 33: GAME LOGIC ARCADE does not count a stage start as a player spawn (+0x27C, the death drop's item sets); format 32 Arcade mode only; N1 Stage 4 seed matches to its end (phase 55) |
| 12-04 | Claude | `5b169b5` | Stage comparisons feed MAME the recording's between-update presses (taps.tsv, TAPS); N1 Stage 3 matches to its end (phase 55) |
| 12-04 | Claude | `21b76dd` | Format 34: GAME LOGIC ARCADE sends enemy kinds 33/34 of subtype 63..71 through their rand(4) death branch, as the arcade's switch; N1 Stage 5 split 2769 -> 2836 (phase 55) |
| 12-04 | Claude | `0c48477` | Stage entry carries the enemy slots' leftover +0x50 into MAME (kind 33's phase source); N1 Stage 5 matches on every field to the playback's end (7784 updates) (phase 55) |
| 12-04 | Claude | `5c7b9af` | Format 35: GAME LOGIC ARCADE gives enemy kind 64's death sparks the arcade's type (+0xB0) and count (+0xA9); N1 Stage 6 split 1928 -> 3239 (phase 55) |
| 12-04 | Claude | `0020869` | Stage entry carries the player's spawn count into MAME (a death's item sets); N1 Stage 6 matches on every field over the 3299-update playback (phase 55) |
| 12-05 | Claude | `a6b93d4` | Format 36: RNG ARCADE starts each game with the list-B shots' spark counters (+0x30) from the arcade's boot copy (patcher IBARA-GRID-04) (phase 55) |
| 12-05 | Claude | `0a4331b` | Format 37: GAME LOGIC ARCADE drops the port's extra rand in a list-B shot's turn after a hit; N1 Stage 1 matches on every field to the Stage 2 entry (6454 updates) (phase 55) |
| 12-05 | Claude | `75a6c02` | OPTION > GAME SETTING: RANK folds into GAME LOGIC (two rows: GAME LOGIC, SLOWDOWN); new games and recordings set the rank bit from GAME LOGIC, older recordings play as recorded |
| 12-05 | Claude | next commit after `5c42970` | Phase 56: the player's MAME run 1 (Stages 1-3, 32,366 frames) replays every frame on MAME 0.289 with a once-booted nvram; recording/checking notes |
| 12-05 | Claude | `733d304` | Format 38: GAME LOGIC ARCADE freezes for the PS2's loads (a loader check that would fail answers ready, the game holds draw-only until the queues are empty), as the arcade's stage script never waits on them (phase 56, the player's run 1: Stage 1's opening wave 66 updates late); make_patch's run limit 28 KB |
| 12-05 | Claude | `0432c23` | Format 39: GAME LOGIC ARCADE's stage-opening FF08 answers ready on the arcade's update (7 per background image after the stage's first update: the arcade's loader turns out one image every 7 updates); phase 56 run 1 on the PS2 now matches the arcade through update 1,619 (35 before), to the attract leftovers phase 49 found |
| 12-05 | Claude | `c08d256` | Format 40: RNG ARCADE starts each game with the enemies' +0x98 (type-10 re-aim counter) and the idle P2's position as the arcade's boot copy left them (patcher: IBARA-GRID-05, from the user's ibara_u4); phase 56 run 1 matches through update 6,168 (1,619 before), to Stage 2's FF08, where format 39's image count reads the port's longer layer list |
| 12-05 | Claude | `df3aec4` | Format 41: GAME LOGIC ARCADE's FF08 counts the arcade's background images per stage (4, 6, 8, 7, 10, 6; MAME run 1 and a stage-select probe, `research/phase56/mame_stage_openings.lua`), not the port's longer layer lists; phase 56 run 1 matches through update 9,171 (Stage 2), to an enemy texture the PS2 preloads and the arcade loads on demand |
| 12-05 | Claude | next commit after `df3aec4` | Format 42: a replay made from an arcade run can carry the arcade's texture events (stream op 0x84, `tools/mame_to_replay.py --textures` from `research/phase56/mame_textures.lua`, no -debug); an unmatched residency check answers not ready while one of the type's images is queued on the arcade. Phase 56 run 1 matches through update 14,453 (Stage 2), to a bullet the arcade removes at the screen edge and the PS2 keeps |
| 12-05 | Claude | next commit after `7bbd824` | Format 43: RNG ARCADE writes the second player's boot position at the PS2 record's +0x10 / +0x14 (the PS2's player records are 0x290 apart; formats 40..42 wrote +0x00 / +0x04); `mame_to_replay.py --ibara-rom` puts it in a converted replay's start state. Stage 2's slot-73 enemy turns its arms to P2 at run 1's update 14,400; run 1 now matches through update 16,008 |
| 12-05 | Claude | next commit after `38d8795` | Format 44: RANK ARCADE gives back the time creep of the frame that accepts a continue (the PS2 accepts Start a frame after the arcade). Test-only RPL_XTRACE_FRAMES (per-frame rank, tick, countdown). Run 1 matches through update 16,421 |
| 12-05 | Claude | next commit after `ea99847` | Format 45: GAME LOGIC ARCADE replays count the continue screen's frames in the frame counter 0x00338CDC, as the arcade's 0x0C286298 (a Stage 2 boss part fires on its parity); `mame_record.lua` logs the arcade counter and `mame_to_replay.py` starts a converted replay's there (`--frames0` for older logs). Run 1 matches through update 20,127 (16,421 before) |
| 12-05 | Claude | next commit after `5fbf940` | Format 46: GAME LOGIC ARCADE's loader holds give back the stage script's countdowns (FF18 timer 0x00338E44, wait 0x00338DFC) that the held frames ran down; Stage 3's post-midboss wave no longer comes 23 updates early. Run 1 matches through update 22,861 (20,127 before) |
| 12-05 | Claude | next commit after `d460d58` | Format 47: under GAME LOGIC ARCADE enemy kind 0x31 turns on (frame counter + slot) & 3 as the arcade (0x0C07B914); the port divided the slot by 180 twice and turned on the counter alone, slot 11 an update early. Run 1 matches through update 26,010 (22,861 before) |
| 12-06 | Claude | next commit after `02f907b` | Format 48: RNG ARCADE starts each game with the enemies' aim angles (+0x86) as the arcade's boot copy left them (patcher IBARA-GRID-06); run 1's turret at slot 142 fired at update 25,933 in another direction |
| 12-06 | Claude | next commit after `9f3d857` | Format 49: under GAME LOGIC ARCADE a loader hold's frames run no stage script (format 46's give-back had undone a wait FF04 set in the hold), and the loader routine's second main-script pass runs only in a stage's first 512 updates; run 1's Stage 4 boss comes on the arcade's update. Run 1 matches through update 29,426 of 29,927 (27,177 before) |

Route M1 is the user's Dyne P2 Arcade replay (format 24, 20,508 updates).

## In progress

- Workbench rebuilt (2026-12-04) and checked on M1 from a fresh container: Stage 2 (the commands below, `--count
  2227`) matches on every field for all 2,227 updates; Stage 1 (phase53 trace disc with `--define RPL_TEST_PART_WINDOW
  --define RPL_TEST_FREE_RANK`, `tools/arcade_trace_ps2.py --partial`, MAME `arcade_gate_match.lua` with `GATE_MATCH`
  and `LOADER_GATES` = the export's gates.tsv, `MATCH_RESIDENCY=1 CLEAR_FREE=1 CLEAR_P2=1 PORT_LEFT=1 MAXUPD=6926`,
  `tools/arcade_sync.py`) gives seed through 6862 and x, y, score, bullets, rank through 6926.
- Whole run N1 (format 28, 86,180 updates, all six stages; research/phase55). It plays to its end. First splits
  against MAME:
  - Stage 1: 5784 (470 before format 29; all 5781 updates match under `-drc`).
  - Stage 2: 671, a test artifact (the recorded loader gates have format-28 timing; with them moved, 894, which
    is the recorded rank deltas).
  - Stage 3: 1517 (752 before format 30, 791 before the fixture carried the enemy slots' turret aim).
  - Stage 4: 953 (the seed alone from 914: the same draws, split at different update boundaries).
  - Stage 5: 3047 (the seed from 2769).
  - Stage 6: 1959 (the seed from 1928; 788 before the entry fixture carried the pods' formation codes).

  Each split is described in the phase 55 README.

## Left for 1.0

| Item | Criterion | State |
| --- | --- | --- |
| Stage 1 vs MAME | 1 | Matches on M1 (one run); seed differs after the boss (6863), play unaffected. Enemy count and type sum differ for updates 331-332 only (the PS2 spawns two opening enemies in one update, the arcade one update apart), not yet explained. Two more runs needed |
| Stage 2 vs MAME | 1 | M1 matches on every field for all 2,227 updates the PS2 can play: under the new rules the recorded inputs stop fitting and the ship stops moving at update 10214 (Stage 2 + 2,227). The rest of Stage 2 needs a run recorded on the current build |
| Stages 3 and 5: fixture entry (Stages 2, 4, 6 exist) | 1 | Done: research/phase55 `run_export.py` makes an entry fixture for each of Stages 2-6 from one playback |
| Stages 3-6 vs MAME | 1 | First splits on N1 (phase 55): Stage 3 at 1517 (752 before format 30), Stage 4 at 953, Stage 5 at 3047, Stage 6 at 1959 (788 before the fixture carried the pod codes); the seed column alone can split earlier (draws at different update boundaries) |
| Whole runs end to end in MAME | 2 | Not started; needs runs recorded on the final rules |
| Slowdown vs MAME, update by update | 3 | Measured on lockstep runs (research/phase54). Format 28 fixed SLOWDOWN ARCADE's upload schedule origin (it started at a stage's first prediction, 353 / 498 updates late): M1 Stage 1 99.71% of updates agree (held refreshes 65 PS2 / 72 arcade), Stage 2 99.31% (58 / 46), no extra PS2 slowdown events. N1 (phase 55): Stage 1 100% over 5288 updates (no holds either side), Stage 4 99.76% (18 / 18), Stage 5 99.86% (28 / 25), no extra PS2 events; Stage 3 100% (264 updates); Stage 6 99.56% (77 / 73, 72 both; 94.60% before format 31: the arcade preloads the boss's 103 images with an FF0C the PS2 script does not have, and streams them every 7 updates; phase 55). Remaining: the model's own error (bias about -0.2 ms on M1, +0.2 to +0.6 ms on N1 Stages 4-5); Stage 2 not measured |
| PCB input player built, tested, PCB runs captured | 3, 4 | PC side checked in MAME; hardware not built or tested |
| Noir lockstep vs MAME's Black Label | 5 | Workflow ready (research/noir, branch `claude/kind-darwin-wx2mu8`): Black Label recorder `tools/mame_record_bl.lua`, Noir conversion and comparison through run_pipeline.py; a scripted test run splits at update 1 (start y), 2 (seed cadence), 32 (scroll), 36 (first spawn). Waiting for the player's first Black Label run |
| Final replay format, patches, tests | 6 | Last |

Every new lockstep stretch also gets a slowdown comparison (research/phase54: `--define SLOWDOWN_TRACE` on the trace
disc, the same run under `-drc` in the probed MAME, `slowdown_compare.py`). Model changes are batched until several
stages show the same miss; the final calibration waits for the PCB.

Suggested order: finish Stage 2, add Stage 3/5 entry, then Stages 3-6 on M1 (fixes go in as new formats); meanwhile
the user records new runs and builds the PCB input player. Then whole runs, slowdown, PCB runs, Noir, freeze.

## Workbench setup (a new session starts here)

The tools are in the repository; the inputs are the user's own files and never go in git. A new cloud session has
none of the previous session's scratch files, so rebuild in a scratch directory `$S` (here: the session scratchpad).

**From the user (upload each session):**

| File | Put at | Used for |
| --- | --- | --- |
| `Ibara (Japan).iso` (SLPM-66301) | `$S/iso/Ibara (Japan).iso` | every build |
| `ibara.zip` (MAME set: ibara_u4, u2, u23, u24, ibarao/) | `$S/ibara_rom/ibara.zip` | patcher, MAME, `arc_disasm.py` |
| `ibarablk.zip` | `$S/blk/ibarablk.zip` | KURO build, Noir, Black Label MAME |
| PS2 BIOS (`ps2-bios-japan.zip`) | `$WORK/ext/pcsx2/build/bin/bios/` | PCSX2 |
| Memory card with replays (`.mc2` = raw card image) | `$S/sync/M1.card` | `tools/replay_check.py` as is |

**Emulators (build once per container, ~1 h each):**

- MAME (CV1000 only), commit `50a26b443865e03d4fd4f6c0291586fc3918b541`:
  `git clone https://github.com/mamedev/mame.git && cd mame && git checkout 50a26b44 && make SUBTARGET=cv1k
  SOURCES=src/mame/cave/cv1k.cpp NOWERROR=1 OPTIMIZE=2 SYMBOLS=0 NO_USE_PORTAUDIO=1 NO_USE_PIPEWIRE=1 -j4`.
  The binary is `cv1k`; run lockstep with `-nodrc` (the SH-3 interpreter).
- PCSX2 v1.7.4000 at `$WORK/ext/pcsx2`: `git clone --depth 1 --branch v1.7.4000 --recurse-submodules
  --shallow-submodules https://github.com/PCSX2/pcsx2.git pcsx2`, then `cmake -S . -B build -G Ninja
  -DCMAKE_BUILD_TYPE=Release -DQT_BUILD=ON -DUSE_VULKAN=OFF -DWAYLAND_API=OFF -DUSE_SYSTEM_SDL2=ON
  -DDISABLE_ADVANCE_SIMD=ON && ninja -C build`. Headless use: `tools/pcsx2_session/README.md`. Set `WORK` to the
  directory holding `ext/`.
- Python: `pip install capstone zstandard pillow pytest` (disassembly, PCSX2 savestates, `tomenu.sh`, tests).
- System packages (Ubuntu 24.04): `gcc-mips-linux-gnu` (hooks), `xdotool imagemagick` (sessions), and for PCSX2
  `qt6-base-dev qt6-base-private-dev qt6-tools-dev qt6-tools-dev-tools qt6-l10n-tools libqt6svg6-dev libsdl2-dev
  libaio-dev libpcap-dev libpng-dev libxrandr-dev libx11-xcb-dev libegl-dev libgl-dev libasound2-dev libpulse-dev
  libudev-dev libcurl4-openssl-dev libwebp-dev libjpeg-dev liblzma-dev libzstd-dev libfmt-dev libsoundtouch-dev`.
- MAME: `SOURCES` must also list the nine blitter files, or the link fails on `draw_sprite_*`:
  `SOURCES=src/mame/cave/cv1k.cpp,src/mame/cave/cv1k_v_blit0.cpp,...,src/mame/cave/cv1k_v_blit8.cpp`. After
  changing `SOURCES` add `REGENIE=1`, or make keeps the old project files.
- PCSX2 config: write the portable ini with `scripts/pcsx2_headless.py`'s `setup()` (BIOS SCPH-50000 v1.70, software
  renderer) and add `ToggleFrameLimit = Keyboard/F4` under `[Hotkeys]` (`tools/replay_check.py` presses F4). Link
  `tools/pcsx2_session/*.sh` into `$WORK` (the scripts call `$WORK/launch.sh` etc.), then boot once and save the
  Mode Select screen as `$WORK/runs/t1.png` (`ctl.sh shot`; see that README).
- Slowdown measurement (research/phase54): a second MAME tree with `research/phase51/mame_cv1k_probe.patch` and
  `research/phase54/mame_cv1k_drc_flush.patch` applied (copy the built `mame` tree and rebuild: only the patched
  files compile). Run it under `-drc` with `IBARA_DRC_FLUSH=1`; keep the unpatched build for `-nodrc` lockstep.
- Dropbox links: `www.dropbox.com` redirects to a different `uc….dl.dropboxusercontent.com` host on every request,
  which the network rules cannot list. Fetch the same `/scl/fi/...?rlkey=...&dl=1` path from
  `https://dl.dropboxusercontent.com` instead.

**Commands (Stage 2 of M1 as the example; change the stage, tick and card for others):**

```sh
S=/path/to/scratch; I="$S/iso/Ibara (Japan).iso"
# hooks after any change, then the release patches (the ISO builder refuses to overwrite: delete old outputs)
python3 scripts/build_ee_hooks.py
python3 scripts/build_black_label_iso.py "$I" --output $S/kuro.iso                 # no ROM options
python3 scripts/make_patch.py "$I" $S/kuro.iso --output patcher_src/ibara_kuro.patch
python3 scripts/build_black_label_iso.py "$I" --no-noir --output $S/base.iso
python3 scripts/make_patch.py "$I" $S/base.iso --output patcher_src/ibara_base.patch
python3 scripts/build_patcher.py                                                  # patcher/ibara_patcher.py
# check: ibara_patcher.py with a set of ROMs == a direct build with the same ones (cmp), with and without ibarablk. Then python3 -m pytest -q tests

# trace disc (test only; afterwards: git checkout ps2/prebuilt/kuro.json && python3 scripts/build_ee_hooks.py)
python3 research/phase53/build_trace_disc.py "$I" $S/t.iso $S/t.json --bl-rom $S/blk/ibarablk.zip \
  --ibara-rom $S/ibara_rom/ibara.zip --sync-stage 2 --define RPL_TEST_FORMAT_STAGE=3 \
  --define RPL_TEST_FREE_RANK [--define RNG_ARCADE_TRACE_SCENE=3u --rng-tick T]
# PS2 playback (one PCSX2 at a time: replay_check kills PCSX2)
WORK=$S python3 tools/replay_check.py $S/sync/M1.card $S/t.iso --syms $S/t.json --out $S/out --limit 20600
# fixture: entry state, input slice, PS2 rows, loader answers
python3 research/phase53/export_stage.py $S/out/A0.p2s 2 $S/fx --count 2200 --recorded-version 24
# MAME from the same stage entry (fresh cfg/nvram dirs each run; MAME runs can go in parallel)
START_STAGE=2 STAGE_STATE=$S/fx/stage.state REPLAY=$S/fx/inputs.txt GATE_MATCH=$S/fx/gates.tsv \
  MATCH_STAGE_LOADER=1 BATCH_EFFECTS=1 EXTEND_BATCH=1 MAXUPD=2200 OUT=$S/arc.txt \
  cv1k ibara -nodrc -rompath $S/ibara_rom -cfg_directory $S/cfg -nvram_directory $S/nv -noreadconfig -noplugins \
  -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 \
  -autoboot_script research/phase53/arcade_gate_match.lua
python3 research/phase53/compare_stage.py $S/fx/ps2.txt $S/arc.txt
```

Stage 1 uses `research/phase49/build_trace_disc.py`, `tools/arcade_trace_ps2.py` and `tools/arcade_sync.lua` with
`CLEAR_FREE=1 CLEAR_P2=1` (research/phase49 and phase53 READMEs). Debugging tools and the method:
`research/tools/README.md`.

**Gotchas:** the ISO builder will not overwrite an existing output; never commit ROMs or data read from them; never
write test data into 0x01D00000-0x01E80000 or 0x01EC0000-0x01EDFFFF; a replay-visible gameplay change needs a new
replay format and a version gate (`ps2/hooks/rpl.c`); `tools/arcade_sync.lua` options must change nothing when off.

## Replay formats

Each recording keeps the rules of the format it was made with, so older replays play back as recorded.

**Pre-1.0 replays are dropped at the freeze** (user, 12-04). Until then every format stays: the tools depend on them
(M1, format 24, is the Stage 1-2 test case; the `RPL_TEST_*` switches play old recordings under newer rules). At the
freeze:

- Remove every `rpl_*()` check for a format before 1.0 and the behaviour it keeps; only the current rules remain.
- 1.0's format takes the next number (30 or later), never a reset to 1, so a 1.0 build can never read a test build's
  file as one of its own.
- A pre-1.0 file in the REPLAY menu shows a clear "recorded on a test build" message and is not played; check that
  it cannot crash or play wrong.
- Rebuild the test cases on 1.0 recordings (lockstep, slowdown, TEST_MATRIX), and drop the `RPL_TEST_*` switches that
  only exist for old formats.
- From 1.0 on, the rule above holds for every format.

Replays on test-build cards will not play on 1.0: capture any footage worth keeping as video before switching.

| Format | Change |
| --- | --- |
| 8 | Bomb wait |
| 9 | Frames without an update (CONTINUE and pause kept) |
| 10 | Checkpoints every 512 updates |
| 11 | Boss-clear roses |
| 12 | GAME SETTING options |
| 13 | RNG ARCADE's arcade draws (rng_arcade.c) |
| 14 | SLOWDOWN ARCADE in Noir and Arrange |
| 15 | Black Label mixed rose merges |
| 16 | RNG ARCADE's bounded draws |
| 17 | RNG ARCADE scales every bounded draw |
| 18 | Cover-grid residue |
| 19 | Depth-grid residue |
| 20 | Effect allocation retries |
| 21 | Script op 3 scroll term |
| 22 | The other two effect allocators |
| 23 | Rose float phase and 16-bit bounded draws |
| 24 | Kind-18 explosion size |
| 25 | Full-speed Left step on diagonals |
| 26 | Types 9 and 12 run off screen, type 75 turns after its event, a piercing kill ends the shot |
| 27 | Burst allocator keeps its cursors on a failure |
| 28 | SLOWDOWN ARCADE's upload schedule counts from the stage's first update (research/phase54) |
| 29 | A stage's opening fade runs only the background main script; layer records run once an update (research/phase55) |
| 30 | The arcade's stage-script timing: Stage 3 opening order and `FF11` count, no update spent on `FF2A` after a stage's `FF16` (research/phase55) |

(Format 4, `164c4b1`, added loader gates and the fuller start state; formats 5-7 are in `git log -S RPL_FORMAT -- ps2/hooks/rpl.c`.)

## Codex branches not merged

| Branch | What |
| --- | --- |
| `codex/arcade-even-stage-parity` | K104 Stage 2/4 parity findings (handoff used for Stage 2) |
| `codex/arcade-input-route` | Original Ibara inputs across MAME and PCSX2 |
| `codex/arcade-slowdown-hardware-test` | Controller-triggered slowdown hardware test |
| `codex/boss-clear-rose-tests`, `codex/noir-boss-roses` | Black Label boss-clear rose measurements |
| `codex/opl-mmce-pad-test`, `codex/iso-mmce-read-test` | Standalone OPL / MMCE testers |
| `codex/kuro-practice`, `codex/phase3-boot-validation`, `codex/noir-replay-late` | Early work, superseded or cherry-picked |

## How the project got here (by day)

Every commit is in [docs/HISTORY.md](docs/HISTORY.md). Totals: Claude 228, Codex 79, Josh's account 34 (includes
Codex sessions run as that account), initial import 2.

- **11-20.** Josh's account: research handoff, homebrew boot paths, launcher, progressive video. Claude: arcade vs Black
  Label code delta, EE code-injection pipeline, SH-3 to EE matcher, first Black Label features (K01-K12: XTC, weapon
  stock, shot levels, rank, enemy HP and fire timers), stage comparison tools, one-command ISO build.
- **11-21.** Claude: Black Label pods, held fire, shot cap, KURO in Mode Select, Tate/240p video, rank gauge, in-game
  options, instant KURO, bullet cancel, rank bar, ship select research. Josh's account: KURO navigation and patcher.
- **11-22.** Claude: ship select screen, hit sparks, graze sphere, XTC popup, ISO-size rule. Josh's account: KURO
  exit/rank/save fixes, Tate patcher, ship select before takeoff.
- **11-23.** Josh's account: NOIR MODE plaque and label, HUD, Game Over and save isolation, P2 joins. Claude: skip
  NOW LOADING (K40-K41), select theme decoder. Codex: slowdown hardware test.
- **11-24.** Codex: arcade slowdown deadlines and draw-cost fit, Noir XTC pods. Claude: select theme, Noir rank,
  stages 3-6 vs Black Label, PCB input tap kit, single loop.
- **11-25.** Claude: two-player select, Noir key config, Arrange CONFIG rows, graze sound, XTC glow, select screen
  backdrop and animation, stage music. Codex: stage logs, stage 6 rose timer, Hadou checks.
- **11-26.** Codex: stage 6 rose barrage, shot contacts, 80 seeded damage captures, pod rates, homing traces, logo
  capture. Claude: Hadou drops, stage 6 rose form (K58), two-player takeoff (K59), piercing shots (K60), homing
  headings (K61), load screens closed (IOP-bound).
- **11-27.** Claude: input lag (3 frames, same as MAME), replay experiment.
- **11-28.** Claude: a game starts clean (K62), memory card module, replays recorded/saved/played (K63-K65), format 4.
  Codex: Noir replay drift traced and fixed.
- **11-29.** Claude: freeze after the Stage 3 boss fixed (replay buffer moved). Codex: boss erase animation, Noir
  restart, Arrange replay settings, Auto Bomb, boss health bars, config persistence.
- **11-30.** Codex: OPL/MMCE testers, hardware feedback fixes, restart boundaries, K77.
- **12-01.** Codex: K78-K79 (config save, Practice loadouts), input verification. Claude: reproducible builds, RAM
  canary, K80-K84 (Practice popups, CONFIG rows, replay checker, boss bars, CONTINUE/pause in replays).
- **12-02.** Claude: checkpoints (K85), pauses/roses (K86), NOIR needs the BL ROM set (K87), lockstep with MAME
  (phase 49), arcade seed/settings/rank (K88-K90), PCB input player, slowdown cost model and SLOWDOWN ARCADE (phase
  51, K93), one RNG generator (K92), Noir rose popups (K94). Codex: loader waits, rank rules and creep, slowdown
  predictors, Stage 1 RNG traces.
- **12-03.** Claude: RNG ARCADE rules (K95-K101, formats 21-24), CONFIG EXIT fix, Stage 2 freeze fix, formats 25-26,
  Stage 1 parity on M1. Josh's account (Codex): K104 Stage 2/4 parity handoff.
- **12-04.** Claude: format 27 and Stage 2 parity (first 2,200 updates), GAME LOGIC rename, this file.
