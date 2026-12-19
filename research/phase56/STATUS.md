
## Update 29,427: the Stage 3 boss's parts (format 50)

The split at 29,427 was in the effect pool: the PS2 made 765 draws, the arcade 486. The effect dumps of both
machines (`pool_state.py`, the age byte at +0x30) show the same new effects except 54 burst effects (slots 374..443)
and three type-4 explosions at (242, 500) that only the PS2 made. Four enemies died in that update on both machines:
the boss core (slot 30) and its parts 38..41; parts 39..41 are types 0x14..0x16. The death routine 0x0016DB00
(arcade 0x0C092A70, a 38-case switch on +8) explodes types 0x13..0x16 at enemy 0's position, size 4. The arcade's
case 0x0C092DD0 takes the enemy index from r6, which nothing in it sets; from the kind dispatch (0x0C0A0836) r6 holds
the handler's own address, so it reads its position from 0x8298A424 and the screen test of 0x0C0AB240 drops it.
Format 50: with GAME LOGIC ARCADE the jal at 0x0016DE64 is a nop. A MAME run logging r6 at that case over all of run 1
(`r6.lua`, a read tap on its literal 0x0C092EA8) checks that no arcade call there passes the screen test.

Result: run 1 at format 50 plays all 29,927 updates with no divergence (58 checks). The seed, scene, tick, y,
enemies, bullets, types and scroll match the arcade at every update, and the final score is the same (203,593).
What is left is known and does not feed back: the player row at 16,009, 19,119 and 26,011 (one update each), the
rank blips at slowdown frames (743 updates), the item +0x40 from 26,018 to 26,960 (rank 0x10 lower after the second
continue) and the effects' sub-pixel positions from 12,854 to 18,076. replay_check still counts the card as
unmatched only for its 634 loader gates past frame 7708, where the arcade's gate log ends.

## Run 3 and recording with the recompiler

Run 3 (91,597 frames, to the ending) was played on the player 2 side; mame_to_replay.py makes player 1 replays only
(the template card's start state is a player 1 recording), so its PS2 replay ran without inputs and split at the
first checkpoint. Its playback leaves the recording on every machine tried: this MAME from the log's ports at frame
26,364 and from the .inp at 30,233, the recording machine's own MAME (Homebrew 0.289, macOS) from the log at 30,370.
Each split is a refresh one machine drops and the other does not (an update that only just fits), so the SH-3
recompiler's timing is not repeatable from run to run. With -nodrc the boot already differs at frame 1: a -nodrc
recording would need -nodrc playback. The interpreter runs at about 3x real time here without taps. Next: record a
short player 1 run with -nodrc and check that both machines play it back to the end.

## Rank 0x10 after run 1's second continue (not fixed)

The arcade's time creep (one step a main-loop pass) comes at the end of a pass: at a slowdown the update's frame
takes no step and the next frame (no pass, `frames` unchanged in run 3's log) takes it. Run 1's death at update
26,011 was such a long pass: its frame shows the reset (0xE00000) and the next frame its step (0xDFFFF0), so the
continue screen ran 41 passes in the 42 frames before the accepting one. The PS2 (RPL_XTRACE_FRAMES=26010) steps in
the death's frame and once in each of the 42 recorded frames: one step (0x10) more, kept until the death at 26,661
resets rank. Run 3's 25 deaths all fit in their frame (0xDFFFF0 in the death's frame). A replay carries the recorded
rank, so only RANK ARCADE's live rank (and RPL_TEST_FREE_RANK) sees this; it is one frame of creep and would need
RANK ARCADE to know which updates the arcade ran long. Left as it is. Closed (2026-12-09): the user does not need exact live rank.

## Effects from update 12,854: the six-piece burst's angles (format 51)

The first effect to differ is slot 204 at update 12,854 (tick 13,175): the same speed on both machines, aimed at
-5 (of 512) on the PS2 and -9 on the arcade. The test-only allocation trace (RNG_ARCADE_TRACE, now recording the
callers above the allocator) names its caller: 0x0019F50C, an enemy's six-piece burst (0x0019F454, arcade
0x0C0900E0, when its counter +0x99 reaches 8). Piece i flies at table[i] + rand_n(15) - 8 with speed
rand_n(0x8000) + 0x10000. Both tables hold two angles (448, 64), so pieces 2..5 read past them: the arcade
(halfwords at 0x0C1C2B42 + 4i) reads its constant data, 4, 0, 0, -4 (nothing else in the program refers to it); the
port (words at $gp-29968 + 4i) reads small-data variables, in run 1 0x002D005A, 0, 0x00080000, 0x00120000, whose
low halves give 90, 0, 0, 0. Slot 204 is piece 5 and both drew 3: -4 + 3 - 8 = -9 on the arcade, 0 + 3 - 8 = -5 on
the PS2. With GAME LOGIC ARCADE the load at 0x0019F498 calls burst_angle (rng_arcade.c), which reads the arcade's six
angles. Replay format 51 (rpl_burst_angle).

Result: run 1 at format 51 plays all 29,927 updates (58 checks, score 203,593), and the effect pool matches the
arcade's at every common update (pool_state.py diff, 24,825 updates); before it differed from 12,854 to 18,076.
Shots, enemies, bullets and effects are the same throughout. What is left: the player row at 16,009, 19,119 and
26,011 (one update each) and the items' +0x40 from 26,018 to 26,960 (the rank 0x10 above).

## The player rows at 16,009, 19,119 and 26,011: the arcade's sample, not the game

All three are deaths. In each the PS2's row shows the death (x 0xFFD0, rank reset) and the arcade's the player before
it (pool count 0, the old x and score, rank one creep step on), and the next update matches in every column and pool.
The arcade's death update is a long main-loop pass: its refresh count (the rows' last column) moves by 61, 37 and 43
across it where an update usually takes one. mame_rows.lua writes a row on the frame the stage tick moves, which in a
long pass comes before the update has finished; the PS2 writes its row at the update's end. So run 1 at format 51
differs from the arcade only in the rank 0x10 above (and the items' +0x40 it gives).

Correction and fix: they are not long passes but frames without an update after the death's update (61, 37 and 43:
the freeze; the rank creeps each frame, the stage tick stands), at whose end the player is reset. The PS2's row for an
update follows its trailing frames. mame_rows.lua ROWS_AT_END=1 now samples the arcade the same way: row n is the last
frame before update n + 1 whose seed has not moved (a slowdown frame can begin the next update's draws before its tick
moves: that frame belongs to the next row). Run 1 to update 26,100 with it: seed, x, y, score, counts and types match
throughout and rank first differs at 26,011 (the 0x10; the old sampler's rank blips from 6,356 at slowdown frames are
gone); the pools match except items from 26,018 (the rank) and the player record at the three deaths, whose row
columns match (a field the rows do not show; not looked at). run_pipeline.py uses ROWS_AT_END=1.

## Run 4: recorded with -nodrc, it plays back here exactly

The user recorded a player 1 run with `-nodrc` on their Mac (MAME 0.289, Homebrew; 39,847 frames, Stage 1 to Stage
4, score 604,214). Played here with `-nodrc` from the eeprom and nand they sent, it left the log at update 2,763 of
Stage 1: the boot had waited 436 frames less, so the game's frame counter (0x0C286298, which enemy logic reads) ran
436 behind. The recording had started from an empty NVRAM folder (the first boot initialises the EEPROM and flash and
waits longer); the files sent were the state after it. Played from an empty folder with `-nodrc`, the .inp matches the
log in every column of all 39,847 frames, frame counter included. So a -nodrc recording is repeatable across machines
(macOS arm64 to Linux x86-64), where the recompiler's (run 3) was not even on the recording machine. Recording
instructions: `-nodrc`, and note which NVRAM folder the run started from (an empty one is simplest).
run_pipeline.py has --nodrc and --empty-nvram for such runs.

## Run 4 through the pipeline: the other ship (not yet supported)

run_pipeline.py --nodrc --empty-nvram made run 4's card (35,611 updates from frame 2,885) and played it: the PS2
parts at update 1 (the player at x 75 against 90, moving 3 pixels an update against 3.5) and leaves the run at the
first checkpoint (512). Run 4 was played with the other ship: its select-screen inputs differ from run 1's, and the
arcade's player 1 record at update 1 (mame_rows.lua POOLS_DUMP "1 1") differs from run 1's in +0x04 (0 / 3: the ship
or type), +0x18 / +0x1C (the speed, 0x2C000 / 0x38000), +0x08, +0x0C, +0x254, +0x25C, +0x26C and the position
history (+0x22C..+0x248). mame_to_replay.py takes both player records of the start state from the template
(H_PLAYERS0, 0x290 bytes each on the PS2) and writes only P2's position (format 43), so a replay is right only for the
template's ship. Next: map the arcade record (0x280) onto the PS2's (0x290) for the fields the ship sets (compare a
template card per ship with the arcade's record), and have the converter write them from the run (a MAME pass dumping
the player record at the start, or the ship read from the select screen). A template card made with the other ship
on the PS2 would also do for a first check.

Fighter type and start position (fixed in the tools): run 4 used FIGHTER TYPE D (+0x04 = 3, speed 0x38000; run 1
and the N1 template use type A). A short PS2 game with player 1 set to TYPE D (Arcade > CONFIG > FIGHTER TYPE; made
here in PCSX2) gives the start state's player records: mame_to_replay.py --players-from CARD. The player had also
moved before Stage 1's first update (the arcade's start (78.86, 526.60), the template's (66, 480)): mame_rows.lua now
writes player 1's start record ("# p1start") and --arcade-start copies the position and its history (+0x10, +0x14,
+0x22C..+0x248, the same offsets on the PS2). With both, run 4's rows match the arcade's (seed, score, position,
counts) through update 2,094 of Stage 1, and the replay passes 4 checkpoints (to 2,560). Before 2,095 the pools
already differ without moving the seed: the player record at updates 1..7, enemies from 95, effects from 361 (fields
the rows do not show). Next for run 4: those fingerprints (POOLS_DUMP / RPL_XTRACE_POOLS_AT, pool_state.py detail),
then the seed split at 2,095.

## Run 4: the start camera and the player's entry counters

