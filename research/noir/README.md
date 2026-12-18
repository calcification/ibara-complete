# Noir vs Black Label: PS2 replays made from MAME runs

Release criterion 5 (STATUS.md): Noir with ARCADE settings matches MAME's Black Label. The method is phase 56's
(research/phase56/HANDOFF.md, "The method in one paragraph"): the player records a Black Label run in MAME, it is
converted into a PS2 Noir replay, the PS2 plays it, and the first update where anything differs is the split. Each
split is found in both machines' code, fixed in the PS2 hooks under a Noir arcade option with a new replay format,
and the run is replayed until it plays to its end. This folder is that workflow's Black Label side.

## Recording a run (the player)

MAME 0.289 (as for the Ibara runs), the Black Label set **`ibarablk`** (2006/02/06. MASTER VER., the one the Noir
build reads; not the `ibarablka` clone), the default DIP switches, `-nodrc`, new empty nvram and cfg folders for every
run, and this branch's `tools/mame_record_bl.lua` (its log starts `# ibarablk mame_record v2`; an older copy logs too
little). Name both files after the run, here test 3:

```sh
mkdir nv_t3 cfg_t3   # new, empty folders for every run
IBARA_REC=blk_t3.txt mame ibarablk -nodrc -nvram_directory nv_t3 -cfg_directory cfg_t3 \
     -autoboot_script mame_record_bl.lua -record blk_t3.inp
```

Insert a coin, press Start on **player 1**, pick a ship and type, play. Continues are fine (they convert and match).
Quit with Esc when done, ideally before the attract demo after a game over. Send `blk_t3.txt` (MAME's working folder)
and `blk_t3.inp` (MAME's `inp` folder). Do not use savestates, soft reset (F3), cheats or MAME's pause during a
recording; changing the speed (throttle, frameskip) is harmless.

Player 1 alone only: a Black Label run on player 2's side, or two players, does not convert yet (the converter and the
MAME lockstep take side 1). A 2P recording is still worth keeping for when they do.

The log has one line per frame: the stage byte, the gameplay tick, the seed, both scores, the rank, each player's
input words, the raw ports, the frame counter, the select screen's flag and each player's fighter (ship * 4 + type).
It writes nothing into the game.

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

### MAME build: the 0.289 release, not a later checkout

Build MAME at the tag `mame0289` as research/phase56/README.md gives it (SOURCES lists every `src/mame/cave/cv1k*.cpp`;
`REGENIE=1` when switching versions). Later development checkouts time the CV1000 screen at 60.018 Hz instead of
60.024 Hz, and a user's `.inp` then stops after one frame. With the 0.289 build, run 1
(`ibarablk_run_20261208_154549`, 81,942 frames, all six stages, spread D) replays its log exactly.

**The differences guide:** [DIFFERENCES.md](DIFFERENCES.md), what Black Label does that Noir does not, in sync order.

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
- **Code space.** The baked block at 0x01F00000 (124 KB) was 98% full. The image now has a low-RAM part: a hook's
  `overlay_sources` (build_ee_hooks.py) are linked to run at 0x000C0000-0x000FFFFF (the first PNACH builds' cave,
  256 KB, no game code addresses it), carried in the executable as a segment at 0x01800000 (free at boot), and copied
  down by ps2/hooks/boot_ovl.S, now the executable's entry point, which flushes the caches and jumps to the game's
  entry 0x00100008. A segment loaded at 0x000C0000 directly kills PCSX2 v1.7.4000 during LoadExecPS2, hence the copy.
  The Noir-only files moved there (bl_select_data, bl_select, bl_tex, bl_rankbar, bl_boss_roses, bl_enemy: 53,888
  bytes); the baked block is 71,124 bytes (56%), and about 208 KB is free in the low part. **Put new Noir code in
  `overlay_sources`.** Checked: a Noir replay and an Arcade replay recorded on the build before the move play to a
  matching end on the new one; the test run splits at the same update; at the end of both playbacks every word of the
  low part's code and tables is intact (only its variables changed); the patches reproduce the ROM-filled builds byte
  for byte; make_patch.py lays out the image as the executable carries it (a literal run crosses from the baked block
  into the low part). Not yet checked: real hardware (OPL / MemCard PRO loaders keep code in low RAM, normally below
  0x000A0000), and Stages 2-6 with the low part in place.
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

## PS2 Noir replays in MAME's ibarablk, in lockstep (2026-12-11)

`tools/arcade_sync.lua` and `research/phase53/arcade_gate_match.lua` now also run under `ibarablk` (chosen by the set;
the ibara behaviour is unchanged): Black Label's addresses, its select screen (the replay's fighter), its four buttons
and Start bit 0x100, the residency stub at 0x0C069510, and two loader rules a live Noir recording needs, both on by
default under ibarablk: `FF08_MATCH` (the arcade's stage-opening FF08 is held until the update the PS2's FF08 passed,
after its disc wait FF27) and `BOSS_WAIT` (the PS2 spawns a boss after 100 not-ready residency answers; Black Label
waits for its own). `START_ROWS=zero` is a live Noir recording's start (no boot residue in Noir). From a checkout's root:

    python3 tools/replay_inputs.py CARD OUT_DIR    # inputs.txt, with "G" lines for the continue screens
    START_ROWS=zero GATE_MATCH=gates.tsv REPLAY=inputs.txt OUT=arcade.txt CLEAR_P2=1 CLEAR_FREE=1 MATCH_TICK=1 \
      mame ibarablk -rompath ROMS -nodrc -nothrottle -video none -sound none -skip_gameinfo -noreadconfig \
      -cfg_directory FRESH_CFG -nvram_directory FRESH_NVRAM -nonvram_save -autoboot_delay 0 \
      -autoboot_script research/phase53/arcade_gate_match.lua
    python3 tools/arcade_sync.py ps2.txt arcade.txt

