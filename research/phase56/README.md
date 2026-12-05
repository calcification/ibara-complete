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
  block's repeat word follows 0x0010DDF0 (press, +17, every 5 refreshes; N1: all 86,174 updates). Bomb and button 3's
  pad bits (0x40, 0x80) are not yet checked against the PS2's CONFIG table.
- Next: from a checked run, the per-update inputs (with presses between updates, as TAPS), the arcade's loader
  answers per update, its state at each stage entry, and its per-update rows; a converter to a PS2 REPLAY.DAT in a
  memory card image; a test playback that starts the PS2 from the arcade's Stage 1 state and follows the arcade's
  loader answers.
