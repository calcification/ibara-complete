# Phase 56: PS2 replays made from arcade runs

The stage comparisons so far play a PS2 recording on the PS2 and feed its inputs to MAME. Each fix to the PS2 changes
its game, so an older recording no longer fits: the playback goes another way and usually dies (N1 under formats 32
and 33 ends at Stage 3 update 1836 and Stage 4 update 4013). Here the reference run comes from MAME instead: a player
records a run in MAME, the run is checked and measured here, and a PS2 replay is made from it. A fix then moves the
first split later in the same run.

## Recording a run (the player)

MAME 0.289 (the release; the CPU options at their defaults: the SH-3 recompiler on), the original Ibara set
(`ibara`, ver 2005/03/22 MASTER VER., '06.3.7), the default DIP switches, an empty cfg folder, and an nvram folder in
which the game has booted once (its saved EEPROM; see Checking). The version matters: later MAME runs the CV1000 screen
at 60.0184 Hz instead of 60.024 Hz and has other SH-3 timing, so a run made on one version does not replay on another.

```sh
mame ibara -nvram_directory nv -cfg_directory cfg_fresh -autoboot_script mame_record.lua -record run1.inp
```

Insert a coin, start, play. Quit with Esc when done; `ibara_run_<date>_<time>.txt` is then in MAME's working folder
(`IBARA_REC=path` chooses another name). Send the log and the `.inp`. The log has one line per frame: the scene, the
gameplay tick, the seed, both scores, the rank, each player's input bytes as the game computed them (+0x24C..+0x24F:
held, pressed, held on, released) and the raw ports; its header has MAME's version and every port's first value (the
DIP switches). The script writes nothing into the game.

## Checking a run (here)

On MAME 0.289 (`make SUBTARGET=cv1k SOURCES=src/mame/cave/cv1k.cpp,src/mame/cave/cv1k_v_blit0.cpp,...,
src/mame/cave/cv1k_v_blit8.cpp ...` at tag `mame0289`: that release keeps the blitter in nine more files), with an
nvram folder made by booting once (`mame ibara -nvram_directory NV -seconds_to_run 60`, then a copy of NV per check):

```sh
IBARA_LOG=run.txt OUT=check.txt mame ibara -nvram_directory NV_COPY -cfg_directory EMPTY -noreadconfig \
  -autoboot_delay 0 -autoboot_script tools/mame_playlog.lua
mame ibara -nvram_directory NV_COPY2 -cfg_directory EMPTY -noreadconfig -input_directory DIR -playback run1.inp \
  -exit_after_playback -autoboot_script tools/mame_record.lua   # IBARA_REC=play.txt: compare with run.txt
```

The first feeds the logged ports frame by frame and checks every frame's scene, tick, seed, scores and rank; the second
plays MAME's own recording and logs it again. The recompiler must be on, as when recorded (`-nodrc` runs other timing).
Per-update comparisons (arcade_sync.lua's feed, one update's inputs at a time) do not depend on that timing.

Run 1 (2026-12-04: coin, Stage 1, 2, to Stage 3, 32,366 frames): both match every frame. Two things had to match the
player's MAME first. The version: on a later build the boot already runs 10 to 21 frames ahead by frame 95, and
`-playback` stops at frame 1 (its frame times differ). The nvram: in an empty folder the game spends its first boot
setting up its EEPROM, the boot looks the same (scene, tick and seed match to frame 990) but the coin at frame 984 is
ignored (a coin at frame 2000 is taken); with a folder in which the game has booted once it is taken at 984 as it was.

## Status

- `tools/mame_record.lua`, `tools/mame_playlog.lua`: done; run 1 checked (above).
- `tools/mame_to_replay.py` (run -> REPLAY.DAT on a copy of a PS2 card holding an Arcade replay, whose header gives
  the PS2's own Stage 1 records) and `tools/mame_rows.lua` (the run's per-update rows, arcade_sync.lua's format, from
  `-playback`): run 1 converts to 29,927 updates (Stage 1 to its game over), the rows match that count. The pad
  block's repeat word follows 0x0010DDF0 (press, +17, every 5 refreshes; N1: all 86,174 updates). Button 2 (bomb)
  goes on pad bit 0x10, which the default KEY CONFIG maps to bomb (0x40, used before run 5, maps to nothing: the
  continue's ship pick, which reads the mapper on a frame without an update, saw shot alone); button 3 stays on 0x80
  (no key in the default config; unused so far).
- PS2 playback of run 1 (r60 trace disc, RPL_TEST_FREE_RANK): without loader answers the PS2 skips Stage 1's first
  type-54 spawns (arcade update 36); with the arcade's residency answers (`research/phase56/mame_gates.lua`, Stage 1
  only: -debug moves the recompiler's timing, run 1's debug playback leaves the log at frame 7,709) the PS2 holds
  308 draw-only frames but still spawns the opening wave at update 161 instead of 95: its stage script waits on the
  disc and texture queues (G_QUEUE / G_QUEUES, script FF27 / FF28) while the arcade's runs on. Phase 55 hid this by
  making MAME wait as the PS2 did (MATCH_STAGE_LOADER).
