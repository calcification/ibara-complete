# Replay format 4: loader gates and the Stage 1 start

Format 3 fixed Noir's late slip (the target search cursor) but every
Noir playback still split early, and Arcade split too once its replays
were recorded after another game. Format 4 removes the remaining causes
found in PCSX2 2.8.2. Each fix below was found with the trace build
described at the end.

## Loader gates

The disc and texture loaders run beside the game, so the number of
updates a load takes changes from run to run. A few game decisions
read the loader. Every one found goes through one of these:

| Kind | Code | Question |
| --- | --- | --- |
| 0 `G_RES` | 0x00135D70(type), called by every enemy factory (53 sites) | Are the type's textures resident? A miss queues them; the factory spawns nothing. |
| 1 `G_BG` | script FF08, 0x00114E20 | Are the background layers' textures resident? |
| 2 `G_QUEUE` | script FF27, 0x00114820 | Is the texture queue (0x00448700) empty? |
| 3 `G_QUEUES` | script FF28, 0x001147E0 | Are the disc (0x00447F00) and texture queues empty? |
| 4 `G_REQ` / 5 `G_REQ2` | script FF0C 0x00114B40, FF10 0x00114B20 | Queue a texture group; 0 when the loader has no room. |

The stage script interpreter (0x00115620, table 0x001EAC10 indexed by
the command's low byte) runs a command again at the next update when
it returns 0. The other script commands and the remaining readers of
the queues (the loader itself, the frontend at 0x001CF168) do not decide
gameplay.

FF27 and FF28 also set 0x00338F40 ($gp-28080). While it is set, the main
state machine (0x00113400) calls 0x0013BFA0 before the game loop every
frame; once the queues are empty, that routine runs the stage script
itself, between two updates. So the Stage 1 FF27 wait usually ends
outside an update (Codex's note that "the draw path can also call the
stage interpreter"). These checks count as well.

The recorder keeps every answer, in order, from the replay's start.
Answers given between updates belong to the update before them: the
stream writes an update's fields one update late, after its list. An
update with checks is preceded by `0x81`, a count byte and the checks
(u16: kind << 12 | argument << 1 | result).

Playback hands the game the recorded answer for each check. A check
that comes true early answers 0 until its recorded update. Before an
update whose recorded checks came true, `rpl_may_update` evaluates
them (kinds 0–3; the queue requests move the script cursor and are not
evaluated ahead). If one is still false, the game takes the retail
draw-only path at 0x0012E1EC for that frame: the loaders run, the input
and the stage clock wait. Checks during a hold answer 0. A hold gives
up after 600 passes (10 seconds) and plays on.

Typical Noir run: 342 failed FF27 checks, 80 residency checks, 5 queue
requests; playback held 5 frames, every check matched.

## Stage 1 start for every mode

A replay now starts at Stage 1's first update (scene 2) in every mode
except Practice. Arcade and Arrange spend about 200 updates in an
opening scene first, and the stage byte (0x00338E9C) is left over from
the previous game: 0 after boot, the last stage after a game. With 1
left over, the opening's first update runs the stage script at once.
Format 3 did this for Noir only. Practice starts at the game's first
update, as before.

## Start state

At the start point both the recorder and the player run the K62 clean
start (`game_start_reset`): shots, the 0x34-byte shot pool after the pod records (0x0044C9C0, 160
records, pod shots from 0x0044D6C0),
bullets, items, the XTC phase and the boss-cancel tracker. The player is
usually firing as the select screen or opening hands over; the shots in
flight would otherwise exist only in the recording.

The header adds, after format 3's cursor and tick:

* `shot0[4]`: 0x00338F48–0x00338F54. 0x00338F4C counts how long shot has
  been held (0–8) and sets the auto-fire rate at 0x0013B484. The game
  zeroes these at a game's start, but by Stage 1 shot is often held.
  Without it the first shots came 6 updates late and every random
  number after them was shifted.
* `pods0[72]`: the six pod records at 0x0044C8A0 (position, heading,
  target). Playback skips the select screen, so the pods are elsewhere.
* `bg0[168]`: the eight background layer slots at 0x00470A40 (84 bytes
  each), set up and moved during the opening and the select screen.
* `camera0`: 0x00338DD4, the horizontal camera. Stage init sets
  0x01880000 (0x001159D0) and 0x0013BA60 moves it with the player, so it
  had already moved in the recording. Ground enemies are placed against
  it: without it the type-76 parts spawned 2.5 pixels apart, and some
  runs later split when a shot landed an update early.

Formats 2 and 3 still load and play as before.

## Results (PCSX2 2.8.2, release REPLAY menu, real memory card)

Per-update checkpoints (score, seed, scene and tick) over the whole run:

| Mode | Updates | Matching |
| --- | ---: | --- |
| Noir | 2,209 | all, end state matches |
| Noir | 2,257 | all, end state matches |
| Noir | 1,903 | to update 1,048 (before the shot pool, background and camera were added) |
| Arcade | 1,871 | all, end state matches |
| Arrange | 2,593 | end state matches |
| Noir, final build | 1,923 / 1,881 / 1,923 | all; every pool hash (players, pods, shots, enemies, bullets, effects, background) matches at every update |
| Arcade, final build | 2,345 | all; every pool hash matches |

Before format 4 the same Noir test split at update 1 or 2, and the
format 3 build at update 1.

## Trace build

`RPL_TRACE` with `RPL_CK_EVERY=1u` writes a checkpoint per update
(recording 0x01EA0000, playback 0x01EB0000). `RPL_TRACE` also logs
every gate check (0x01EC0000 / 0x01EC8000). `RPL_RNG_TRACE` with the
patch `(0x00111050, 0x0C0580C4, "jal", "rpl_rng_entry")` logs every RNG
advance with its caller (0x01ED0000 / 0x01EE0000). `RPL_HP_TRACE` keeps
each enemy slot's HP per update while recording and stores the first
difference found during playback at 0x016F0000. `RPL_HASH_TRACE` hashes
eight pools per update (recording 0x01650000, playback 0x01660000);
`RPL_POOL_AT=n` copies the enemy pool for updates n..n+3. `RPL_TRACE`
also copies the player area and the globals 0x00338B00..0x00339600 after
the start state (0x016E8000.. / 0x016EC000..).

## Replay buffer location (K67)

The game's stage data grows up from about 0x00980000 and reached
0x01740000 at Stage 4 in PCSX2. The replay buffer was at 0x01700000
(K63–K66): Stage 4's load overwrote it, and the recorder's per-update
header writes corrupted the loaded data. The game froze on a black
screen after the Stage 3 boss (the user's hardware report, reproduced in
PCSX2 with a `LIVES_TEST` build in Noir Practice). The buffer is now at
0x01D00000, 1.5 MB up to the memory card buffers at 0x01E80000. The
trace switches above still use 0x01650000–0x016F0000 and are Stage 1
tools only.

## Extra queue polls on faster playback

A format 8 Noir replay recorded on PS2 lost sync during the Stage 1
texture wait when played on PCSX2. Its checksum and input stream were
valid. In the trace, FF27 returned the recorded busy result. An extra
call in the same update then fell through to the live ready result
because the recorded answer had already been consumed. The stage
script advanced before the recorded ready event.

The replay gate now repeats a recorded busy answer for extra FF27 or
FF28 polls in the same update. There is also a separate ready branch
at `0x0013C050` in the native pre-update loader poll. During playback,
its ready result is kept busy if the current update's last recorded
check for that queue was busy. This prevents the native poll from
decaying the transition timer or clearing the loading flag early.
Live readiness still has to pass before that native branch can advance.

The same card save went through the native Replay menu in PCSX2 2.8.2.
The unmodified build stopped at update 5,862 in Stage 1. The corrected
trace build and the patcher output both reached all 12,244 updates
and Stage 2. Both matched the saved score, RNG and stage tick at the
start of the final update, with zero unmatched loader checks and zero
stream errors. The file format is
unchanged. Replaying the same file on original PS2 hardware remains
the hardware check.

## RAM map (K80 test, 1 December 2026)

A `RAM_CANARY` build (kuro.c) writes an address-keyed pattern over the RAM gaps at the first frontend frame;
`tools/ram_canary.py` reports which blocks a savestate shows overwritten. One Noir game from Stage 1 with
`LIVES_TEST`, a state every 4 minutes for 64 minutes (Stages 1–6, the ending, attract, title, a 2P game):

| Range | Written by |
| --- | --- |
| below 0x017DA000 | the game's stage data; Stage 4 reached 0x01740000, Stage 6 0x017DA000 |
| 0x017DA000–0x01D00000 | nothing |
| 0x01D00000–0x01D81739 | the replay stream (134,061 updates, 528 KB, format 8) |
| 0x01D81739–0x01E80000 | nothing |
| 0x01EA0000–0x01F00000 | nothing |

The replay buffer (0x01D00000, 1.5 MB) has about three times a full run's stream. The test traces moved to
`TRACE_LO` = 0x01900000 (0x000A00C4 bytes), 1.1 MB above the Stage 6 peak; the RPL_TRACE areas at
0x01EA0000–0x01EFFFFF stay. Not covered: Arcade and Arrange stage data (same stages, retail assets) and the Black
Label ending variants.

## Frames without an update (format 9, K84)

The main loop skips the game update on some frames (0x0012E1E4): CONTINUE's countdown, the pause menu, and single
frames during heavy action. Their input never reached the per-update fields, so a replay with a continue stopped at
the CONTINUE screen (the user's 84,618-update Arcade run, at update 3,176). The pause menu reads the pad block
(0x00341FA0; rebuilt from the controller by 0x0010DDF0 before our pad hook) directly. Format 9 records the six pad
block words of each frame that did not reach the update hook, as runs ahead of the next update (op 0x82), and
playback writes them back on the frames after the previous update. Loader holds reach the update hook, so they never
consume these frames. The buffers sit at 0x01CF0000 (RAM map). A test run had 379 such gaps, mostly single frames.

## Checkpoints (format 10, K85)

Every 512 updates the record carries the state at the start of that update (op 0x83: u32 score, RNG seed,
scene << 24 | stage tick), as the header's end checkpoint does for the last update. Playback compares each one and
keeps the first mismatch (rpl_stat[4] update + 1, [5] which values, [6] checkpoints matched);
`tools/replay_check.py` reports them. A recording made on original hardware therefore says where it first went wrong
in PCSX2. Cost: 13 bytes per 512 updates (about 2 KB for a full run).

## Pauses in playback (K86)

A recorded pause opens the retail pause menu (0x00128E10, called from 0x0012E778 while the pause byte 0x00338F10 is
set) on the frames after the update that saw Start. Every recorded pause ends in a resume: a restart or a return to the
menu ends the recording. During playback `rpl_pause_menu` therefore clears the pause byte and the menu state
(0x00338B34) at once and answers 0, so the update runs in that frame, as it did on the recorded frame that closed the
menu, and the next update's decode drops the gap frames the menu used. The pause sound still plays; the menu is never
drawn. From the first skipped pause on, the replay overlay reads "REPLAY  <MODE> P" for the rest of the playback.
The Noir ship select (also run through the pause path) is left alone. The continue+pause card (two Arcade
replays, format 9) still plays both to a matching end.

## Boss-clear roses (format 11, K86)

Black Label turns each bullet root a boss clear erases into a small rose (research/phase17/BOSS_CANCEL_ROSES.md,
ps2/hooks/bl_boss_roses.c). The roses change score and rank after every boss and midboss, so a recording keeps the rules
it was made with: format 11 replays clear with roses, and formats 2–10 clear without them (`rpl_boss_roses`).