The enemy fingerprint parted at update 95: five kind-0x4C enemies, spawned that update, sat 0x1AE77 (1.68 px) apart
in +0x28 on the two machines. A debugger watchpoint on the arcade (HANDOFF.md, "Dead ends": `wpset` with
`-debugger none`) found the write at 0x0C09F8B4: +0x28 = the spawn table's offset + the camera scroll (0x0C3929E0,
PS2 0x00338DD4), which follows the player with a lag. The arcade's player had moved before Stage 1's first update,
so its camera started at 0x01908D24 where the replay's start state held the template's 0x01880000. mame_rows.lua now
writes the camera at the start ("# camera0") and mame_to_replay.py --arcade-start writes it into the header
(camera0, format 4). The enemy stretch 95..219 and the effect stretches (361, 371..707) are gone. The player record's
updates 1..7 were its entry counters (+0x08 / +0x0C: 9 / 0 on the arcade, 5 / 2 in a PS2 recording), now also
copied from "# p1start". Still open: enemies from 549, and the PS2-only kill at 2,095 (+2,010 score).

## Ship select at Start (format 52)

The arcade has no select screen: 0x0C05AFF0 picks a side's type from its mapped input byte (+0x24C: Up 0x01,
Down 0x02, Left 0x04, Right 0x08, button 1 = shot 0x10, button 2 = bomb 0x20) on the frame Start is pressed, called
for each side at a game's start (0x0C058D50 P1, 0x0C058D30 P2), in the attract demo (0x0C058D78, from 0x0C22486E) and
at a continue (0x0C05E0C0). With (byte & 0x3C): shot B, bomb C, shot + bomb D, Left or Right alone rand_n(100)
(0 D, 1-2 C, 3-6 B, else the type it had), anything else A. Run 4 held buttons 1 and 2 with Start (type D).

The PS2 took the type from CONFIG > FIGHTER TYPE in the player-start code (0x001CE6C0) and in the join code
(0x0012C5C8: a side without a ship pressing Start, which is also PS2's continue). ps2/hooks/arcade_ship.c gives
Arcade (not Arrange, KURO or the demo) the arcade's rule with the player's KEY CONFIG (the mapper 0x00112A80 writes
shot 0x10 and bomb 0x20 whichever pad buttons they are on; its history is at 0x003459B0 + port * 0x400).

- Game start: the buttons held as Stage 1 begins (hold them while it loads). The arcade's moment (the Start press)
  has no PS2 twin: the PS2 starts the game on the Circle that picks the difficulty (that menu takes no Start; tested),
  and in the default KEY CONFIG Circle is bomb and Cross (the menus' back) is shot. Tested in PCSX2: a Circle tap
  then holding Cross gave ship word 1 (B), Cross + Circle 3 (D), Circle 2 (C), nothing 0 (A), each with its speed.
  At Stage 1's first update (rpl.c game_start, before the replay's start state) arcade_ship_stage_start writes the
  ship word and the speed the player set-up took from it (+0x18 / +0x1C, table 0x00205F50 by ship word; the rest of
  the player reads the ship word as it plays). A Practice start keeps the start code's choice (buttons held before
  the Circle).
- Continue or join: the record's +0x24C on that frame (Start pressed), as the arcade. Not yet tested in PCSX2.
- Arcade's CONFIG has no FIGHTER TYPE row any more (options.c cfg_set_noir lays out the rows per mode at boot and
  at each KURO switch; Noir keeps the row, its later joins start on it).
- Replays: format 52 headers carry KEY CONFIG (0x004E4FD0, 128 bytes), swapped in for a playback; a playback's start
  state already has the ships. mame_to_replay.py writes format 52 (a template from before carries the default keys).

## Run 4: the start residue after the attract demo (format 53)