A replay made from a Black Label run uses that run's rows instead (`START_ROWS=arc_rows.txt`, tools/mame_rows.lua).

- **Run 1** (the BL run converted to a Noir replay): every row matches the PS2's trace for all 74,178 updates except
  the ten continues' own rows (the machines sample either side of the press, as Arcade run 10).
- **The user's live Noir recording** (75,381 updates, ship 1 type D, eight continues): every row matches through
  update 22,269 (Stage 3; the continue at 21,145 included). In update 22,269 (row 22,270, the first that differs) the shot kills part slot 8 (subtype 9) of the
  type-48 enemy; Black Label erases all 12 enemy bullets (8 at once, the other 4 the next update) and sets 0x02008000
  on part slot 5; the PS2 keeps them (the earlier kill of the subtype-4 part at 22,057 erased its bullets on both).
  The seed parts at 22,276.
- **Format 1020** fixes that split: every type-48 part kill now arms the cancel (`bl_enemy.c` `{4, 48, ANY, NOW}`). With
  it the PS2 leaves the 1019 recording at 22,270 (as intended) and MAME follows the PS2's playback to 23,283, where the
  1019 recording's loader answers (from the old game) no longer fit the new one: a new recording on 1020 is needed to
  look further (`GATE_NEAR` in arcade_gate_match.lua is a heuristic stand-in). Run 1 still matches on every row column.
- **t3, a player-2 run** (78,928 updates, PCSX2-made basis): plays to a matching end on every row column from format
  1021, which brings BL's player 2 (the ship as picked, its hit box at x - 2.0 in BL's second box list 0x0C175F84),
  the pods' 3-update hold after a weapon change (0C075B9A sets +0x272), the shot cooldown of 6 at a respawn
  (0C06D202) and the ending's roses (BL's rose 0C07BA40 stops homing once 0x0C238020 is set; on the PS2 they gathered
  at the ship). The converter takes side 2 (P2's inputs and Start, the absolute ship word in the start state).
- **t4, two-player co-op** (19,504 updates to game over, P1 fighter 6, P2 11, both from the start): plays to a
  matching end on every row column from format 1022 (merged as 1023). The user's log came from the v1 recorder and
  was logged again from its .inp (`-nodrc`, empty NVRAM); MAME's playback leaves the live log at frame 21,748 (a lag
  frame the live session had), so every compare follows the playback. The splits, in order:
  - update 67: BL's held-frame and slow-down counters are per player (+0x270 / +0x271); the PS2 shared one
    (0x00338F4C / 0x00338F50), so player 2 not holding shot kept player 1 from auto-firing. `bl_player.c` swaps a
    side's pair in around the player update (`noir_held_move`) and the respawn clears the spawning side's.
  - update 532: the attract demo left enemy +0x3E (the per-flash damage cap) at 1 in 45 slots; the replay header's
    residue now carries the 192 enemies' +0x3E (`mame_rows.lua`, `rng_arcade.c`).
  - update 2520: BL's weapon stock is one array for both players (0C22E028); an item for a weapon either live player
    owns pays as owned (10,000 and the harder rank step). `noir_stock_sync`, `noir_stock_owned`.
  - update 4527: a death drops weapons only while the other player is out (BL 0C075C00 tests the other's +0);
    `noir_drop_flags` gives the drop loop an all-zero flag set then.
  - update 8421: player 1 continued while player 2 played, with no continue screen; the converter keeps that Start
    where the side's score drops (BL's continue sets it to the continue count) and gives the PS2 the press in that
    side's input words (0x0012C5C8 reads +0x24E bit 0x200). The Arcade line's `--players` log does the same from
    the records for an ibara run.
  - the log ran on into the attract demo after game over; the converter now ends the play at the first scene 0/1.