- Format 38 (GAME LOGIC ARCADE freezes for the PS2's loads: a loader check that would fail answers ready and the
  game holds draw-only until the queues are empty): run 1 on the r62 trace disc played 1,665 updates with 1,033
  held frames, but now 22 updates early: type 54 at update 14 (arcade 36), the opening wave at 73 (arcade 95).
- What the arcade's opening waits for (`q.lua`-style log of the arcade's residency table 0x0C38BC64 and the script
  cursor 0x0C2859A0 each frame, no -debug): the stage start queues the stage's images (Stage 1: 83), the background
  layers' first. The arcade's script (Stage 1 0x0C1EEFDC `0000 FF08`) waits on FF08 until those are resident; the
  loader turns out one image every 7 updates (upload at the stage's update 6, 13, 20, ...). The wait ends at update
  7n + 1: run 1 Stages 1-3, n = 4, 6, 8 images, updates 29, 43, 57; run 2 Stages 1-2 the same. The PS2's script
  has five FF10 group requests, FF27 and FF2A before its FF08 (0x001EB04E); each stage script has one FF08, at its
  opening. The PS2's layer lists (0x00470A40, 8 x 0x54, +0x30 the image list, 0x8000 = checked by FF08's 0x00135190)
  flag the same images (Stage 1: 25a 265 266 30b).
- Format 39: under GAME LOGIC ARCADE the PS2's FF08 answers ready from the stage's update 7n + 1 (n counted from the
  layer lists at the scene's first FF08), and the game freezes if the PS2 has not loaded them by then.
  Run 1 on the r64 trace disc: every row (seed, position, score, enemies, bullets, types, rank) matches the arcade
  through update 1,619 (6,434 updates played). At 1,620 (tick 1,941) the arcade draws rand_n(256) twice from
  0x0C077BB0 (records 22 and 54, +0x8A): the type-10 re-aim of phase 49's "attract leftovers", free enemy slots whose
  +0x98 counters the attract demo left. The PS2 starts a game with them zeroed.
- Those leftovers are the boot loader's program copy, not the attract: run 1 and MAME runs coined at frames 200 and
  1,200 all start Stage 1 with the same 192 bytes, equal to ibara_u4's at flash 0x06CD40 + 0xB4 k + 0x98 except
  slots 0..3 (zero), and the same P2 record (the boot copy apart from its flags, inputs, lives and score); run 2,
  coined after an attract demo, has others. The turrets that switch to P2 (0x0C057430) aim at its +0x10/+0x14.
  For a PCB run: coin before the attract's first demo.
- Format 40: RNG ARCADE writes both at a game's start (the patcher reads them from the user's ibara_u4). Run 1 on
  the r65 trace disc matches through update 6,168 (8,478 played). At 6,169 (Stage 2, its update 50) the PS2 still
  waits on FF08: the port's Stage 2 layer 0 list (0x001F1230) flags 32a..33b after 27c..27e, the arcade's
  (0x0C1F4A00, `827c 827d 827e 027f .. 0285 0000`) ends before them, so format 39 counts 24 images instead of 6.