Run 4's enemies parted at update 549 and again from 1,747 to 2,088 in one field: slot 13's +0x98, the type-10
re-aim counter (PS2 0x28, arcade 0x3e). RNG ARCADE writes the boot copy's bytes there at a game's start (format 40,
rng_arcade.c grid_residue, from the user's ibara_u4), which is what a coin before the attract's first demo finds.
Run 4 was coined later: mame_rows.lua now writes a `# residue` line, the slot bytes no spawn clears as they are on
the frame before Stage 1's first update, in grid_residue's order (bullets +0x51, list-B shots +0x30, enemies +0x98,
P2's position, enemies +0x86). Against the boot copy run 4 has the same bullets and shots, enemy 13's +0x98, P2's
position and 184 of the 192 enemies' +0x86 from the demo.

Format 53: the replay header carries that block (`residue_set`, `residue0`, 936 bytes) and RNG ARCADE writes it at the
game's start in place of the boot copy's (rpl.c rpl_residue). A PS2 recording leaves `residue_set` 0 and plays as
before. `mame_to_replay.py --arcade-start` takes it from the `# residue` line.

Result: run 4 at format 53 matches the arcade's pools through update 2,094 (before: 548). Next split: 2,095, a kill
of enemy 39 (type 0x0C) on the PS2 only (+2,010 score, the extra effects are its explosion). The pools compared hold
no list-A shots (0x0044C9C0, the main shot), the first thing to compare for it.

Trace discs: the kuro image no longer fits with the trace options (ship select took the room).
research/phase53/build_trace_disc.py `--small` compiles the hooks at -O1 for a trace disc (125,268 bytes with
RPL_XTRACE_POOLS_AT..AT3); `--no-even-trace` leaves out RPL_EVEN_STAGE_TRACE. The release keeps -O2.

## Run 4, update 2,093: no bomb pieces at a game's start (formats 54, 55)

The kill at 2,095 followed a type-9 flash at 2,093 that only the PS2 made (a seventh pool, `shotsc`, the 0x50 shots
at 0x0044EA40 / arcade 0x0C217A04, is now in RPL_XTRACE_POOLS, mame_rows.lua and pool_state.py): the PS2 player's
20th bomb piece made a bomb there. Every PS2 recording starts with 20 pieces (+0x25E), run 4's arcade with 0. The
port's player set-up 0x0012D840 clears the shot level, bomb stock and pieces and its spawn 0x0012D520 adds the Arcade
BOMB STOCK setting's (1, the default: 20 pieces), also after each death (0x00138FEC). The arcade's join 0x0C05AFF0
clears the same bytes (+0x254..+0x257) and adds 20 only with 0x0C21CA15 set (the attract demo); its 20 come with the
respawn after a death (0x0C05B260, called from 0x0C0663D8 after the lives byte goes down). A MAME breakpoint log over
run 4 (JOIN at 0x0C05AFF0) shows the join at the game's start (from 0x0C058D58) and at the continue (from
0x0C05E0C4, update 15,877): the continue joins inside the last death, whose respawn then adds the 20, so a continue
ends with 20 pieces on both machines.

Format 54 sent the set-up's spawn call (0x0012D88C) through rng_arcade.c join_pieces, which with GAME LOGIC ARCADE
and BOMB STOCK 1 took the 20 back; that also emptied the continue at 15,877 (the arcade kept 20, so its 20th piece
made a bomb at 16,335 and the PS2's did not). Format 55 takes them back only at a player's first spawn of the game
(+0x27C, the spawn count, still 0: the port lets a player join only then, 0x0012C5A0). The PS2-only settings 0 and
2..5 are left alone. mame_to_replay.py starts player 1 with the arcade's zeros. The format gates now share one
routine (rpl.c rpl_at), which made room for this in the release image.

Result: run 4 at format 55 plays 30,493 of its 35,611 updates with no checkpoint divergence (59 checks; the
playback hit replay_check's 420-second limit there). Pools match the arcade through 15,876 and from 15,878 (the
continue's one-update history difference, as at run 1's deaths).

Played to the end (`--limit 700`), run 4 at format 55 plays all 35,611 updates to a matching end (69 checks). The
seed, scene, tick, x, y, score, enemies, bullets, types, rank and scroll match the arcade at every update, and all
seven pools match except the player record for one update each at 15,877, 18,847, 22,123 and 24,827 (the player
history at a death or continue, as at run 1's deaths, which does not feed back) and at update 0, before the first
update. replay_check counts 172 loader gates as unmatched, as with run 1.

## Only format 55 plays

The PS2 now refuses any replay older than format 55: the old header layouts, the 39 per-format gate functions, the
format 6 auto-bomb path, the pre-format-31 upload choice and the test options that upgraded an old replay mid-run
are gone (the hook image is 2.3 KB smaller). A replay made from an arcade run is converted again. Checked: run 4 at
format 55 still plays all 35,611 updates to a matching end, and run 1 (converted again) all 29,927.

Run 1 shows the arcade's start bomb pieces are not always 0: its join added 20 (the attract flag 0x0C21CA15 was set
when it was coined, in the demo), run 4's none. Converted with no pieces, run 1 split before update 8,192; with the
template's 20 it plays to the end. mame_to_replay.py now copies the arcade's own start bytes (+0x254..+0x257) from
the '# p1start' line and keeps the template's when a log has none. The PS2's live rule (format 55: none at a
game's start) is the arcade's for a coin outside the demo.

## Run 4: SLOWDOWN ARCADE against the arcade (no model change)

The arcade side: the probed MAME (research/phase51 + phase54 patches) under `-drc`, playing run 4 from its start rows
(`tools/arcade_sync.lua` `START_ROWS`: P1 record, camera and the attract residue written after `CLEAR_P2`, since the
probed build cannot play the 0.289 `.inp`), to the continue at update 15,877; `probe_costs.py`, then
`research/phase54/slowdown_compare.py` against the PS2 playback's `SLOWDOWN_TRACE` (format 55):

| Scene | Updates | Agreement | Held refreshes PS2 / arcade / both | Cost error | Bias |
| --- | ---: | ---: | --- | ---: | ---: |
| 2 (Stage 1) | 8,163 | 99.84% | 55 / 42 / 42 | 0.665 ms | −0.118 ms |
| 3 (Stage 2) | 7,700 | 99.84% | 24 / 28 / 20 | 0.608 ms | −0.316 ms |

Hold events: 5 of the arcade's 7 matched, none extra. The differences:

- **6839–6862 (Stage 1), PS2 over:** 19.6 ms predicted against the arcade's 16.6 (the PS2 holds every other
  update, the arcade 9 of 24). 50 shot hitboxes appear in a quiet stretch; the excess is all in the hitbox terms, the
  type-4 rectangle group (`COST_H4*`) above all, whose weights are large and cancel (+8.8, −7.6, +4.3 ms...): the
  original fit pinned them down poorly.
- **8390–8462 (Stage 2's start), PS2 under** by 1.5–2.3 ms on every update, upload spikes aligned.

### Refit on run 4 (`slowdown_refit.py`): no gain, model unchanged

`SLOWDOWN_TRACE_COUNTS` (test define, with `SLOWDOWN_TRACE`) stores the counts behind each prediction (halfwords at
0x01A00000, 18,724 rows); 663 rows there are overwritten during the run and are left out (a row is kept only when its
counts give back its traced prediction; the rest match to 0.5 µs). `slowdown_refit.py` refits the model's terms
toward the current weights (the phase 51 training data is no longer kept) and scores it leave-one-stretch-out
(8 stretches):

| Refit | Cost error | Held PS2 / arcade / both | Agreement |
| --- | ---: | --- | ---: |
| current model | 0.640 ms | 58 / 70 / 42 | 99.71% |
| all terms, lambda 30 | 0.666 ms | 48 / 70 / 45 | 99.82% |
| all terms, lambda 3,000 | 0.635 ms | 46 / 70 / 40 | 99.76% |
| hitbox and H4 terms only | 0.629–0.640 ms | 26–33 / 70 / 26–33 | 99.71–99.76% |

(Scored on the kept rows, holds recomputed one at most in a row; hence 58 rather than 79.) Held out, no refit
lowers the cost error by more than 0.01 ms; the best gains 0.1% per-update agreement. Taming the H4 terms removes the
6839–6862 over-prediction but halves the held refreshes elsewhere. A model change would need a new replay format and
new run cards, for no measurable gain, so the model stays as it is. Refit again when a run covers Stages 3–6
(the new run): the counts are what is left of the error, not one stage's bias.

```sh
python3 research/phase55/build_trace_disc.py "$I" $S/r150.iso $S/r150.json --small --bl-rom $S/blk/ibarablk.zip \
  --ibara-rom $S/ibara_rom/ibara.zip --define RPL_TEST_FREE_RANK --define SLOWDOWN_TRACE --define SLOWDOWN_TRACE_COUNTS
WORK=$S python3 tools/replay_check.py $R/run55.card $S/r150.iso --syms $S/r150.json --out $R/x150 --keep --limit 420
python3 research/phase56/slowdown_refit.py $R/x144/run/ps2.txt $R/x150/A0.p2s $R/arcd4.txt $R/costs4.csv --lam 30 \
  [--only COST_H4,COST_HITBOXES] [--out ps2/hooks/arcade_cost_model.h --routes run4]
```

### The whole run, Stages 1–4 (continues included)

The first measurement stopped at the continue (update 15,877): `arcade_sync.lua` puts in only the opening coin, so
the arcade reached game over. `CONTINUES=path` now replays the run's later coins and Start presses (`scene tick
coin|start offset length`, offsets in refreshes from the first refresh at that tick, read off the 0.289 run log's
port C), with Start released before each press: the replay's own inputs hold Start through the countdown, and the
game continues only on a new press. Run 4's file (`continues.txt`): three continues and a credit put in during play.

```
3 16197 coin 27 3     3 16197 start 54 9     3 19167 coin 23 6     3 19167 start 44 9
4 22443 coin 66 6     4 22443 start 98 14    4 23187 coin 0 8      4 25147 start 81 10
```

The probed `-drc` arcade then stays the PS2 game through all 35,611 updates (seed, scene, tick, enemies, bullets
throughout; x and score differ only on the continue's own update, sampled before and after the press). Slowdown:

| Scene | Updates | Agreement | Held PS2 / arcade / both | Events matched, extra | Cost error | Bias |
| --- | ---: | ---: | --- | --- | ---: | ---: |
| 2 (Stage 1) | 8,163 | 99.85% | 55 / 43 / 43 | 2 of 2, 0 | 0.665 ms | −0.118 |
| 3 (Stage 2) | 12,820 | 99.54% | 88 / 49 / 39 | 7 of 11, 1 | 0.663 ms | +0.029 |
| 4 (Stage 3) | 10,201 | 96.96% | 609 / 477 / 388 | 11 of 14, 4 | 0.859 ms | +0.151 |
| 5 (Stage 4, to the end) | 4,408 | 99.41% | 54 / 44 / 36 | 5 of 5, 0 | 0.409 ms | −0.039 |
| all | 35,592 | 98.86% | 806 / 613 / 506 | 25 of 32, 5 | 0.688 ms | +0.022 |

**Stage 3 is the weak stage.** Its bias swings by stretch: −1.3 ms at 23,500–24,000 (the PS2 misses holds: 68 against
107), then +1.5 ms at 27,000–28,000 (it holds after nearly every update, 363 against the arcade's 188). The upload
spikes line up (no schedule shift). The over-predicted stretch has twice the enemies of the under-predicted one
(123 against 60) and many more items (44 against 7): the model's fixed cost per enemy is too high for these Stage 3
enemies. The PS2's counts do not tell enemy kinds apart, so no weighting of them fixes it: refitted on the whole run
(two count-trace passes, 34,585 updates whose counts give back their traced prediction), leave-one-stretch-out over
10 stretches gives 98.60% against the current model's 98.65% (cost error 0.740 against 0.688 ms). The model stays.

Next for slowdown: counts by enemy kind (and item kind) in `arcade_cost.c`, the count trace and the arcade cost log,
fitted on run 4 and the next whole run; a new model is a new replay format.

```sh
python3 research/phase56/slowdown_refit.py $R/x144/run/ps2.txt "$R/x150/A0.p2s@0,$R/x151/A0.p2s@18200" \
  $R/arcd4b.txt $R/costs4b.csv --lam 300 --blocks 10      # x151: --define SLOWDOWN_TRACE_COUNTS_FROM=18200u
```

## A new slowdown model? Ten arcade sources, held out one at a time (no change yet)

The phase 51 training data was lost with an old scratch folder; it is rebuilt here, and run 1 is measured too:

| Source | What | Updates | Held refreshes |
| --- | --- | ---: | ---: |
| run4 | run 4, whole (continues replayed) | 35,611 | 629 |
| run1 | run 1 to 22,751 (rank drift splits the games there), continues replayed (`run1/continues.txt`) | 22,751 | 156 |
| wlong | the N1 replay (86,180 updates, Stages 1–5), `INVINCIBLE=1` (the arcade drifts; its costs stay real) | 86,180 | 1,411 |
| bond0 … bond30, dyne0, dyne10 | phase 51's Stage 6 fixture routes (Hadou release, 600 updates each) | 7 × 600 | 157–510 each |

Each is the probed `-drc` arcade under `research/phase51/features2.lua` (`FIXTURE=tools/arcade_sync.lua` or the
Stage 6 fixture; every table's counts and flag bits, and the draw list's statistics). `cost_study.py` fits each
update's cost (ridge, this update's and the previous update's counts) on all sources but one and tests on that one;
"current" is ps2/hooks/arcade_cost_model.h applied to the same arcade counts (it was trained on wlong and the
Stage 6 routes, so it has seen those two). Per-update hold agreement (an update is held when its cost passes
16.57 ms; consecutive updates can each be held):

| Held out | Current | Refit on the PS2's counts | + flag bits of every table | + the arcade's draw counts |
| --- | ---: | ---: | ---: | ---: |
| run4 | **98.88%** (0.68 ms) | 98.54% (0.66) | 98.27% (0.59) | 98.81% (0.45) |
| run1 | 99.51% (0.63 ms) | 99.78% (0.58) | 99.70% (0.52) | **99.83%** (0.43) |
| dyne0 | **87.83%** (0.66 ms) | 77.83% (0.93) | 86.67% (0.52) | 85.83% (0.51) |

(Cost error in brackets.) On the two runs neither model has seen, the refit wins one and loses one; pulled toward
the current weights (`--toward`) it does the same. Counts by enemy kind or flag bit fitted on top of the current
model (`kind_costs.py`) lose on held-out stretches. Even the arcade's own draw counts, which the PS2 cannot read
(its sprite counter is no stand-in, phase 51), lower the cost error by a third but not the hold agreement: what is
left near the deadline behaves as noise. **The model stays.**

One constant helps nearly everywhere: holding above 16.57 + 0.1 to 0.2 ms instead of 16.57 (the current model on the
arcade counts):

| Shift | run4 | run1 | wlong | bond0 | bond08 | bond10 | bond20 | bond30 | dyne0 | dyne10 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 98.88 | 99.51 | 99.05 | 98.00 | 94.33 | 95.33 | 96.99 | 93.50 | 87.83 | 87.33 |
| +0.1 ms | 98.87 | 99.52 | 99.01 | 98.50 | 94.67 | 96.17 | 97.66 | 94.00 | 88.33 | 88.83 |
| +0.2 ms | 98.89 | 99.53 | 98.98 | 98.50 | 95.00 | 96.00 | 97.66 | 94.50 | 87.00 | 90.33 |

Too small alone for a new replay format; fold it in with the next refit.

**Run 5 as an eleventh source** (2026-12-08). Probed `-drc`, the arcade parts from the replay at update 21,022 (a draw
that reads the frame counter: `-drc` and `-nodrc` time the frames differently, and `RANK_TRACE` does not help), so
the first 21,022 updates (window `run5:0:21342`, 194 held). Leave-one-out over all eleven (lam 300):

| Held out | Current | Refit on the PS2's counts | + flag bits | + the arcade's draw counts |
| --- | ---: | ---: | ---: | ---: |
| run4 | **98.88%** | 98.60% | 98.48% | 98.77% |
| run1 | 99.51% | 99.83% | 99.77% | **99.84%** |
| run5 | 99.07% | 99.41% | 99.42% | **99.50%** |
| wlong | **99.05%** | 98.49% | | |
| bond0 | **98.00%** | 97.83% | | |
| bond08 | **94.33%** | 92.83% | | |
| bond10 | **95.33%** | 90.00% | | |
| bond20 | **96.99%** | 96.16% | | |
| bond30 | **93.50%** | 91.50% | | |
| dyne0 | **87.83%** | 77.17% | | |
| dyne10 | **87.33%** | 77.33% | | |

On run 5 the current model holds 118 updates where the arcade held 194 (57 of them the same ones, mean cost error
-0.125 ms: it runs slightly fast). The refit wins on two of the three runs neither model saw (run1, run5) by 0.3 points
and loses run4 by 0.3; it loses every Stage 6 route by 1 to 10 points, where the current model was trained. The
deadline shift on run 5 is flat (99.07, 99.08, 99.07 for 0, +0.1, +0.2 ms). **No change**: nothing wins
everywhere, and the differences on whole runs are a few hundredths of the updates. The next candidate is a refit
that keeps the Stage 6 routes in training and adds runs 1, 4 and 5, checked on the user's next run.

```sh
F=$S/fit   # features2.lua over arcade_sync.lua (FEATURES=$F/qNAME_feat.csv AREA=$F/pNAME.csv IBARA_PROBE=$F/pNAME_probe.txt)
python3 research/phase51/probe_costs.py $F/pNAME_probe.txt $F/pNAME_costs.csv
python3 research/phase56/cost_study.py $F --train run1,wlong,bond0,... --test run4 --sets ps2,bits,draws --lam 300 \
  --window bond0:12814:13414,...
research/phase56/stage6_route.sh NAME SIDE RANK   # a Stage 6 fixture route (research/phase22/cv1000_stage6.lua, IBARA_POST_RELEASE=600)
```

## Run 5: Type D, empty NVRAM, -nodrc (formats 56 to 61)

The user's fifth run: ship type D (shot and bomb held at Start and at each continue), recorded with `-nodrc` from an
empty NVRAM folder, Stage 1 to the ending in 95,958 frames, about 13 continues, 677,039 points. All its frames play
back on MAME 0.289 with `-nodrc` from an empty NVRAM. The replay (88,655 updates from frame 2,325, tick0 320) parted
at these updates, each fixed in turn:

- **10,844 (Stage 2), format 56.** The PS2 dropped a kind-4 item the arcade did not. A part's death (kill stage 2,
  PS2 0x0018B0D0) adds 1 to its parent's +0xA5, and two such deaths make the parent drop a kind-4 item; the arcade's
  add (in 0x0C06DA30) goes through r12, which nothing set (0x280, past the pool), so its parents never count their
  parts. GAME LOGIC ARCADE leaves the parent's +0xA5 alone.
- **13,175 (the first continue), converter only.** The PS2 picked type B, not D: the converter mapped the arcade's
  button 2 (bomb) to the pad's 0x80, which KEY CONFIG leaves unused. Button 2 is now 0x10 (bomb), button 1 0x20
  (shot).
- **56,822 (Stage 5), format 57.** A 106-slot group of type 0x41 spawned 15 updates early. Its factory (PS2
  0x001734D0) reserves textures through G_RES and spawns whatever the answer; the arcade's (0x0C095EE0) spawns only
  on a resident answer and asks again next update. GAME LOGIC ARCADE calls `group_reserve`, which returns 0 on a not
  resident answer.
- **57,364 (Stage 5), format 58.** The same group's parts circle their parent at the angle +0x8A, plus 5 an update
  (arcade 0x0C0993E0, in 0x0C0972D0; PS2 0x0016E470), and no spawn sets +0x8A. Slots 114 on had held nothing this
  game, so on the arcade they kept the boot copy's bytes (slot 114: 0x0D1A, flash 0x06CD40 + 114 × 0xB4 + 0x8A,
  halfword-swapped) and on the PS2 zero. Found with a MAME watchpoint on slot 114's x (`$S/lua/wp114.lua`: the
  writer at 0x0C0994B0). RNG ARCADE now writes each enemy's +0x8A at a game's start, as +0x98 and +0x86 (formats 40,
  48); the residue (patcher `grid_residue`, tag IBARA-GRID-07, mame_rows.lua's `# residue` line, the replay header)
  grows from 936 to 1,320 bytes. A `# residue` line from before format 58 is refused: run mame_rows.lua again
  (`ROWS_STOP_AT=2` reaches it in a minute).
- **63,874 (Stage 6), converter only.** Rank fell 0x10 more on the PS2 and stayed lower (rows otherwise equal to
  85,239). A MAME watchpoint on rank (0x0C27DFF8) shows one creep step per update (0x0C060360) and one per frame of
  the continue screen; a PS2 frame trace (RPL_XTRACE_FRAMES) shows update 63,874 taking two frames, both with a
  creep step. Neither a loader hold (hold_rank unchanged) nor the disc wait ($gp-28080) nor a SLOWDOWN ARCADE hold:
  the player tapped Start in play, seven updates after a continue. The arcade copies Start into the player's input
  byte and ignores it; the converter passed it on, the PS2 opened its pause, and the playback closed it (rpl_pause_menu)
  after the frame had lost its update but before its creep. The converter now passes a Start only when it is pressed
  on a continue screen (a run of 30 or more frames at one tick) or in the update that ends one, where the arcade's
  input bytes first show it and the PS2 accepts it (format 44); a press in play is dropped with its held frames.
  Runs 1 and 4 have no such press (only the two before Stage 1, which the replay does not carry).
- **85,239 (Stage 6 boss), format 59.** Six boss parts (slots 4, 6, 7, 9, 24, 25, on background layer 1) kept
  following the scroll on the PS2 (0x19A00 an update) and stopped on the arcade. A MAME watchpoint on slot 9's x shows
  two writers until tick 85,557 (the layer's mover 0x0C0AEA10, then the part's own step 0x0C06FF7E) and only the
  second after. A per-frame log of layer 1 (0x0C26CAE0 + 76) shows why: its x (+0x08) passed its limit (+0x20,
  0x16C00000) at tick 85,557 and its word 0 went to 0. The arcade moves a layer's records inside that layer's update,
  so an ended layer moves nothing. The port stores each running layer's step in +0x4C / +0x50 (0x001165C4,
  0x00116660) and moves every attached enemy, effect and item by it in a later pass (0x00116360, called at
  0x00116E24), ended layer or not, so the last step stayed. GAME LOGIC ARCADE calls `layer_pass` there: the pass,
  then a cleared step for each layer not running.
  Format 59 on run 5: the enemy pool matches through 85,442 (85,238 before); the bullet pool parts first, at 85,257.
- **85,257 (Stage 6 boss), format 60.** Three bullets took angle index 0 and 8 on the PS2 and 0x1B on the arcade.
  A MAME breakpoint on the bullet spawn (0x0C0A81B0, `$S/lua/bpspawn.lua`, ticks 85,575..85,576: a spawn's writes
  land a tick before the update's dump label) gives the caller 0x0C09FF84 and r7 = 0xD8: the angle is the +0x8A of
  the child's parent. The kind-0 children of a pair (0x0C09F920, port 0x00163140) copy their parent's +0x86 into
  +0x8A each update (0x0C09FBD0, port 0x00162790), parent = 0x0C0A03F0 (port 0x00127F80: +0x7C, the IDs at +0x82
  must match). On the PS2 the copy never ran: the children's +0x7C was 0 where the arcade has 0x5B (the spawner,
  slot 91, a kind-2 whose +0x86 turns). A watchpoint on child 1's +0x7C shows the arcade storing the spawner's slot
  (r4); the port turns the spawner's address into a slot (t0) and divides by 180 again (0x00163290 `srl a3,a0,7`
  after a second multiply), so any spawner below slot 180 reads as slot 0. GAME LOGIC ARCADE stores t0
  (`move a3,t0`). The other site with the same double divide (0x001989A8) leaves the second quotient dead. The
  enemies' +0x82 IDs differ by a constant on every record (0x0E59 against 0xEDEB): the counter's start, harmless,
  as the lookup compares a child with its parent on one machine.

**Run 5 at format 60 plays all 88,655 updates in step with the arcade** (2026-12-08): every row column (seed, scene,
tick, x, y, score, enemies, bullets, types, rank, scroll) matches throughout; the shot, enemy, bullet, item and
effect pools match at every update compared. Left: the players pool's fingerprint (13 single updates, each a
continue's own update, sampled either side of the press; and five stretches, below) and shotsc's at 12,964..13,142.

**Run 5 at format 61 matches everywhere** (2026-12-08): every row column and all seven pools at all 88,655 updates,
except the players pool at the 13 continues' own updates (13,175 ... 82,685, each a continue's tick − 320: the
sampling artefact). The player's +0x268 fingerprint word now has its own layout ('m', test builds only): PS2 +0x268
is the arcade's +0x261 (the charge, 0x0C062550 counts it to 15) and PS2 +0x26B the arcade's +0x263, so neither 'h'
(which made the five stretches at 21,780 ... 53,313) nor 'b' (which made 72 stretches from 5,921 once the charge
counted there) holds; every dump pair on hand (updates 5,921, 12,962..12,965, 21,780, 39,795, 50,427, 52,321,
85,255..85,258) matches with 'm'.