- **Slowdown:** stock MAME 0.289 shows almost no Black Label slowdown (-nodrc or -drc), so it cannot be the reference;
  the user's live card (SLOWDOWN ARCADE on) held 0.2-0.6% of each stage's updates, the stage-opening disc waits aside.
- **Live card 2** (`BISLPM-66301RN2612140359`, a live Noir game recorded on format 1024, 32,617 updates, 4,299,620
  points), played on the PS2 and fed to MAME's ibarablk in lockstep. Black Label's game ends at update 15,758 (its
  third death with no lives left). The PS2's game ran on because its first extend came at 1,000,000. The splits, in
  order (format 1025):
  - update 5541 (score, the Stage 1 boss-clear rose): BL's bomb wipe of the XTC count runs per bomb object. The
    bomb press (0C073650) sets +0x286, and each bomb's 16-frame object (0C07B590) clears the quarters on its 16th
    frame while the flag is set; the XTC timer's expiry (0C071510) clears both. Two bombs 15 frames apart (ticks
    6092 and 6107) left BL's count wiped, but the PS2 reset its one countdown at the second bomb, so its rose paid
    43 XTC units more (255 against 212). `xtc.c` keeps four bomb countdowns per side.
  - extends: BL's p1start sets +0x294 to 10,000,000, and every later extend adds 10,000,000 (0C0739E0). The PS2's
    player set-up (0x0012D8B8) read the EXTEND word ($gp-28296) before the patched loader had answered 10M, so live
    Noir games took their first extend at 1,000,000 (this card: two lives at 976,220 points, then next 11,000,000).
    KURO now stores 10M in the set-up and adds 10M in the extend check (`build_ee_hooks.py`, 0x0012D8B8 /
    0x0012D8BC / 0x0013ABF4).
  - update 9740 (bullets, 4 updates): the bullet that hit the player was removed at once on the PS2 and 4 updates
    later on BL. Both deaths fall on update 9764, and the count heals by 9744. Not changed.
  - update 11694 (seed): a pair of shots fired 4 ticks late. The Stage 2 mid-boss (type 33, slot 26) left with HP 1;
    its handler explodes and frees it and sets the cancel counter 0C2B07FC to 16 in that frame (0C0838E6, stage byte
    3, subtype 0), so BL's emitters fire again at tick 12309. The free zeroes the record's HP, so the PS2's scan set
    `bc_left` from the FREE rule and armed it again from the HP-kill rule a frame later. The cancel then ran a
    frame long, and the next pair (emitter 0C0BB7B0 from 0C083594, every 4 ticks) came 4 ticks late. A FREE part
    freed in the frame now skips the HP rule. With that, score, enemies, types, y and scroll match to BL's game over.
  - medals: the death drops of the deaths at 9764 and 13503 match. The seed, enemies, enemy types, score and rank all
    stay equal on both sides through each drop and afterwards, and a different item would show in them as soon as
    it was picked up.
  - Lockstep tools: `BL_BCLOG=<tick>` (`bl_enemy.c`, test builds) logs `bc_left` per tick at 0x01FD0000;
    `RPL_TEST_ALSO_FORMAT=1024u` (`rpl.c`, test builds) plays the 1024 card under the 1025 rules and gives it BL's
    first extend. MAME's debugger, driven from the autoboot Lua (`manager.machine.debugger:command`, `-debug
    -debugger none`, numbers in hex), found the emitter and the counter's writer.
- **Live card 3** (`BISLPM-66301RN2612172222`, a live Noir game on format 1028, fighter 7, 84,048 updates, to Stage 6,
  1,121,569 points). The splits, in order (format 1029):
  - update 3 (y): the first spawn's speed. BL's game start (0C06A7B4) sets the ship word to 0 and its spawn reads
    the speed table by the word, so every game starts at 2.75; the select changes only the word, and the picked
    ship's speed comes with the next respawn. The PS2's set-up read the table by the CONFIG pick (2.5 for fighter
    7). `bl_player.c` `noir_first_speed` at the spawn's speed load (0x0012D674) takes 0x2C000 while the spawn count
    +0x27C is 0. A replay restores its recorded player record, so a 1028 card keeps its old speed: the lockstep
    tool writes the card's start speed into BL (`speed0`).
  - update 2177 (pod shots): the pods' round-robin target cursor (PS2 0x00338B98, BL 0x0C17F75E) is session
    residue; the replay carries it (header +1408) and the lockstep tool now writes it into BL (`cursor0`).
  - update 23,408 (items; score and rank from the pickup at 25,622): BL's explosion routine 0C094740 (arcade
    0C083E80) drops its third kind-2 item (0C07DE60, at x - 16) only for a part with a parent (0C0A8BF0 >= 0). The
    PS2's copy took the spawn only when the parent search failed (0x0018263C `bltz`; the other 48 parent searches
    skip their spawn on a failure). KURO makes it `bgez`.
  - update 25,748 (enemies): a test artefact. Played under the 1029 rules, the PS2 follows BL from the pickup at
    25,620 on, and the card's recorded loader answers (recorded on the old timeline) no longer line up ("gates
    unmatched 8"): the type-44 pair spawner (BL 0C098680, PS2 0x001867B0) found type 50's textures ready two updates
    early. The card's own 1028 playback spawned the pair on BL's update. A 1028 card cannot be checked past here.
  - Finding a write in BL: `wpset`/`bpset` set at load time from the autoboot Lua and the debugger's `consolelog`
    read in a frame notifier (printf output goes there, not to stdout). BL's item pool is at 0x0C3BC7CC (0x60
    bytes); a `install_write_tap` saw no game writes.

## Other settings: Noir's CONFIG as Black Label's test menu (2026-12-14, format 1026)

Black Label sets its rules in the test menu (DIP SWITCH SETTING, kept in the EEPROM), not on DIP switches. The boot
unpacks them; MAME watchpoints on run 1 found every reader:

| Setting | BL RAM | Values | Read by | Noir (ps2/hooks/options.c) |
| --- | --- | --- | --- | --- |
| difficulty | 0x0C234C04 | 0 SUPER EASY .. 3 NORMAL (factory) .. 7 UNBELIEVABLE | the fire timer 0C0BC1D4, the stage-6 rose bursts 0C0A2A94 / 0C0A300C / 0C0A31D8 and their spawn 0C0AE5EC, the stage-4 and stage-5 boss attacks 0C09D1F6 / 0C0B614C: rank - stage * ((k << 18) + 0x40000) | DIFFICULTY (Arcade's DIFFICULTY 1 names and byte); bl_enemy.c bl_bias |
| extend | 0x0C234BA8 | 0 none, 1-9 every n x 10M (factory 1), 10-18 once at (n - 9) x 10M | the boot's 0C065A30 only, into the first extend 0x0C3C4150 and interval 0x0C2B181C | EXTEND (NOT EXTEND / EVERY / ONLY) and EXTEND SCORE; the code in Arcade's EXTEND byte; bl_enemy.c noir_extend_load / noir_setup_extend |
| players | 0x0C239483 | ships - 1, 0-5 (factory 2) | the game start (0C06D0C6, 0C06DFCC, 0C06CAF6) | PLAYER STOCK (same numbers as Arcade's) |
| continue | 0x0C3CA6F8 | 0 DISABLE, n TIMES, 10 FREE PLAY (factory) | the continue checks (0C06D98E, 0C06DC18, 0C06DF08, 0C06DDE2, 0C070084) against the player's credit count +0x28A (1 at the start, +1 a continue, held at 10) | CONTINUE ON (free play) / OFF; counted continues not done |

Black Label has no DIFFICULTY 2 or BOMB STOCK setting: Noir plays them as 3 and 1, the values the converted runs had.

**Checking a setting.** `research/noir/bl_settings.lua` applies settings to a MAME playback (it writes the RAM above
every frame, then runs another script), and `run_pipeline.py --bl-settings d,e,p,c` uses it for every MAME pass and
puts the same settings in the replay's header (`mame_to_replay.py --bl-settings`). The run log itself comes from a
playback under the same settings (`BL_SETTINGS=... BL_SCRIPT=tools/mame_record_bl.lua IBARA_REC=run.txt`). Run 1's
inputs under other settings lose the first game in Stage 1, after which the attract demo and later games restart the
row keys: compare the first game's rows only (`--updates` to its game over, and the arcade rows cut where the update
numbers restart).

| Settings (difficulty, extend, players, continue) | First game | Result |
| --- | --- | --- |
| 3, 1, 2, 1 (factory: run 1 itself) | updates 1-19,999 checked | every row matches |
| 5 VERY HARD, 12 (30M ONLY), 4 (5 ships), 1 | 5,918 updates, deaths to the game over | every row matches |
| 0 SUPER EASY, 3 (every 30M), 5 (6 ships), 1 | 7,271 updates, to the game over | every row matches |
| control: the 5 / 12 / 4 run with a NORMAL header | | splits at update 386 (seed, bullets) |

No run reached an extend under these settings (Stage 1 scores stay below 1,000,000), so the extend codes are checked
against BL's tables (read from MAME's RAM), not yet in play.
