# Noir vs Black Label: PS2 replays made from MAME runs

Release criterion 5 (STATUS.md): Noir with ARCADE settings matches MAME's Black Label. The method is phase 56's
(research/phase56/HANDOFF.md, "The method in one paragraph"): the player records a Black Label run in MAME, it is
converted into a PS2 Noir replay, the PS2 plays it, and the first update where anything differs is the split. Each
split is found in both machines' code, fixed in the PS2 hooks under a Noir arcade option with a new replay format,
and the run is replayed until it plays to its end. This folder is that workflow's Black Label side.

## Recording a run (the player)

MAME 0.289 (as for the Ibara runs), the Black Label set **`ibarablk`** (2006/02/06. MASTER VER., the one the Noir
build reads; not the `ibarablka` clone), `-nodrc`, and empty nvram and cfg folders:

```sh
mkdir nv_empty cfg_empty   # new, empty folders for every run
mame ibarablk -nodrc -nvram_directory nv_empty -cfg_directory cfg_empty \
     -autoboot_script mame_record_bl.lua -record blk_run1.inp
```

Insert a coin, press Start on player 1, pick a ship and type, play. Quit with Esc when done. Send:

- `ibarablk_run_<date>_<time>.txt` (MAME's working folder; `IBARA_REC=path` chooses another name), and
- `blk_run1.inp` (MAME's `inp` folder).

The log has one line per frame: the stage byte, the gameplay tick, the seed, both scores, the rank, each player's
input bytes, the raw ports, the frame counter, the select screen's flag and each player's fighter (ship * 4 + type).
It writes nothing into the game. Player 1 only for now (the converter's template is a player 1 replay).

## Checking a run (here)

```sh
S=scratch
# 1. the .inp replays the log exactly (run 0: all 9,000 and 20,000 frames match)
IBARA_REC=play.txt cv1k ibarablk -rompath DIR_WITH_ibarablk.zip -nodrc -nvram_directory EMPTY -cfg_directory EMPTY \
  -noreadconfig -input_directory INPDIR -playback blk_run1.inp -exit_after_playback -autoboot_delay 0 \
  -autoboot_script tools/mame_record_bl.lua      # then diff the two logs, '#' lines aside
# 2. run -> comparison, as phase 56 (the log's '# set ibarablk' line selects Noir)
WORK=$PCSX2_WORK python3 research/phase56/run_pipeline.py $S/p1 --run RUN.txt --inp blk_run1.inp \
  --mame cv1k --ibara-rom ibara.zip --bl-rom ibarablk.zip --iso "Ibara (Japan).iso" \
  --template NOIR_TEMPLATE.card --nodrc --empty-nvram [--updates N] --limit 900
```

MAME reads the user's `ibarablk.zip` as it is (its files inside an `ibarablk/` folder): give its folder as `--bl-rom`'s
parent (`-rompath`). `--updates N` stops the replay at the run's last Stage update when the log goes on past a game
over into the attract demo (the rows then restart at tick 0).

What changed for Black Label:

| Tool | Black Label |
| --- | --- |
| `tools/mame_record_bl.lua` | The recorder: tools/mame_record.lua's columns from Black Label's RAM, plus `select fighter1 fighter2` |
| `tools/mame_rows.lua` | Set-aware: on `ibarablk` the rows and pools come from Black Label's addresses (table below); no `# residue` line |
| `tools/mame_to_replay.py` | A `# set ibarablk` log makes a Noir replay: the template must be a player 1 Noir replay; the header's fighter is the run's; GAME SETTING bits 4 (SLOWDOWN ARCADE) only; a replay longer than the template's file grows it on the card (free clusters added to its FAT chain) |
| `research/phase56/run_pipeline.py` | Noir from the log's set line: MAME on `ibarablk`, rows and pools only (no gate or texture log yet), N0 savestates |
| `research/noir/drive_test.lua` | A scripted Black Label game under the recorder (coin, start, select, sweeps with shot held, bombs), for testing without a player |

### Black Label addresses (checked in MAME 0.289)

From the routine matcher's RAM map (research/phase11/out/ibara_vs_ibarablk_ram_map.csv), then checked by watching
them in a scripted game:

| What | ibara | ibarablk | Check |
| --- | --- | --- | --- |
| seed | 0x0C1F6178 | 0x0C207578 | changes per draw; 0 until Stage 1 (the boot draws nothing) |
| stage byte | 0x0C392B08 | 0x0C3C4170 | 1 on the select screen, 2..7 Stages 1-6, 0 after the game over |
| gameplay tick | 0x0C21F880 | 0x0C2380B0 | +1 per update from the select screen on |
| rank | 0x0C27DFF8 | 0x0C297A3C | stored inverted (0xFFFFFF at the start), falls in play |
| frame counter | 0x0C286298 | 0x0C2B039C | +1 per main-loop pass |
| select screen flag | | 0x0C3C86AC | nonzero while the select screen is open (tools/mame_replay.lua) |
| player 1 record | 0x0C283794 (0x280) | 0x0C29D1D8 (0x2A0) | P2 at +0x2A0 |
| fighter | | +0x04 | ship * 4 + type: 0 / 5 / 2 for the three picks tried |
| position x, y | +0x10, +0x14 | +0x10, +0x14 | history at +0x22C.. and +0x23C.. as on ibara |
| input bytes | +0x24C | +0x24C | held / pressed / held on / released follow the stick and buttons |
| lives | +0x26C | +0x25A | 2, 1, 0 over run 0's deaths |
| score | +0x270 | +0x290 | |
| enemies, bullets | 0x0C26CD40, 0x0C27E0FC | 0x0C286578, 0x0C297B40 | strides 0xB4, 0x54 as on ibara |
| shots B / C, items, effects | 0x0C21F8A0, 0x0C217A04, 0x0C38C064, 0x0C275E1C | 0x0C2380D0, 0x0C229004, 0x0C3BC7CC, 0x0C28F65C | base by the map; the strides and fields are assumed as on ibara (not yet checked field by field) |
| stage script, clock, camera | 0x0C2859A0, 0x0C283CA4, 0x0C3929E0 | 0x0C2ABAA4, 0x0C29D728, 0x0C3C4048 | by the map |

The players pool fingerprint is not comparable yet: the PS2 side fingerprints its own offsets (rpl.c pool_fields),
and Black Label's record moved several fields (lives, score). Read the row columns first.

## Run 0 (scripted, 2026-12-08): the first Noir splits

`drive_test.lua`, default ship (0, type A), `-nodrc`, empty folders: 20,000 frames, Stage 1 from frame 2292 (tick
731) to a game over at frame 11,332 (6,426 updates, score 276,000, no slowdown holds in Stage 1). The `.inp` replays
the log in every column of every frame. Converted with the Noir template below (`--updates 6426`), the PS2 played
2,470 updates before its own game over (the games part at once). First differences (compare.txt):

| Column | First update | What it is (first look) |
| --- | ---: | --- |
| y | 1 | The PS2's ship starts at y 480, the arcade's at 469: the start position (Arcade: `--arcade-start`'s p1start, format 54) |
| seed | 2 | The PS2 draws once an update; Black Label here once every two updates (b3bb1cd6 at 1 and 2, 865fa644 at 3 and 4) |
| scroll | 32 | The stage script / background timing |
| enemies, types | 36 | The first spawn (Arcade: the loader and stage script rules of formats 38-41, 49) |
| x | 129 | Follows from the above |
| score | 330 | |
| bullets | 500 | |
| rank | 683 | |

Run 0 is a test of the tools, not the reference: the work starts on the player's first recorded run.

## The PS2 side

- **Template.** A player 1 Noir replay recorded on the current build in PCSX2 (Noir > GAME START, the select
  screen's first ship and type, no input until the game over, saved at the prompt; 1,815 updates, format 61). It
  replays to a matching end with tools/replay_check.py. Its fighter is 0 (ship 0, type A): a run with another ship
  needs a template made with that ship (`--players-from`), as the converter warns. Making one takes about 6 minutes
  in PCSX2 (formatted card: the PS2 BIOS browser formats PCSX2's new blank card; the game does not).
- **No Noir arcade logic yet.** RNG / GAME LOGIC / RANK ARCADE (rng_arcade.c, rank_arcade.c) are Arcade-only
  (`!kuro_on`), and their start residue is read from the ibara set. Some of it (game_start.c's residue calls) is
  gated only by the GAME LOGIC bit, so a Noir replay must not set it: converted Noir replays carry SLOWDOWN ARCADE
  only (GAME SETTING 4) until Noir gets its own arcade rules, under their own option bit and formats.
- **Code space.** The KURO image is 124,772 of 126,976 bytes (98%, build_ee_hooks.py's warning on this build): Noir
  fixes will need room (the Arcade fixes' trampolines are the model; the patcher's run limit is 28 KB).
- **Formats.** This branch numbers its formats 1001, 1002, ... (research/phase56/HANDOFF.md, "Two sessions in
  tandem") and renumbers them when merged.

## Next

1. The player's first Black Label run (above). Check it replays here (step 1), then run the pipeline.
2. Splits in order. From run 0, the first ones will likely be: the start state (position, then the rest of the player
   and pod records Black Label's select screen leaves), the seed's cadence, the stage script and loader timing (a
   Black Label `mame_gates.lua` / `mame_textures.lua` and the residency table's address), the start residue from
   `ibarablk_u4` (the Arcade fixes' boot copy, read from the Black Label program).
3. Each Arcade fix (formats 13-61) has a likely Noir twin: the port code is the same engine. Read research/phase56
   STATUS.md's "Kinds of split" first; many Noir splits will be an Arcade fix extended to Noir with Black Label's
   addresses and residue.