- **12,964 (Stage 2), format 61.** A shot of the 0x50 pool (slot 3, kind 7.1, a type D triple shot) lived an
  update longer on the PS2 (shotsc 12,964..13,142; no row column moved). A type D pod (pool slot 1, PS2 0x0011ACD0,
  arcade 0x0C0686B0) fires three shots at the angles +0x44, +0x4C and +0x4E and refills them with draws; its spawn
  sets only +0x44. The arcade's pod started at (8, 0x400, 8), the PS2's at (8, 0, 0), and the third shot drifted.
  Watches on slot 48 (`research/phase56/tools/mame_watch.lua`, `WP="0C21894F 4 0 33E4"`) show the shots there
  writing only +0x48..+0x4A (counter, 0, 0x15, at the same offsets as the port) and +0x4B..+0x4E written once, at
  tick 0 by the boot (pc 0xA0000098): the boot loader's copy of the flash, through its mirror, over the work RAM,
  as the bullets', list-B shots' and enemies' bytes before it. The 0x50 pool lies at 0x0C217A04 (flash 0x017A04
  on); the PS2 clears its own (0x0044EA40) at a game's start. RNG ARCADE now writes each record's +0x4C and +0x4E
  at the start (`rng_arcade_shot_residue`); the residue (patcher tag IBARA-GRID-08, mame_rows.lua's `# residue`,
  the replay header) grows from 1,320 to 2,344 bytes. Run 5's `# residue` (from an empty NVRAM folder: a folder
  MAME has saved into gives another attract demo and other bytes) has 92 of the 256 records nonzero, slot 1 at
  0x0400 / 0x0008, the arcade's start.

## Runs 1 and 4 at format 61