- Format 41: the arcade's counts per stage (`mame_stage_openings.lua`: the intro script's stage select, then the
  uploads and the script cursor; the select leaves Stage 1's 25a and 30b queued first): Stages 1-6 have 4, 6, 8, 7,
  10 and 6 background images (Stage 4's layers 1 and 2 share 279 and 27a, loaded once per slot), FF08 passes at
  update 29, 43, 57, 50, 71 and 43. Run 1 on the r66 trace disc: every row matches through update 9,171 (12,796
  played), apart from single-update rank blips every 7 updates in 6,356..6,685 (the arcade's upload updates; its
  row is read mid-update there, the next row agrees).
- At 9,172 (Stage 2) the PS2 spawns 20 type-2 enemies, the arcade at 9,187: the arcade's image ba was not loaded,
  its miss queued it at 9,172 and it was resident 14 updates later; the PS2 had it already. The arcade's stage batch
  is only the background layers' images (Stage 2: 65, 27c..296 and 192..1b7); its common sprites are resident from
  boot, and enemy images load on demand (one every 8 updates with the loader idle: upload 6 updates after the
  request, resident 8 later). They go into the stage columns (8..11) of the table, which the next stage's batch
  overwrites. The PS2's script requests other groups (Stage 2: FF10 8, 24, 12, 13, 2f, 0, 28) and preloads.
- Format 42 (converted replays only): `mame_textures.lua` logs the arcade's residency table each frame during the
  run's playback (no -debug, so the whole run), and `mame_to_replay.py --textures` writes the images the arcade
  queued and those that left its queue per update (op 0x84). A residency check no --gates answer matched answers
  not ready while one of its type's images is pending on the arcade. Run 1 on the r67 trace disc matches through
  update 14,453 (15,734 played; the rank blips as above).
- At 14,454 (Stage 2) the arcade removes bullets 1, 96 and 99, the PS2 two of three: 96 and 99 leave the left edge
  (99 at x = -8.02 after its move, 96 at -9.4; 96 stayed at -7.0 the update before), bullet 1 the bottom next to
  the player (y 654 + 2.66). Those are three type-2 bullets fired at update 14,422 from different places: the
  arms of the enemy in slot 73 (slots 74, 76..79, 82, 83 turn about it) match to the pixel through 14,399 and turn
  opposite ways from 14,400. Its angle (+0x86, 512 a turn, 0x80 down) is 0xBF on both; at 14,400 it switches its
  target to the second player (+0x9E = 1, the turret helper 0x0C057430 / PS2 0x00136AD0: P1's flags lack
  0x04000000). The arcade's P2 holds the boot's bytes (+0x10 0x71010009, +0x14 0x00090009, far right), so the arm
  turns down; the PS2's P2 position was zero (up-left), so it turned up. Format 40 wrote those bytes 0x10 early: the
  PS2's player records are 0x290 apart (the arcade's 0x280), so it filled P2's +0x00 / +0x04. Format 43 writes
  +0x10 / +0x14. A playback restores both players from the replay's start state, so a converted replay needs them
  there: `mame_to_replay.py --ibara-rom` reads them from the set as the patcher does. RPL_XTRACE_COMBAT takes
  -D COMBAT_ENEMY_FROM=n (skip the first n enemy slots) and -D COMBAT_RAW (five whole enemy records and the start
  of both player records). Run 1 (card R1n, r73 trace disc) matches through update 16,008 (18,541 played).
- At 16,009 the player dies and continues. The death update sets rank to 0xDFFFF0 and every frame of the continue
  screen takes the time creep (0x10), on both. The arcade accepts Start on the frame that has it pressed (score 1)
  and updates on the next; the PS2 accepts it a frame later (RPL_XTRACE_FRAMES: per frame, the countdown
  0x00338EA4 runs on through the replayed press and drops to 0 in the frame after), so it took one more step.
  Format 44 (RANK ARCADE): when the countdown has dropped to 0 since the last frame, the step that frame took is
  given back. Row 16,009 itself differs (x, score): the arcade's row is read before its continue frames. Run 1
  (card R1o) matches through 16,421; at 16,422 the PS2 fires a bullet an update early, with one more draw.
