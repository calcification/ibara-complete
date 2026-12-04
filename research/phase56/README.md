# Phase 56: PS2 replays made from arcade runs

The stage comparisons so far play a PS2 recording on the PS2 and feed its inputs to MAME. Each fix to the PS2 changes
its game, so an older recording no longer fits: the playback goes another way and usually dies (N1 under formats 32
and 33 ends at Stage 3 update 1836 and Stage 4 update 4013). Here the reference run comes from MAME instead: a player
records a run in MAME, the run is checked and measured here, and a PS2 replay is made from it. A fix then moves the
first split later in the same run.

## Recording a run (the player)

MAME 0.289 (the release; the CPU options at their defaults: the SH-4 recompiler on), the original Ibara set
(`ibara`, ver 2005/03/22 MASTER VER., '06.3.7), fresh settings: an empty nvram and cfg folder, the default DIP switches.

```sh
mame ibara -nvram_directory nv_fresh -cfg_directory cfg_fresh -autoboot_script mame_record.lua -record run1.inp
```

Insert a coin, start, play. Quit with Esc when done; `ibara_run_<date>_<time>.txt` is then in MAME's working folder
(`IBARA_REC=path` chooses another name). Send the log and the `.inp`. The log has one line per frame: the scene, the
gameplay tick, the seed, both scores, the rank, each player's input bytes as the game computed them (+0x24C..+0x24F:
held, pressed, held on, released) and the raw ports; its header has MAME's version and every port's first value (the
DIP switches). The script writes nothing into the game.

## Checking a run (here)

```sh
IBARA_LOG=run.txt OUT=check.txt mame ibara -nvram_directory EMPTY -cfg_directory EMPTY -noreadconfig \
  -autoboot_delay 0 -autoboot_script tools/mame_playlog.lua
```

feeds the logged ports frame by frame and checks every frame's scene, tick, seed, scores and rank. The recompiler
must be on, as when recorded: a log made with it replays exactly with it (a 6,677-frame test log, coin to Stage 1
update 3,895: every frame) and differs from the second frame on without it (`-nodrc` runs other timing). Per-update
comparisons (arcade_sync.lua's feed, one update's inputs at a time) do not depend on that timing.

## Status

- `tools/mame_record.lua`, `tools/mame_playlog.lua`: done (test above).
- Next: from a checked run, the per-update inputs (with presses between updates, as TAPS), the arcade's loader
  answers per update, its state at each stage entry, and its per-update rows; a converter to a PS2 REPLAY.DAT in a
  memory card image; a test playback that starts the PS2 from the arcade's Stage 1 state and follows the arcade's
  loader answers.