Both reconverted (new `# residue` lines, 2,344 bytes; run 1's arcade rows, pools, gates and textures remade with
today's scripts) and replayed to the end (2026-12-08). Run 4: every row column and all seven pools match at all
35,611 updates except the players pool at its four continues' own updates (15,877, 18,847, 22,123, 24,827). Its old
arcade pools file had six pools (made before shotsc was traced), which reads as an empty shotsc: remade. Run 1: as
before format 61, the free-rank trace's rank is 0x10 lower from 26,011 (the long pass at a death, above) and the
items differ from 26,018 to 26,960 with it; everything else matches, the players pool apart from 16,009, 19,119
and 26,011 (sampling).


## Run 6: player 2 (no format change)

Run 6 is the user's first player 2 run: type D on side 2, `-nodrc`, empty NVRAM, two continues (frames 10,280 and
12,698), ending in Stage 2. mame_to_replay.py now converts side 2 runs (format 61, nothing replay-visible changed):
- `--side {1,2}`, else taken from the `# p1start` / `# p2start` lines' active bits, else from the scores; the
  header's start side (H_START_SIDE) says which.
- Side 2's inputs go in stream fields 3-5 (port 1 pad block) and 11-15 (P2 input words); P1's are zero.
- Header players0: the P2 record is built from the template's P1 record (ship word 4 + type, P2's colour at
  +0x288) and then given the arcade's own P2 start fields (`# p2start`, new in mame_rows.lua): position, speed
  (+0x18/+0x1C: the PS2's speed table gives side 2 slower speeds, 0x28000 for type D, which the template's side 1
  0x38000 does not), and the +0x22C..+0x24B and +0x25B fields. The P1 record is zeroed apart from the arcade's idle
  P1 position.
- mame_rows.lua: the rows (x, y, score, lives) follow P2 when P1 is not active and P2 is.

Runs 1, 4 and 5 reconvert byte-identical. Run 6 plays all 13,202 updates (25 checks, no divergence): x, y, score,
enemies, bullets, types, rank and scroll match at every update, and all seven pools match except the players pool
at the continues' own updates (7,166 and 9,362), as with runs 1, 4 and 5. replay_check counts 68 loader gates as
unmatched, as with runs 1 and 4. The first replay, made with the template's speed, parted at update 41 (y).

## Run 7: player 2, type C (no format change)

Run 7: type C on side 2, `-nodrc`, empty NVRAM, three continues, 27,477 frames. mame_to_replay.py now takes the
ship word (+0x04, side * 4 + type) from the arcade's start record with the other start fields: the type A (N1) and
type D template records differ only there and in fields already taken from the arcade (+0x0C, +0x18, +0x1C), so
`--players-from` is no longer needed for any type. Runs 1, 4, 5 and 6 reconvert byte-identical with or without it.

Run 7 plays all 22,630 updates (44 checks, no divergence): every row column matches at every update, and all seven
pools match except the players pool at the three continues' own updates (6,698, 17,926, 19,866). The PS2 pool trace
held updates 809 on only (its ring of 8,192 updates had wrapped before the first savestate poll), so the pools were
not compared for 1..808; the rows were. replay_check counts 124 loader gates as unmatched, as with the other runs.