- At 16,422 (Stage 2 boss) the PS2 fires a type-6 bullet a tick before the arcade. Every boss record (slots 0-19
  and 53-57, `COMBAT_RAW` with `COMBAT_ENEMY_FROM`) matches; the bullet comes from slot 55 (kind 0x2C, at its
  x - 80), whose handler fires on even frames only: `0x0C092750` tests bit 0 of the frame counter 0x0C286298 (the
  PS2: `0x0019F72C`, `$gp-0x7014` = 0x00338CDC). The arcade's counter counts every pass of the main loop from
  boot (867 at run 1's coin-start, then tick + 867, and the 60 frames of the continue screen); a replay starts the
  PS2's at the header's frames0 and keeps it at updates (rpl.c), and a converted replay took the template's
  (10,691: odd against the arcade's). Format 45 (GAME LOGIC ARCADE): a replay counts the continue screen's frames
  as the arcade (those after the countdown's first, so not the frame that accepts the continue late: run 1's
  continue is 60 on both). `mame_record.lua` now logs the counter (a last column, `frames`), and
  `mame_to_replay.py` writes frames0 from it, or `--frames0` for an older log (run 1: 1,190, the counter after its
  first update; measured with a frame callback in MAME). The test switch RPL_XTRACE_FRAMES_FC traces the PS2's
  counter in place of the tick. Run 1 (card R1p, r91) matches through update 20,127 (22,976 played).
- At 20,128 (Stage 3) the PS2 spawns the wave after the midboss 23 updates early (the arcade's screen stays empty
  until 20,151, the same pair and the same draw). Both scripts run `0000 FF00` (spawn the midboss, kind 76, and set
  the script timer to 120: arcade 0x0C0614D0 / 0x0C26C8BA, PS2 0x001155E0 / 0x00338E44), then `0000 FF18` (wait for
  the timer to reach 0; the interpreter, PS2 0x00115620, takes one off a call). The arcade's timer ran 120 updates.
  The PS2's spawn found the midboss's textures not resident, format 38 answered ready and held the game draw-only
  for 450 frames, and the held frames called the interpreter (two trace rows a frame for the first 94, the timer one
  less a frame from the 57th): 120 became 97 before the update. Format 46 (GAME LOGIC ARCADE): a loader hold gives
  back the script's countdowns when it ends (the FF18 timer, and the wait 0x00338DFC the interpreter also counts
  down), as the hold already gives back rank. Test switch RPL_XTRACE_FRAMES_ADDR=a traces any word in the per-frame
  rows. Run 1 (card R1q, r93) matches through update 22,861 (23,976 played; rank alone differs from 22,699).
- At 22,862 (Stage 3) the PS2 makes 146 draws, the arcade 143: a type-23 burst gets two effect slots on the PS2 and
  one on the arcade, the PS2's pool having one more free slot. The pools part at 23,064 (slot 349's kind-0x16 spark
  dies an update later on the PS2), the spark having been born (23,023) at enemy slot 11's position (kind 0x31),
  which was already off: `RNG_ARCADE_POOL_TRACE` / `RNG_ARCADE_ENEMY_TRACE` against MAME frame-callback dumps show
  slot 11's speed (+0x8C) changing at 22,981, 22,985, 22,989 on the PS2 and an update later on the arcade. Kind 0x31
  re-aims when +0x98 is 0 and (frame counter + slot) & 3 is 0 (arcade 0x0C07B914: 0x0C286298 + r11, the slot); the
  port (0x001989B4) turns the record's offset into the slot with a divide by 180 and then divides the slot by 180
  again, so it adds 0. The counters themselves agree: a per-refresh log of 0x0C286298 (`tick + 867`, then + 60 for
  the continue screen and + 36 for the Stage 2-3 transition, nothing for slowdown frames) matches the PS2's FRAMES
  (24,235 at update 22,950 on both). (A first guess, counting the frames without an update in FRAMES, moved the split
  to 22,765: the arcade's main loop, 0x0C04F36A, counts its passes, and a slowdown frame is not a pass.) Format 47
  (GAME LOGIC ARCADE): the turn test adds the slot (0x001989E8) and not the second quotient (0x001989F8). Run 1 (card
  R1r, r107) matches through update 26,010 (28,129 played; rank alone differs at slowdown frames). At 26,011 the
  player continues a second time (43 arcade refreshes between 26,011 and 26,012); from there rank differs
  (0xDFFD40 on the PS2, 0xDFFD50 on the arcade) with seed and score equal.
- Pool fingerprints (`tools/pool_state.py`): the lockstep rows carry a few globals, so a split showed there late and
  far from its cause (22,862 came from an enemy that turned an update early from 22,981, found by hand through
  four trace rounds). Each update, both machines now record for six pools (players, list-B shots, enemies, bullets,
  items, effects) the live count and a sum of per-record fingerprints over the fields both hold alike: rpl.c
  `RPL_XTRACE_POOLS` (a ring of 8,192 at 0x01A00000, read by run_export.py into `run/pools.txt`) and
  `tools/mame_rows.lua` `POOLS=FILE`. The fields came from run 1's in-sync savestates against MAME dumps of the same
  ticks (every slot live on both or neither; the effect pool is 576 records on both). `pool_state.py diff` lists,
  per pool, the first update it differs and the stretches; `RPL_XTRACE_POOLS_AT=u` (or `_AT2`..`_AT4` for four
  single updates) and `POOLS_DUMP="n0 n1,..."` copy the pools whole, and `pool_state.py detail` compares those
  records field by field. A freed slot keeps its last values on the arcade and is cleared on the PS2, so fields a
  record's kind never writes differ from a slot's first reuse (enemy +0x40, +0x44, +0x50 and the velocity of kinds
  that do not use it, bullet +0x48, effect +0x34, item +0x44's low byte): the fingerprint leaves them out and
  `detail` shows them marked `~`, as does kind 0x2C's +0xC (an animation step that counts on from what the slot
  held). Run 1 (card R1r): the rows match through 26,010; in the pools, effects differ from 12,854 (sub-pixel
  positions), the player record for one update at 16,009 and 19,119 (a death and a stage change), bullets from
  25,933, items from 25,986 (the 26,011 split follows these), and list-B shots and enemies from 26,468.
- At 25,933 (Stage 3) bullet slot 1 leaves enemy 142 (kind 0x32, a turret: handler PS2 0x00186140, arcade
  0x0C0880D0) at direction 0x12 on the PS2 and 0x11 on the arcade, from the same point. Its fire index is
  ((+0x86 + 8) >> 4) & 31, and +0x86 is the aim angle that 0x00136AD0 (arcade 0x0C057430) turns 4 an update toward
  the player. No spawn sets +0x86: on the arcade the slot still held the boot copy's 0x4019 and turned up from it
  (0x4101, 0x4105, 0x4109 at 25,931..25,933), on the PS2 it turned down from 0 and had reached 0x11A. Format 48
  (RNG ARCADE): the game start also writes the enemies' +0x86 from the boot copy (patcher IBARA-GRID-06; slots 0..3
  stay 0, as for +0x98).
- Format 48 on run 1 (card R1s): bullets match through 27,388 (25,932 before) and the rows (seed, counts) through
  27,177. The items' pool differs from 26,018 only in +0x40, a draw depth set at spawn from rank (0x001302D8:
  rank >> 5 + 0xFFF70000): after the second continue the PS2's rank runs 0x10 below the arcade's until the death at
  26,661 resets it (one creep step more around the continue; not yet looked at).
- At 27,178 (Stage 3 boss) the PS2 spawns the boss (46 records) 241 updates before the arcade. The script there is
  `0000 FF16` (boss textures), the port's `0000 FF2A 0005`, `0000 FF04 00F0` (wait 240), `0000 FF0F` (music). FF16
  at 27,177 starts a format-38 loader hold of 77 frames; the loaders' own calls of the interpreter (0x0013C0A4 and
  others) run its main script in held frames, so FF2A and then FF04 ran there, and the hold's end gave back the wait
  it began with (format 46: 0), so FF0F and the boss came in the next update. A per-frame trace (RPL_XTRACE_FRAMES with
  `_ADDR` the wait, 0x00338DFC) shows the wait at 240 in the last held frame and 0 after. Format 49 (GAME LOGIC
  ARCADE): while rpl_may_update holds for the loaders, the interpreter's main part (0x001157F0) returns at once, so
  no command or countdown runs in a held frame and FF2A and FF04 run in the next update, as the arcade's FF04. (Holds
  that a script command's own gate begins still run the script: their end is that command's check.) That put FF04 at
  27,178 on both, but the boss still came at 27,391 against the arcade's 27,420: the loader routine 0x0013BFA0 that
  calls the main script a second time an update in a stage's opening (format 29 keeps that pass, which the port's
  opening needs) runs on while the boss's images load, and the wait ran down twice an update for 28 updates. Format 49
  also limits that second pass to a stage's first 512 updates. Run 1 (card R1t) matches through update 29,426 of
  29,927 (seed; enemies through 29,860), the Stage 3 boss fight included.
- Arcade tools learnt on the way: a MAME save state does not resume on this build (`-state` or `machine:load`),
  `-debug` with watchpoints is too slow to reach Stage 2, and `install_write_tap` needs `-nodrc` and ranges
  aligned to the 64-bit bus; reading the code (`research/tools/arc_disasm.py`) found the fire test first.
- Run 2 (all six stages and the ending, 83,611 frames): plays back to frame 9,657 (Stage 2) on this MAME; at 9,658
  the player's game skipped a refresh this one did not (an update that only just fit). The .inp's frame times are
  regular. `research/phase56/mame_follow.lua` sets the main loop's refresh wait (0x0C04A0A4) from the log, but it
  needs -debug, and -debug alone moves run 2's attract by a refresh at frame 2,020 (the attract does not use that
  wait): not usable yet.
- Next: from a checked run, the per-update inputs (with presses between updates, as TAPS), the arcade's loader
  answers per update, its state at each stage entry, and its per-update rows; a converter to a PS2 REPLAY.DAT in a
  memory card image; a test playback that starts the PS2 from the arcade's Stage 1 state and follows the arcade's
  loader answers.