Note for the pipeline: stopping it during the arcade stage leaves a short gates.txt that the next run reuses ("the
gate log follows the run to frame N"): delete the work folder's arcade outputs before running again.

## PS2 to MAME: continue screens, credits, side 2 (round trip of runs 6 and 7)

The next two-player run will be recorded on the PS2 and played in MAME (tools/replay_inputs.py, then
tools/arcade_sync.lua). That path predated format 61 and handled one player without continues. Changes:
- replay_inputs.py exports each continue screen (a gap of 30+ frames without an update) as "G entry frames P1 P2"
  runs of arcade input words from the recorded pad blocks, and the start ship words ("ship", players0 +0x04).
- arcade_sync.lua holds the start ship's buttons over the Start press (type A none, B shot, C bomb, D both); feeds
  a continue screen's words frame by frame from the update before it, and the next update's words (the Start and
  the ship's buttons) on the gap's last frame (the PS2 takes a continue a frame after the arcade, format 44).
- Credits: a credit in the machine is game logic. With one in hand a death does not stop for the continue screen
  (the first round trip, with credits coined at the start, continued at once and parted). So a coin goes in 4
  refreshes into each continue screen, and 12 updates before a Start on a side that is not playing (a join).
- START_ROWS writes the full 2,344-byte residue (the format 58 +0x8A and format 61 shot +0x4C/+0x4E were missing:
  run 7's seed parted at 2,335 on a type C bomb) and '# p2start'.

Round trip (the converted PS2 replays of runs 6 and 7 played in MAME with START_ROWS, `-nodrc`): every row matches
the arcade run's own at all 13,202 and 22,630 updates except the continue updates themselves (7,166, 9,362;
6,698, 13,012, 17,926, 19,866; the row is sampled before the respawn) and the game-over row.

Not covered yet, for a live PS2 recording: its start state. START_ROWS comes from an arcade run; a PS2 recording
starts from the PS2's own (RNG ARCADE's boot residue from the ROM, its seed and rank: INJECT writes those, not the
residue). And a two-player join has not been seen in either direction.

## Run 8: the user's first two-player game, recorded on the PS2 (2026-12-09)

A PS2 Arcade recording (format 61, 16,845 updates, score 188,462): both players type A; player 2 pressed Start in
the Stage 1 opening. The user: P2 loaded in and was there; after the first long load P2 disappeared; Start then
paused the game (perhaps more than once); then P2 reappeared. P2's bomb slowdown in Stage 1 is worth a look.

What the recording shows:
- P2's start record holds the boot residue's position (+0x10 / +0x14 = 0x71010009 / 0x00090009) with its entry
  counter at 1: rng_arcade_enemy_residue wrote the boot's P2 position over a player who had joined, so the ship
  vanished at Stage 1's start. Fixed: the write skips a P2 whose +0x00 bit 31 is set. A replay's start state
  overwrites both records after it, so playback is unchanged (no format change).
- The recording starts at stage tick 550, where the arcade (MAME, both players starting) and every one-player PS2
  recording start at 320: the opening ran 230 ticks longer on the PS2 with the join's load. Not fixed yet.
- Five gaps of 30+ frames without an update: entries 6 and 88 (the pauses, P2's Start on a live player) and 4,686,
  8,460, 15,345. Start presses in play: side 2 at 6,379 and 10,696, side 1 at 7,155 and 13,150 (rejoins).
- In MAME (arcade_sync, both players started) the run parts at once (update 512: score 13,550 against the PS2's 210),
  as expected from the different start. The recording cannot check MAME playback until the PS2's start matches.

arcade_sync.lua for two-player games: both players start (a second coin, the other side's Start with its ship's
buttons; JOIN2_AT sets the refresh), INJECT writes the other player's position too (replay_inputs.py "xyboth"), and
a recorded gap is fed as a continue screen only once the arcade has stopped (a coin after 5 refreshes without an
update; an update during the gap ends it: a PS2 pause or disc hold, which the arcade does not have).

## Live PS2 recordings do not replay themselves (found 2026-12-09, open)

Recording live in PCSX2 (tools/pcsx2_session; pad 2 on I/K/J/L, N, M, P in PCSX2.ini for joins) and replaying the
recording read from RAM, or the user's own saved run 8 card:
- release-equivalent image (-O2): the user's run 8 leaves its recording at its first checkpoint (update 512, seed)
  and stalls at 3,914; a one-player 30-second recording leaves at 512 (score, seed); with RPL_TEST_CHECK_EVERY=1
  (new, test only: a checkpoint every update) at update 250 (seed), with 66 loader gates unmatched and 970 holds.
- the same with the small trace image (-O1, RPL_XTRACE_RING): 2,660 checks, no divergence, 0 gates unmatched, 1 hold.
Every check since format 55 used replays converted from arcade runs, whose loader answers come from the arcade's
gate log; a live recording's come from the PS2's own loaders. The loader gates (rpl.c "Loader gates") are the lead.

The PS2's Stage 1 starts at tick ~550-572 with or without a join (a one-player game in PCSX2: scene 2 at 570): the
PS2's opening waits for the disc. So a recording's tick0 of 550 is normal, not the join (arcade_sync injects the
start state and compares ticks from the start).

## Format 62: live recordings replay themselves (fixed)

Cause, from a release-equivalent image with RPL_TEST_CHECK_EVERY=1 and RPL_XTRACE_GATES=240: the playback made each
loader check one update before the recording had (type 0x0B at its update 977, recorded at 978; type 0x0D at 249,
recorded at 250, whose spawn draws: the seed parted there). Under GAME LOGIC ARCADE a check that would fail answers
ready early and the recording freezes after that update (loader_freeze) until the disc and texture queues are
empty (372 frames before update 6, 63 before 95). Playback gave the recorded answer but never froze; its look-ahead
held before the update whose recorded check came true instead. The hold sat on the other side of an update, and a
hold's frames are not neutral to the stage script, so the script ran a step early from the first hold on.

Format 62: an early answer carries bit 15 of its gate event (GATE_EARLY; the key is bits 1..14); playback freezes
after that update as the recording did and does not hold ahead for it. Replays made from arcade runs have no early
answers (their gates come from the arcade's log), so they play as before.

Checks (live in PCSX2, release-equivalent image with a checkpoint every update): a one-player recording, 1,522 of
1,522 checks, 0 gates unmatched; a two-player recording with P2 joining in the opening, 3,803 of 3,803. Before the
fix the same kind of recording parted at update 250. The small trace image (-O1) had replayed live recordings
because its live play never held (its loads finished in time), which is why the trace pipeline never showed this.

## Run 9: the user's first recording on a real PS2 (format 62), and format 63

Run 9 is a one-player Arcade game recorded on the user's own PS2 with a Kuro disc (format 62, type D, 70,970 updates,
score 466,599). Played in PCSX2 (base or Kuro disc: the same) it matched every checkpoint to 6,144 and parted by
6,656 (score, seed), stopping at 7,908.

Cause (release-equivalent traces of the playback: RPL_XTRACE_GATES, RPL_XTRACE_FRAMES with 0x00338E80, 0x00338F40 and
the new RPL_XTRACE_FRAMES_HOLDS, SLOWDOWN_TRACE_COUNTS): Stage 2's load. The recording answered RES 6 early at 6,101
and froze 12 frames; PCSX2 froze 23. Both then ran at half rate while the loader wait 0x00338F40 stayed set: the main
state machine (0x00113400) calls the loader 0x0013BFA0 each frame while it is set, and on frames where that has work
it runs 0x0013BE30 instead of the game loop. These frames are neither replay holds nor SLOWDOWN ARCADE holds (no
prediction ran on them). The recording had 11 such updates (6,103..6,113), PCSX2 9 (6,103..6,111), and those frames
move the stage script against the updates: the recording's next RES 6 checks came at 6,113 and 6,124, the playback's
at 6,115 and 6,126. Their number follows the disc and the loader, so a recording made on one machine parts on another.
Every live check before ran in PCSX2 on both sides (and fast CDVD in PCSX2 did not reproduce it: Stage 1's
half-rate stretches move nothing that matters there).

Format 63: the hold after an early answer (loader_freeze, formats 38 and 62) lasts until the loader wait clears as
well as the queues, so a load ends inside the freeze and never reaches the updates. In a live PCSX2 recording each
freeze at format 62 was followed by 10..17 half-rate updates; at format 63 there are none (the freezes are longer:
33, 19, 19 and 97 frames against 17, 10, 10 and 59). The arcade never waits for a load, so no half-rate stretch is
also the arcade's behaviour. Checks: live recordings with RPL_TEST_CHECK_EVERY=1 and the new RPL_TEST_INVINCIBLE
(player 1 cannot be hit, both sides) replayed with fast CDVD: format 62, 9,507 of 9,507 checks; format 63, 6,965 of
6,965. Runs 1, 4, 5, 6 and 7 (their format 62 cards with the format number changed) play to the end at 63 with the
same comparison as before: rows match at every update (run 1's free-rank trace 0x10 from 26,011 as before), pools
apart from the continues. Run 9 itself cannot be checked again: it was recorded with the half-rate stretches.

Still open for run 9: the same inputs in MAME (tools/arcade_sync.lua, CLEAR_P2=1, -nodrc) parted before update 512
(score 1,780 against 1,820) with the seed, rank and position injected at the start. A live recording's start state
is the PS2's (RNG ARCADE's boot copy), not an arcade run's (START_ROWS); MAME's attract had left other slot bytes.

## Format 64: normal PS2 loads for live play (2026-12-10)

The user's run 10 (format 63, recorded on a real PS2: 17,734 updates, type C, score 381,452) froze play for up to
601 frames at a time (GATE_HOLD_MAX) in its loads: format 63's hold waits for the real disc, which is slower than
PCSX2's. Format 63 had been checked only to Stage 1 in PCSX2 (longest freeze 97 frames). The user's decision: live
play loads as the retail game does; the arcade's load timing stays for replays made from arcade runs.

Format 64: game_opts bit 3 marks a replay made from an arcade run (tools/mame_to_replay.py writes game_opts 15). Only
with bits 0 and 3 (and not Noir, not the PS2's own opening wait 0x00338F44) does gate() answer loader checks as the
arcade (format 38's early answers and their holds, format 39's background answers). The hold after an early answer
is format 62's again (until the queues are empty; 63's wait for 0x00338F40 removed, as converted replays matched
without it in PCSX2).

Checks: runs 6, 7, 1, 4, 5 (their format 62 cards rewritten to format 64 with game_opts 15) give the same comparison
as at 63, every row matching (run 1's free-rank trace from 26,011 as before). A live PCSX2 recording at 64 (130 s,
RPL_TEST_CHECK_EVERY=1, RPL_TEST_INVINCIBLE) replays itself with fast CDVD: 10,602 of 10,602 updates, 10,601 checks.

PS2 to MAME after 64: a live recording keeps the PS2's own load waits, so MAME (tools/arcade_sync.lua) has to wait
where the recording waited (the replay's gate log and frames without an update) to stay in step past a load. Runs 9
and 10 both part in MAME before update 512, before any stage load, so there is also an earlier difference (the
start state is the first suspect); run 10's per-update PS2 trace is the next step.


## Run 10 in MAME: a live PS2 recording matches the arcade to the end (2026-12-10)

Run 10 (the user's format 63 recording on a real PS2, 17,734 updates, one player, type C) now plays in MAME with every
row matching the PS2's trace except the two continues' own rows (10,578 and 14,328: the machines sample either side of
the press). Run from a checkout's root (arcade_gate_match.lua opens tools/arcade_sync.lua by relative path):

    python3 tools/boot_residue.py ibara.zip residue.txt
    START_ROWS=residue.txt GATE_MATCH=ps2_gates.tsv REPLAY=inputs.txt OUT=arcade.txt CLEAR_P2=1 CLEAR_FREE=1 MATCH_TICK=1 \
      mame ibara -nodrc -nothrottle -video none -sound none -skip_gameinfo -autoboot_delay 0 \
      -autoboot_script research/phase53/arcade_gate_match.lua
    python3 tools/arcade_sync.py ps2.txt arcade.txt

inputs.txt is tools/replay_inputs.py's export of the card's replay; ps2.txt and ps2_gates.tsv come from a trace disc
playing the card (research/phase55/build_trace_disc.py, tools/replay_check.py). GATE_MATCH is needed by design since
format 64: live play waits for its disc as the retail game does, and the arcade's texture-residency check
(0x0C057A50) takes the PS2's answers. The splits found on the way, each fixed in tools/arcade_sync.lua or by an option:

- Update 16 (rank, an arcade bomb): the recording holds bomb from before Stage 1 with no new press. The script let go
  of the ship's buttons after Start and the replay's hold then pressed bomb again; the arcade's bomb counts frames from
  a press (player +0x261) and fires a held bomb 16 frames after it. The buttons the replay's first update holds now
  stay held from Start (and through the opening, bomb as well as shot).
- Update 251 (script): the arcade's type 13 residency check answers not ready at update 250 in all five arcade runs,
  the PS2's live play ready: GATE_MATCH.
- Update 976 (enemy +0x98): START_ROWS with tools/boot_residue.py's residue, the boot copy RNG ARCADE starts from.
- Update 1,365 (two bullets cancelled an update early): a type C bomb's homing shots (0x50 shots, arcade 0x0C06A020)
  keep their slot's last target +0x46 until they pick one (0x0C065950). The attract demo's bomb left 0xC0 (none) in
  the arcade's slots, the PS2 starts at 0 (enemy 0), so the arcade scanned from the global cursor and picked other
  enemies. CLEAR_FREE now also zeroes the free 0x50 shots.
- Update 13,902 (a bullet an update early on the PS2): an enemy's fire (caller 0x0C092750) runs on even values of the
  frame counter 0x0C286298, which counts every refresh since boot. MATCH_TICK set the gameplay tick but not this
  counter, so its parity depended on how long MAME's boot took (MAME with -debug started a frame earlier and matched
  by chance). MATCH_TICK now also writes the replay's frames0 - 1 (the counter before the first update; the header's
  frames0 is after it, as tools/mame_to_replay.py writes an arcade run's + 1).

Also fixed in the script (regressions from 9776ed8): a continue's coin was scheduled after coin_pulse had run for the
frame, so no coin went in and the run ended at the first continue (run 7's round trip stopped at 6,699); and a
continue's frame gap was dropped at the death's own update (`>=`), since a continue's gap belongs to the update
before it. Runs 6 and 7's round trips (their converted replays fed back into MAME) give the same rows as before
those commits.

Run 9 (format 62) cannot be checked this way: its own playback parts at update 6,113 (format 63's fix), so there is
no full PS2 trace of it.


## Format 1019 (the merge): the Arcade checks (2026-12-11)

The merged build (`claude/kind-darwin-wx2mu8` e88302d, format 1019), checked in the Arcade session:

- **Conversion.** The merged `tools/mame_to_replay.py` with each run's own options (run 1 `--frames0 1190`, runs 4
  and 5 `--players-from` the type D card, every run `--arcade-start`) writes REPLAY.DAT byte for byte as format 64's,
  apart from the format word and its checksum (runs 1, 4, 5, 6, 7).
- **Runs 6, 7, 1, 4, 5 play to the end** on a merged trace disc (played 13,202, 22,630, 29,927, 35,611, 88,655 of
  the same; end OK). Every row column matches at every update as at 64 (run 1's free-rank trace 0x10 from 26,011, as
  before); the players pool only at the continues, as before; shots, enemies, bullets, effects and shotsc the same
  throughout. MAME rows remade with the merged `tools/mame_rows.lua` are identical to the old ones.
- **The items pool now differs in stretches, a trace artefact.** The merge made `tools/pool_state.py` and the
  writers fingerprint 320 item records (both games loop 320) instead of 256. With the arcade pools remade at 320 the
  live counts agree at every update; the records that differ are in slots 256..319. Run 6 update 862 (dumped whole on
  both machines): slot 256 holds a kind 0x10 record whose +0x34 is an arcade program address (0x0C19141C) where the
  PS2 has 0; position, colour and the +0x40 timer match. +0x34 is in the items fingerprint (it is a value in slots
  0..255, 0 in run 6's kind 4 item). So the top 64 slots need +0x34 left out (or the kind 0x10 records read
  differently) before items can be compared there; slots 0..255 matched throughout at 64 and the game code under
  Arcade did not change in the merge. Open (tools only, no replay format).
- **Live recordings replay themselves** (release-equivalent image with RPL_TEST_CHECK_EVERY=1 and
  RPL_TEST_INVINCIBLE, recorded in PCSX2 with `tools/pcsx2_session/liverec.sh`, replayed with fast CDVD): one
  player, 10,566 of 10,566 checks; two players (P2 joining in the opening), 15,566 of 15,566; 0 gates unmatched.
  The end checkpoint differs as always (the recording is read from RAM mid-game).
- **Run 10 in MAME** (the recipe in "Run 10 in MAME", the merged `tools/arcade_sync.lua` and
  `research/phase53/arcade_gate_match.lua`, the same PS2 trace): the arcade rows are byte-identical to format 64's
  run, so it still matches to its end (differences only on the continue rows).

## Run 11: the last continue screen (converter fix, no format change, 2026-12-11)

Run 11 (the user's MAME run, P1, 49,167 frames; files in the scratch folder `run8/`, a misnomer) matched the PS2 at
every row column to update 45,420, in Stage 5 (the log's scene is the stage + 1: scene 6 is Stage 5). At 45,421 the
PS2 continued and the arcade went to GAME OVER. The user: the run ended at a game over in Stage 5, the countdown
running out.

What the arcade did on that screen (refreshes 48,717..48,912; the MAME playback with a save state at 48,860):
- **Coins.** The coin check (0x0C04F000, once a refresh, one state machine per slot at 0x0C392E00) counts the
  refreshes a coin is held (0x0C395084) and takes it on release only if that count is 8 or less; 16 or more also
  sets a coin error (0x0C283748). The credit (0x0C26C878, at most 9) goes up the refresh after the release. The
  user's three coins were held 9, 10 and 7 refreshes: the first two did not count. All 12 coins in run 11 fit the
  rule (every press of 8 or fewer counted, every one of 9 or more did not; the two-coin continues in Stages 3 and 4
  were a long press, then a short one). `tools/arcade_sync.lua` holds its coins for 8, the most that counts.
- **The countdown.** The continue countdown 0x0C392E0C (refreshes) runs out at 48,896 and the game goes to GAME OVER
  (0x0C283750 = 1, 480 refreshes on 0x0C286748) with the gameplay tick still held. A Start with no credit only takes
  61 refreshes off the countdown (0x0C05DFA0, while more than 180 are left). The third coin counted at 48,901, after
  the end; the Start at 48,911 then set the title timer (tick 1200), not a continue (the same from the save state
  with the Start at 48,905).
- **The PS2** has no coins: the converter passed every new Start on a held screen, and the PS2 continued on the
  first, at 48,795 (no credit on the arcade).

Fix (`tools/mame_to_replay.py` start_kept): a held screen of 30+ refreshes passes only the Start the arcade acted on,
the last new press on the screen or on the refresh that ends it, and only when play goes on after it (the next
refresh is the held tick + 1 in the same scene). The arcade's own outcome is read from the log, so coins, credits and
the countdown need no model. Against the old rule, on every run log here: runs 4, 6 and 7 give the same Starts on
both sides; runs 1, 2, 3 and 5 drop only presses on screens that never continued (the game over or name entry at the
end of each log, and P2's press in run 3's attract before the game), so their replays change only after the last
update of play; run 11 drops the three presses on its last screen and keeps the seven continues.

Run 11 replayed with the fix (the same trace disc): every row column (seed, scene, tick, x, y, score, enemies,
bullets, types, rank, scroll) matches at all 45,420 common updates, through the GAME OVER. The PS2 stops there
(played 45,421 of 45,675: the converter also counts the 254 ticks of the arcade's title timer after the game over,
which a replay cannot reach). Pools as before: players only at the continues; items the known artefact; bullets
from 3,754 with equal live counts (open).

## Run 12: Extended mode, player 2 (converter: the mode; first split in scene 8, 2026-12-12)

Run 12 (the user's MAME run, side 2, type D, 89,105 frames, 9 continues) was played in EXTENDED (Down+Start; the
arcade's two loops). Run 11 was too: both held Down on the frame of the game's Start. The converter wrote the
template's difficulty (NORMAL); it now takes the mode from the stick on that frame (Up HARDER, Down EXTENDED) into
the header's difficulty word, which playback picks in the GAME START submenu (`mame_to_replay.py` game_mode). The
`.inp` played in MAME (`-nodrc`, empty NVRAM) gives the log's seed and tick at all 83,850 updates.

With EXTENDED, every row column matches through Stages 1-6 (scenes 2-7) and the continues, to update 77,214. Scene 8
(Extended's section after Stage 6) starts at update 76,978, and the enemies pool parts from 76,979 (dumped whole:
mame_rows.lua POOLS_DUMP and RPL_XTRACE_POOLS_AT 76,978..76,980 and 77,214). Slots 2, 8 and 10 (type 0x14, the Stage
6 boss's side parts) and their parts 6, 9, 11 (type 0x10) are still live from Stage 6. On the arcade they go on
running: the script pointer +0x18 and counter +0x0C step every update and the position +0x24/+0x28 moves by the
velocity +0x2C/+0x30. On the PS2 they stand still from the first update of scene 8 (+0x18, +0x0C, +0x24/+0x28, +0x50
unchanged), and by 77,214 they are elsewhere. The player's y parts at 77,215 and the seed at 77,222. In a NORMAL game
the ending follows Stage 6, so this path never ran.

The cause: every RNG ARCADE rule, SLOWDOWN ARCADE and the arcade background counts were gated on scenes 2-7, so all
of them switched off when loop 2 began. The parts' y +0x28 is negative, and the port's window test in handler 0x0C
(0x0018D3D4, which RNG ARCADE removes in scenes 2-7: format 26) came back and skipped them. Format 1020
(`ps2/hooks/arcade_scene.h`): with DIFFICULTY 2, scenes 8-13 play as Stages 1-6 under every arcade rule; the slowdown
origin key keeps a loop-2 bit so Stage 6's texture stream starts again in loop 2.

Run 12 at format 1020 (`$S/run12e`): played 83,850 of 83,850 to its end, and every row column (seed, scene, tick, x,
y, score, enemies, bullets, types, rank, scroll) matches at all 83,849 common updates, through both loops. Pools:
shots, enemies, bullets, effects the same throughout; players differ only at the 7 continues as before; items show the
known stretches (from 2,554).

Run 11 (also EXTENDED, side 1; it ends at a game over in Stage 5) at format 1020 (`$S/run11e`): as before, every row
column matches at all 45,420 common updates through its game over (the PS2 plays 45,421 of 45,675; the rest are the
arcade's title ticks after it).

## Run 13: two players (converter: joins in play; format 1024: a join's bomb pieces; plays to its end, 2026-12-13)

Run 13 (the user's MAME run, 25,617 frames, NORMAL, Stages 1-2) is a two-player game: player 2 starts it (a coin in
the second slot, 0x08, counted nothing, so player 1's Start at 5,645 had no credit); player 1 joins in Stage 1 at
frame 6,182 after a coin; player 2 runs out at 11,233, presses Start twice with no credit, continues at 12,319 after
two coins, and is out for good at 15,643; player 1's game over ends the log. No held screen marks these joins, so
`tools/mame_players.lua` (a fourth arcade pass in run_pipeline.py) logs each player's record word per frame
(0xDC000000 playing, 0xE0000000 dying, 0xA0000000 respawning, 0 out), and `tools/mame_to_replay.py` with
`--players` writes a two-player replay: both pads and both input words per update, the start state with each player in
play at Stage 1 (here player 2; player 1's record zero but for its boot position), START_SIDE and the mode from the
player in play at the start.

The arcade's join (0x0C05AFF0) reads Start from the port on the frame the record comes in; the player's input bytes
show Start only from the next frame, held and never pressed. The PS2's join (0x0012C5C8: a side whose record word is 0
with Start in its pressed word +0x24E) never saw it, so the first conversion's player 1 never joined (split at 273).
The converter now gives an in-play join the port's press, as a PS2 recording would: Start in the pad block while the
port holds it, held and pressed in the input words of the update that holds the press (`joins`). A press the arcade
took nothing for (no credit) is left out. With that, both joins play on the PS2, and every row column matches to
update 13,999 (the players pool differs only at the continue's update, 6,410).

At update 14,000 the PS2 turns one bullet into a rose (+100 to player 1's score) that the arcade leaves flying: the
PS2 has a player 1 0x50 shot of type 9 (16 updates, from the ship's position) the arcade did not fire, and the
cancel comes from it. Type 9 shots are common in the run and both machines fire most of them alike; five do not
match (1,941 and 9,313 arcade only; 3,409, 11,433 and 13,985 PS2 only). Runs 11 and 12 (one player) have none that
differ. The shot at 13,985 starts from a kind 0x10, type 8 record in the items pool's top slots (slot 258, live on
the PS2 only through 13,015..14,439, 24 px right of and 16 px below the ship). That record is made by an enemy's death
(the PS2's 0x001941F0, subtype 8: 0x001301A0(8, x + 4.0, y, the enemy's layer +0xB0), the arcade's 0x0C06CE70), when
the enemy's background layer (0x00470A40 + layer * 0x54; arcade 0x0C26CAE0 + layer * 76) has flag 0x10. The enemies
pool matches throughout, so the open question is why the arcade made no record at that kill: the layer's flag, or the
kill itself. Next: dump both machines at update 13,015.

**Cause and fix (format 1024).** That reading was wrong: the 13,015..14,439 items stretch is only the top slots' known
+0x34 difference, and the record at slot 258 is new at 13,985, the update of the shot. Both come from a bomb piece:
player 1 picks up its 40th (the pickup 0x0012F400: below 39 a piece adds one; at 40 a bomb, pieces back to 0, the
flash 0x00130040 and the type-9 shot, or with 4 bombs held pieces stay at 40). The two machines held different
counts: the arcade 4 bombs and 19 pieces, the PS2 3 bombs and 39, i.e. the PS2 was 20 pieces short. A per-frame log
of +0x254..+0x257 on the arcade (shot level, -, bombs, pieces) shows where: player 1 joins at frame 6,182 with 20
pieces. The arcade's join 0x0C05AFF0 clears the four bytes and then, on every path of its switch on +0x24C, calls the
spawn 0x0C05B260, which adds 20 (40 make a bomb; at 4 bombs it stops at 40). The PS2's set-up adds the same 20, but
format 55's join_pieces took them back at a player's first spawn, and a join in play is a first spawn. All five
unmatched type-9 shots are that 20: the arcade's 40th piece at 1,941 and 9,313, the PS2's at 3,409, 11,433 and 13,985.
join_pieces now leaves the 20 when the other player is in play (its record word nonzero); a game's start and a
one-player game are unchanged. (Runs 12 and 13 show the arcade's game start keeping 20 as well, through the start
record the converter copies; why run 4's start had 0 is not settled.)

Run 13 at format 1024: every row column matches at all 17,582 updates the arcade played (to player 1's game over;
the card's last 27 updates are the countdown after it, as with run 11). Pools: players differ only at 273 and 6,410
(the join's and the continue's update history), items only in the known top-slot stretches, everything else the same
throughout.

## Runs 12 and 13: SLOWDOWN ARCADE against the timed arcade (format 1024, 2026-12-13)

The user's runs were recorded under `-nodrc` (the interpreter, whose timing is far off: phase 51), so the slowdown is
measured as for runs 4 and 5: the probed MAME master (`50a26b44`, research/phase51 + phase54 patches) under `-drc`
plays each PS2 playback's exported inputs in lockstep (`research/phase51/features2.lua` over `tools/arcade_sync.lua`,
`START_ROWS` from the run's rows, `CLEAR_FREE`, `CLEAR_P2`, `MATCH_TICK`, `FRAMES_ADDR`; joins and continues from the
replay's own gaps and Start presses, no `CONTINUES` file), against the PS2's SLOWDOWN ARCADE predictions from a
`--define SLOWDOWN_TRACE` trace disc (`run/slowdown.txt`). Run 12 is Extended: `arcade_sync.lua START_STICK=down`
holds Down over the game's Start, as the arcade picks the mode. The timed arcade stays the PS2 game in both runs
(seed, scene, tick, enemies and bullets at every update; x and score differ only on the nine continue updates of run
12; rank runs one time-creep step apart from the first slowdown the recording did not have, as before).

`slowdown_compare.py` now numbers the second loop's predictions as the rows do (format 1020 records scenes 8-13 as
2-7).

| Run | Scene | Updates | Agreement | Held PS2 / arcade / both | Arcade events matched, PS2 extra | Cost error | Bias |
| --- | --- | ---: | ---: | --- | --- | ---: | ---: |
| 12 | 2 (Stage 1) | 8,936 | 100.00% | 0 / 0 / 0 | - | 0.432 ms | -0.151 |
| 12 | 3 (Stage 2) | 11,744 | 99.77% | 43 / 28 / 22 | 4 of 7, 0 | 0.736 ms | -0.161 |
| 12 | 4 (Stage 3) | 10,005 | 97.72% | 537 / 455 / 382 | 10 of 16, 3 | 0.827 ms | +0.225 |
| 12 | 5 (Stage 4) | 16,936 | 99.36% | 90 / 119 / 50 | 7 of 10, 2 | 0.450 ms | +0.198 |
| 12 | 6 (Stage 5) | 12,433 | 98.60% | 301 / 265 / 196 | 12 of 15, 2 | 0.672 ms | -0.091 |
| 12 | 7 (Stage 6) | 16,885 | 99.28% | 97 / 90 / 33 | 9 of 17, 7 | 0.869 ms | +0.214 |
| 12 | 8 (loop 2, Stage 1) | 6,866 | 99.56% | 58 / 78 / 53 | 2 of 3, 1 | 0.607 ms | -0.504 |
| 12 | all | 83,805 | **99.18%** | 1,126 / 1,035 / 736 | 44 of 68, 15 | 0.663 ms | +0.017 |
| 13 | 2 (Stage 1) | 8,628 | 99.65% | 210 / 202 / 191 | 6 of 6, 1 | 0.682 ms | -0.490 |
| 13 | 3 (Stage 2) | 8,941 | 99.62% | 77 / 83 / 63 | 6 of 10, 0 | 0.690 ms | -0.439 |
| 13 | all | 17,569 | **99.64%** | 287 / 285 / 254 | 12 of 16, 1 | 0.686 ms | -0.464 |

In time: run 12 holds 18.8 s on the PS2 against 17.3 s on the arcade over 23 minutes of play; run 13 4.8 s on both.
Stage 3 is again the weak stage and over-predicts (+0.23 ms, 537 held against 455), as in run 4; Stage 6's holds are
short and scattered (33 of 97 the same). The two-player run 13 under-predicts its costs by half a millisecond but
holds as often as the arcade (its extra hitboxes and shots near the deadline). Update 867 of run 13: the PS2
predicted 17.9 ms where the arcade measured 11.2 (three holds, the largest single miss). No model change: these are
two more held-out sources for the next refit (`research/phase56/cost_study.py`; the arcade counts are in
`fit/qrun12_feat.csv`, `fit/qrun13_feat.csv`).

```sh
EV=irq:0c392964:0,setup:0c27dc4c:0,update:0c392e04:0,list:0c283c94:0,submit:18000004:0,tick:0c21f880:0
START_STICK=down IBARA_PROBE_EVENTS=$EV FIXTURE=tools/arcade_sync.lua IBARA_PROBE=$F/prun12_probe.txt \
  FEATURES=$F/qrun12_feat.csv AREA=$F/prun12.csv START_ROWS=$S/run12/arc_rows.txt CLEAR_FREE=1 CLEAR_P2=1 MATCH_TICK=1 \
  FRAMES_ADDR=0x0C286298 REPLAY=$R/x/run/inputs.txt OUT=$F/arc_run12.txt cv1k-probe ibara -drc -rompath ROMS \
  -nvram_directory EMPTY -cfg_directory EMPTY -noreadconfig -noplugins -video none -sound none -nothrottle \
  -skip_gameinfo -autoboot_delay 0 -autoboot_script research/phase51/features2.lua
python3 tools/arcade_sync.py $R/x/run/ps2.txt $F/arc_run12.txt      # still the PS2 game?
python3 research/phase51/probe_costs.py $F/prun12_probe.txt $F/prun12_costs.csv
python3 research/phase54/slowdown_compare.py $R/x/run/ps2.txt $R/x/run/slowdown.txt $F/arc_run12.txt $F/prun12_costs.csv
```
(`$R`: a playback of the run's card on a trace disc built with `--define SLOWDOWN_TRACE` as well.)

## Run 14 in MAME: a live PS2 recording at format 1024 matches the arcade to the end (2026-12-14)

The user's card (two replays; only the Arcade one checked, as asked): `BISLPM-66301RA2612140348`, format 1024,
30,416 updates, one player, Stages 1-3, two continues. Its own playback on the trace disc plays 30,416 of 30,416 to
a matching end (59 checkpoints). MAME 0.289's `ibara` then plays its inputs in lockstep with every row column
matching at every update (seed, scene, tick, y, enemies, bullets, types, scroll throughout), except x and score on
the two continues' own updates (20,088 and 25,018, sampled either side of the press, as run 10) and rank on those two
and five updates at 28,606..28,614 (MAME's slowdown frames: the rank sample comes before that frame's time creep and
is back the next update).

Three options were needed, all for the PS2's live loading, which the arcade does not have:

- `FF08_MATCH=1` (default on only for Black Label): the recording waits on its disc at each stage's opening (FF27:
  Stage 1 updates 5..463, Stage 2 10,585..11,241, Stage 3 likewise); the arcade's FF08 is held to the PS2's.
- `PS2_ROWS=ps2.txt` (new, `research/phase53/arcade_gate_match.lua`): the hold assumed the PS2 runs FF08 and the next
  command in one update, which it does only in a stage's first 512 updates, while the loader fade runs its second
  script pass (format 49). Stage 2's FF08 came at its update 667 here, one command an update, so the arcade ran a
  step ahead from 11,249. With the PS2's rows the FF08 is released so that both reach the record three commands on
  (FF06) on the same update.
- `BOSS_WAIT=100` (default on only for Black Label): the PS2 spawns a boss after 100 not-ready residency answers
  (type 56 at 18,095..18,194, type 57 at 29,551..29,650); without it the arcade, given those answers, waited on.

```sh
python3 tools/boot_residue.py ibara.zip residue.txt
BOSS_WAIT=100 FF08_MATCH=1 PS2_ROWS=ps2.txt START_ROWS=residue.txt GATE_MATCH=gates.tsv REPLAY=inputs.txt \
  OUT=arcade.txt CLEAR_P2=1 CLEAR_FREE=1 MATCH_TICK=1 mame ibara -nodrc -nothrottle -video none -sound none \
  -skip_gameinfo -noreadconfig -cfg_directory EMPTY -nvram_directory EMPTY -nonvram_save -autoboot_delay 0 \
  -autoboot_script research/phase53/arcade_gate_match.lua
python3 tools/arcade_sync.py ps2.txt arcade.txt
```
(ps2.txt, gates.tsv, inputs.txt: `research/phase55/run_export.py` of the card's playback on a trace disc.)

## Noir session (branch `claude/kind-darwin-wx2mu8`, 2026-12-08): Black Label runs

The second session's work: Noir against MAME's Black Label (`ibarablk`), the same method. Everything is in
research/noir/README.md. Shared files touched: tools/mame_rows.lua (set-aware; the ibara rows, pools and table are
unchanged, checked by the tests), tools/mame_to_replay.py (a `# set ibarablk` log makes a Noir replay; a replay longer
than the template's file now grows it on the card), research/phase56/run_pipeline.py (Noir from the log's set line).
No hook change and no new replay format yet; this branch's formats will be numbered 1001, 1002, ...

## Run 15: the user's r10 plays to its end (format 1027, 2026-12-15)

Run 15 (the user's MAME run "r10", 0.289 `-nodrc`, empty NVRAM, 17,920 frames, NORMAL): player 1 alone, type A,
Stages 1 and 2, one continue in Stage 2 (frame 14,291), quit in Stage 2. `run_pipeline.py --nodrc --empty-nvram`:
15,159 updates (128 frames without an update), end OK, 29 checks, 68 loader gates unmatched (as every converted run).
Every row column (seed, scene, tick, x, y, score, enemy and bullet counts, types, rank, scroll) matches at all 15,158
compared updates. Pools: players differ only at 12,365 (the continue's update history, as runs 5, 12 and 13), items
only in the known top-slot stretches (slots 256..319, the +0x34 trace artefact above), everything else the same
throughout. No change needed.

## Runs 19-22 play to their end (format 1027, 2026-12-16)

Four more MAME 0.289 runs (`-nodrc`, empty nvram), Stage 1-2 games: run 19 (side 1, 12,591 updates), runs 20-22
(side 2; 12,886, 18,210 and 16,564 updates). Each card plays to its end in PCSX2 (end OK, every checkpoint matched)
and all 11 row columns match the arcade at every update. The only pool difference is the items pool with equal live
counts, the known top-slot `+0x34` trace artefact. Together with runs 1, 4-7, 11-13 and 15-18 (re-checked at
format 1027 on 2026-12-15), all 16 fit on one card with about 5 MB free.

Run 23 (2026-12-17, side 2, 17,964 updates): plays to its end, all 11 row columns match; items pool only (equal live
counts, the known top-slot artefact). 17 replays on one card, 4.8 MB free.
