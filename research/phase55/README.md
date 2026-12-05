# Phase 55: a whole Arcade run against MAME (Claude, 4 December 2026)

The run is the N1 card (`BISLPM-66301RA2612041351`): replay format 28, 86,180 updates, score 365,499, all six stages
of Arcade under GAME LOGIC ARCADE and SLOWDOWN ARCADE. It plays to its end on the format-29 and format-30 discs. The aim was to find
every place where the PS2's game or its slowdown differs from the arcade's on the same inputs, stage by stage.

## How a whole run is compared

1. `build_trace_disc.py`: research/phase53's trace disc with `RPL_XTRACE_RING`. The lockstep rows, the loader
   gates and SLOWDOWN ARCADE's predictions are written to rings rather than fixed tables, so a single playback holds
   the whole run. `--bg-trace` also counts the background-event interpreter's calls (see below).
2. `tools/replay_check.py --keep --poll N`: plays the card and keeps every polled savestate.
3. `run_export.py OUT STATE.p2s ...`: reads the rings from those savestates in order. It writes the whole run, then
   Stage 1 from update 0 and a research/phase53 entry fixture for each of Stages 2 to 6.
4. MAME from each stage's entry (Stage 1 with `tools/arcade_sync.lua`, the others with
   research/phase53/arcade_gate_match.lua). `sync_spans.py` then lists where each group of fields splits and where
   it joins again.
5. Where a stage splits, both sides dump their object tables for a few ticks:
   - PS2: `rng_arcade.c` `RNG_ARCADE_DUMP_SMALL` (one window at 0x01AA0000; enemies, list-B shots, players and the
     tick), or `RNG_ARCADE_DUMP_LIST`.
   - MAME: `mame_dump.lua`.

   `compare_dump.py` compares the dumps field by field (`--small` for the small window).
6. `mame_cv1k_probe.patch` is the whole MAME diff in one file: research/phase51's probe, research/phase54's
   recompiler flush, and write events. A probe event `!name:addr:pc` logs `W name pc pr value` for each write to
   `addr`. The reported pc is the instruction after the store.

RAM to avoid with these defines:
- The stage data reaches 0x01650000 from Stage 2. A dump window there stopped the game at update 8032.
- `RNG_ARCADE_TRACE` uses 0x01AA0000 and 0x01AD0000, so `RNG_ARCADE_DUMP_SMALL` refuses to build with it.
- The ring trace uses 0x01900000-0x019F6180.
- In Stage 4 (N1, tick 31221) the `RNG_ARCADE_DUMP_SMALL` window at 0x01AA0000 came back overwritten. It still works in
  Stage 3.

## Finding 1: the stage opening fade ran the background layers twice (format 29)

The PS2's background-event interpreter 0x00115620 runs three things in turn:
- the 16 timed entries at 0x004947E0;
- the 8 layer records (0x00470A40, stride 0x54), one record per layer per pass;
- the main script, one command per call.

The arcade's interpreter 0x0C060D90 has the same structure. The arcade calls it once per update. The PS2 calls it
from the main update and again from the stage opening fade 0x0013BFA0 (at 0x0013C0A4), so during the fade's 30
updates it runs twice.

The second call is in the port for a reason: the PS2's opening scripts have more commands than the arcade's. Stage 1
has six commands from 0x001EB03E against the arcade's three from 0x0C1EEFDC, and the second pass lets the script
catch up. But the second pass also ran the layer records again, so the enemies a layer spawns appeared early. On N1
Stage 1, the first split under `-nodrc` was at update 470.

**Format 29:** under GAME LOGIC ARCADE, the fade's call goes to `fade_bg_main` instead (`rng_arcade.c`). It runs the
interpreter's prologue and then jumps to the main-script part at 0x001157F0. The fade keeps its catch-up steps, and
the timed entries and layer records run once an update, as on the arcade. `rpl_bg_single()` in `rpl.c` gates the
change: it is on in live play and when playing format 29 or later. `RPL_TEST_BG_SINGLE` applies it to an older
recording.

An earlier attempt removed the fade's call. That left the PS2's scroll and FF06 command three updates late, and 107
loader gates were unmatched. Running the main script only leaves 4 unmatched gates. Stage 1 checkpoints match
through 6656.

Result on N1 Stage 1:
- **Game:** the first split moved from update 470 to 5784 under `-nodrc`. Under `-drc` with `IBARA_DRC_FLUSH=1`, all
  5781 compared updates match.
- **Slowdown:** over 5288 updates, 100% of updates agree. Neither side held a refresh in that stretch, and the mean
  cost error is 0.48 ms.

## Finding 2: three stage-entry fixture gaps (test only)

These fixes change only research/phase53's stage-entry fixture. None of them is a game change.

| Fix | Why | Effect |
|---|---|---|
| Kind-3 item level 0x0C392D78 (PS2 0x00338E5C) carried over | 0x0C06BA60 raises it, and new kind-3 items take it | N1 Stage 2: 1202 → 1581 |
| `MATCH_TICK=1` (`arcade_sync.lua` and the entry fixture): the arcade's gameplay tick set to the PS2's | The list-B shot collision (PS2 0x0012B2D0, arcade 0x0C05EAA0) checks one player per update by tick parity. With the ticks out of step, a shot hit an enemy an update early. | N1 Stage 4: 344 → 914 |
| The type-75 event counter +0x98 carried over in each enemy slot (`counter3`) | Like +0x9B and +0x9E, the slot's factory does not reset it. Slot 1 had 28 on the PS2 and 19 on the arcade. | N1 Stage 5: 1680 → 2769 (with `MATCH_TICK`) |
| Each pod's formation code carried over (`pod_code`: PS2 player +0x26A + pod, arcade +0x262 + pod) | Code 2 holds a pod at a fixed angle (the pod handlers 0x00134250 and 0x0C066A20, table $gp-32024 on the PS2). N1 enters Stages 3 and 6 with the middle pod on code 2. Without it, the arcade's middle pod followed the stick from 0x30 to 0, and its list-B shots left at angle 8 instead of 6. | N1 Stage 6: 788 → 1928 |
| The turret aim +0x86 carried over in each enemy slot (`aim`) | Type 50 keeps the slot's old aim until its first turn, and its first shot leaves along that aim. N1 Stage 3 slot 2 entered with 0x4000 on the PS2 and 0x2F40 on the arcade. The arcade's shot started left of the enemy, inside the spawner's x bound (0x00124310 / 0x0C0A81B0: x within 0x98 of 0xA8). The PS2's started to the right and was refused. | N1 Stage 3: 791 → 1517 (format 30) |

`MATCH_TICK` is off by default and changes nothing when off.

## Finding 3: the PS2's stage scripts differ from the arcade's (format 30)

The main scripts (PS2 table 0x001EAC10, arcade 0x0C163354) were compared command by command (time, opcode,
arguments). The differences:

| Where | PS2 | Arcade | Effect |
|---|---|---|---|
| Stage 3 opening, 0x001EC9C8 | `FF0C 0033` before the `FF07` at time 0x40 | after the `FF07` group | The PS2's script reaches the time-0x40 command one update later (N1: update 724 against 723), so the timed type-50 spawner fires at 752 instead of 751. This was the Stage 3 split. |
| Stage 3 `FF11` count (0x001ECA42) | 0x0E10 | 0x01E0 | The wait it sets is longer on the PS2. |
| `FF2A`, 12 places | 6 at stage openings, 6 straight after a stage's `FF16` | never used | Each costs the PS2's script one call. The 6 after `FF16` delay the next command by an update. |
| Stage 6 `FF0C 004A` | missing | present | Harmless: the next command waits for scroll 0x480. |
| Late script: `FF1E`, `FF04`/`FF22`, an arcade block of eight `FF0C`s | | | Not investigated. |

**Format 30:** under GAME LOGIC ARCADE (`rng_arcade.c`, gated by `rpl_script_arcade()` in `rpl.c`, test define
`RPL_TEST_SCRIPT_ARCADE`):
- the Stage 3 opening uses the arcade's order;
- the `FF11` count is 0x01E0;
- table entry 0x2A runs `script_ff2a_arcade`. After a stage's `FF16`, it runs the main script again at once, so the
  `FF2A` costs no update.

The patch is undone outside GAME LOGIC ARCADE, and it is left alone while the cursor is inside the Stage 3 opening.

Result: with `RPL_TEST_FORMAT_STAGE=4` (format 30 from Stage 3), N1's Stage 3 first split moved from update 752 to
791. A format-28 recording no longer fits from there (the playback leaves the recording at update 18944), so Stage 3
was compared over its first 1677 updates.

## Slowdown on the matched stretches (MAME `-drc`, `IBARA_DRC_FLUSH=1`)

| Stage | Compared updates | Updates that agree | Held refreshes (PS2 / arcade) | Cost error (mean, bias) |
|---|---|---|---|---|
| 1 | 5288 | 100% | 0 / 0 | 0.48 ms |
| 4 | 834 | 99.76% | 18 / 18 (17 both), 1 event, matched | 0.65 ms, +0.59 |
| 5 | 2172 | 99.86% | 28 / 25 (25 both), 1 event, matched | 0.52 ms, +0.21 |
| 3 | 264 (to the split at 791, format 30) | 100% | 0 / 0 | 0.63 ms, +0.53 |
| 6 | 1353 (to the split at 1928), format 31 | 99.56% (94.60% before) | 77 / 73 (72 both; 4 arcade events, 3 matched, 1 extra PS2 event) | 0.57 ms, +0.15 (1.25, -0.36 before) |

No PS2 hold event appeared without an arcade one.

**Stage 6 was short of the arcade's graphics streaming (fixed in format 31).** The 73 arcade holds all fall on
updates where the arcade's loader 0x0C04FE40 uploads a block, every 7 updates. These updates cost 17-18.5 ms against
the PS2's predicted 10-11 ms. A PC-sampled run (`IBARA_PROBE_SAMPLE=512`) puts 1.3 ms of CPU in 0x0C04FE40 on those
updates only. The rest is the upload itself.

How the arcade streams (MAME, a Lua log of the residency table and the streamer's request word each frame):

- Every texture request on both machines marks the image's slot in a residency table: arcade 0x0C38BC64, PS2
  0x00448F80, 32 x 16 halfwords, `id | 0x8000` while queued. On the arcade the slot then goes `0x4000 | id` while the
  image uploads and `id` once it is resident. The requests are a residency miss (arcade 0x0C057A50 / PS2 0x00135D70,
  which queues each missing image of the type) and the script's group requests FF0C / FF10.
- The arcade's loader 0x0C04FA00 takes one queued image at a time and unpacks it for 6 updates. The streamer
  0x0C04FE40 (request word 0x0C2852C8) uploads it in the next update. The loader takes the next image the update after
  that. So queued images upload one every 7 updates, each 256 x 256 (131,904 bytes).
- Image ids are the same on both machines (the residency tables hold the same ids at the same point of Stage 6).

What starts Stage 6's second stream: the arcade's Stage 6 script (0x0C1F2294) has `0000 FF0C 0045 0000 FF0C 004A`.
The PS2's (0x001EE50C) has only `0000 FF0C 0045`. Group 0x45 is 12 images and group 0x4A is 103, the boss's. On N1
both requests come at update 648. The arcade queues 12 + 98 + 5 images and uploads them at 654, 661, ... 1452 (115
uploads, every one 7 updates apart). The PS2 loads the boss's 103 images when the boss's residency check misses, at
update 7743, from disc. The schedule's reference run had only 22 of the 115 uploads ({653, 5, 2}, {665, 7, 17},
{823, 3, 2}, {830, 1, 1}).

The other stages have no such request: the arcade's stage scripts have FF0C only in Stage 6 (and after it). In N1's
Stage 1-5 fixtures every arcade request after the stage start comes from a residency miss, and the schedule already
covers those.

**Format 31:** in Stage 6, the PS2's FF0C 0x45 starts the stream (`arcade_slowdown_request`, called by rpl.c's FF0C
gate before the command runs). The stream's length is the images of groups 0x45 and 0x4A that the PS2's residency
table does not have yet. The model reads the group lists from the PS2's own group table 0x00205964, so no arcade data
is used. On N1 that is 115. The uploads come 7, 14, ... updates after the PS2's request: the arcade's request comes
one update after the PS2's. The schedule keeps Stage 6's stage-start stream (offsets below 640) and its small bursts.
It drops its own pieces of the second stream. Test define `SLOWDOWN_TRACE_QUEUE`: the slowdown trace shows format 31's
prediction during any playback, the holds stay the recording's, and 0x01AC0000 gets `STQ1`, the request's tick and the
image count.

Result on N1 (format 28 playback with `SLOWDOWN_TRACE_QUEUE`): Stage 6 agrees on 99.56% of updates (94.60% before).
Held refreshes are 77 on the PS2 and 73 on the arcade, 72 of them on both. The cost error is 0.57 ms (1.25 ms before).
Stages 1, 3, 4 and 5 are unchanged. Left in Stage 6:
- Update 649: the arcade's request costs 19.3 ms there, which the model does not count.
- Three PS2-only holds at 815, 836 and 1081: the PS2 predicted 16.7 to 16.9 ms, against the arcade's 16.1 to 16.5 ms.

The updates that differ:
- Stage 4 has 2: update 377, where the PS2 predicted 16.67 ms and held but the arcade measured 15.97 ms; and update
  503, where the PS2 predicted 10.19 ms but the arcade measured 16.97 ms and held.
- Stage 5 has 3: updates 1621, 1622 and 1624, where the PS2 predicted 16.8 to 17.6 ms and held, against the arcade's
  15.5 to 16.3 ms.

## Open splits

These are the first splits left. Each stage has much more after it (stage lengths: 11346, 11961, 19045, 14575 and
22799 updates for Stages 2 to 6).

- **Stage 1, update 5784 (fixed, format 37):** the PS2 makes 29 draws in the update, the arcade 28. By caller the
  updates match up to the list-B shot hit handler (PS2 0x0012B970, arcade 0x0C05E980): a hit turns the shot with
  rand_n(4), and a shot with flag 0x20000000 then draws its angle (rand & 0xFF) and its speed (rand_n) on the arcade
  (0x0C05EA10). The port's branch (0x0012BA88) first calls rand and drops the value (both of its paths load their
  own), then draws the angle (0x0012BAC0) and the speed. Format 37 (`rpl_hit_draw`, rng_arcade.c HIT_DRAW) makes that
  call a nop. With it N1's Stage 1 matches on every field over all 6454 updates (game start to the Stage 2 entry).

  On the way, format 36: the arcade's list-B shots (0x0C21F8A0) start each game with the boot copy's bytes (flash
  0x01F8A0 on, the same mirror as format 32's bullets; MAME's game start holds exactly them), and no shot spawn
  clears +0x30, the spark emitter's counter (0x0C065140). The port clears the list at a game's start. Format 36
  (`rpl_shot_residue`) writes the boot bytes at the game start (patcher GRID_TAG IBARA-GRID-04 carries them after the
  bullets' 256). It changes no draw on N1's Stage 1 (the shots there fire every update), so 5784 had another cause.
- **Stage 2, update 671 (1581 with `BATCH_EFFECTS`):** an artifact of testing a format-28 recording under format-29
  rules. The recorded loader gates for type 38 (updates 668/669) carry the old double layer pass's timing. With the
  gates moved to 670/671 (type 38) and 672 (type 37), the stage matches to update 893. The split at 894 is the playback
  writing the recorded rank deltas, so it needs `RPL_TEST_FREE_RANK`. The effect pool is not involved: the arcade's
  pool (0x0C275E1C) is empty at the stage's entry and holds at most 3 effects up to tick 7660. `BATCH_EFFECTS` was
  emulating the old double layer pass.
- **Stage 4, update 914 (fixed, format 32):** the seed split here was a real cause, not a phase difference. Bullets 6
  and 9 turn into emitters (state 2, handler 0x00124D80 / arcade 0x0C0A7E8C) in update 913. An emitter fires a
  rand_n(63) spread shot when its counter +0x51 reaches the period table's value (PS2 0x002055F0). The arcade never
  clears its bullets (0x0C27E0FC), and the boot loader's program copy through the flash mirror left 0x97 and 0x11
  there, so both fired on their first update. The PS2's K62 game start clears every bullet (game_start.c), so its
  emitters fired an update later. That put the two draws (and an effect's) after the list-B shot conversion at
  0x0013BC90 / arcade 0x0C065CE0 in the same update, so the converted shot got other numbers. The draw sequence and the
  seeds were the same; only which routine took which draw differed (the MAME debugger's watchpoint on the seed,
  `wpset 0c1f6178,4,w,...` with `-debug -debugger none`, gives each draw's caller from the stack). All 256 of the
  arcade's bullets still hold their boot byte at Stage 4. Format 32 writes it at each game start with RNG ARCADE; the
  patcher reads the 256 bytes from the user's ibara_u4 (flash 0x07E0FC + i * 0x54 + 0x51) into the grid slot.

  With `RPL_TEST_FORMAT_STAGE=5 RPL_TEST_FREE_RANK`, N1's Stage 4 matches to update 3952 (seed, every field). The next
  split is at 3953 (tick 34225), the seed first. Without `RPL_TEST_FREE_RANK` the playback's recorded rank deltas
  split the rank from 1002.

- **Stage 4, update 3953 (fixed, format 33):** N1's player dies at 3953. A death drops (spawn count / 3 + 1) sets of
  items (PS2 0x00139470, arcade 0x0C064A1E..), and each set draws from the RNG. The spawn count is player +0x27C on
  the PS2 (0x0012D840, to 10) and +0x26B on the arcade (0x0C05AFF0). The arcade counts a join and each respawn
  (0x0C058D30/50/70, 0x0C05E0C0). The PS2 also counts each stage start, through its placement calls at 0x00113D1C,
  0x00113EC8 and 0x001140CC. So at Stage 4 the PS2 held 4 and the arcade 1, and the PS2's death took a second set of
  draws. Format 33 sends those three calls through rng_arcade.c spawn_stage, which keeps the count with GAME LOGIC
  ARCADE in Arcade mode. Format 32's bullet residue is now Arcade mode only (Noir and Arrange are another program).

  Test: `RPL_TEST_FORMAT_STAGE=5 RPL_TEST_FREE_RANK RPL_TEST_SPAWN_COUNT` (takes the PS2's stage starts out of the count at the test's first stage; 1 at Stage 4, as the arcade).
  N1's Stage 4 seed and every other field match from entry to update 4012. The playback leaves the recording there
  (the game ends at 4013 on both: a test from a stage entry cannot follow the recording further). Rank alone differs
  at 3954, 3956, 3958, 3960 and 3962 (0x10 apart, equal again on the odd updates). After the death the PS2 adds rank
  0x10 each update and the arcade 0x20 every other update. Not yet explained.

- **Stage 5, update 2769 (fixed, format 34):** enemy slot 15 (kind 33, subtype 63, 1 HP) dies at tick 52085 on both
  sides. The arcade's death handler for kinds 33 and 34 (0x0C072800, through the table 0x0C1D97A8 from 0x0C0A0838)
  switches on subtype - 1 (71 cases): 63..71 go to 0x0C072C10, a rand_n(4) branch (case 0: the particle 0x0C0AB240
  with type 2, which spawns an effect and runs the bursts 0x0C0AABB0 and 0x0C0AAFE0: 38 draws here). The port's
  handler (0x00187BD0, table 0x00205D30 from 0x00127AB0) tests `subtype < 63`, then `subtype < 71` (0x00187D98) for
  the default (0x00188030, no draw), so 63..70 never reach its rand(4) branch (0x0018E8B0) and 71 on do. Found with
  per-tick dumps of the effect pool (identical at the tick's start), a log of every allocation on both sides (MAME
  breakpoints on 0x0C0AA550 / 0x0C0AA630 / 0x0C0AA710; `RNG_ARCADE_TRACE` on the PS2), then breakpoints on the bursts
  for their callers. Format 34 (`rpl_kill_range`, rng_arcade.c KILL_RANGE_TEST) makes the test `subtype < 72`,
  branch when false. With it N1's Stage 5 matches to update 2835 (the seed splits at 2836).
- **Stage 5, update 2836 (the stage entry's enemy table, fixed in the harness):** the seed alone differs at 2836-2837,
  then everything from 2846. In tick 52152 the arcade runs four type-30 bursts (0x0C0AA9D0, from the kind-33 update at
  0x0C0730A0) for the children in slots 55-58, two of them on screen with a count draw each; the PS2 none. A child
  bursts when its phase +0xC turns 0, and +0xC is (the parent's +0x50 >> 16) & 3. The parent (slot 54, kind 33
  subtype 0) adds a falling speed to +0x50 each update (0x0C0A1668), and its spawn (0x0C0713A0, tick 52018) does not
  write +0x50 (a MAME watchpoint on the whole slot), so it starts from the slot's old value: 0 on the PS2 (left by the
  recorded game's kind 0x2A), 0x20000 in MAME (left by MAME's own ticks 16 and 1200 before the stage loader). The
  children's phases ran two ticks apart. Neither side writes it at spawn, so the PS2's rule is the arcade's: the stage
  entry now carries every slot's +0x50 (`word50`, export_stage.py / arcade_stage_entry.lua), as it carries +0x86 and
  +0x98. With it N1's Stage 5 matches on every field over all 7784 updates the playback holds (the PS2 leaves the
  recording there under test rules).
- **Stage 6, update 1928 (fixed, format 35):** every field matches, but from 1928 the seed is 6 draws ahead on the
  PS2. The draw logs (MAME seed watchpoint, `RNG_ARCADE_TRACE` on the PS2) are the same LCG chain, so only the count
  per update differs: grouped by caller, the PS2's update holds 7 triplets from the spark burst 0x0011FB60 (draws at
  0x0011FC3C/50/60) where the arcade's 0x0C0AAFE0 makes 5 (0x0C0AB076/84/8E). The burst is the last call in the death
  handler of enemy kind 64 (0x00191650, table 0x00205D30 entry 64; arcade 0x0C0759E0). The arcade calls it as
  (x, y, type +0xB0, count +0xA9) with a fifth argument, 12, that the burst does not read (0x0C075B76); the port as
  (x, y, type +0xA9, count 12), so the count is n / 2 + 1 + (draw x n >> 16) with n = 12, not +0xA9 (8 or 9 here).
  The seed offset changed later draws' outcomes, and rank split at 1959. Format 35 (`rpl_spark_args`, rng_arcade.c
  SPARK_TYPE) loads +0xB0 and +0xA9 (unsigned) at 0x001916C4 and in the jal's delay slot 0x001916D4. The other four
  calls of 0x0011FB60 pass (type, size x 2) as the arcade's. With it N1's Stage 6 matches to update 3238; the seed
  alone splits at 3239 (610 draws on the PS2, 533 on the arcade).
- **Stage 6, update 3239 (the stage entry's spawn count, fixed in the harness):** the player dies. A death drops
  (spawn count / 3 + 1) item sets (PS2 0x00139470, arcade 0x0C064A98), each a loop of three rand_n pairs and the call
  0x0C06B7E2 (7 draws). The PS2 dropped two sets and the arcade one, and every burst after them in the update read
  shifted draws (the particle 0x0C0AB240's bursts 42 / 84 on the arcade, 37 / 114 on the PS2). The stage entry did not
  carry the count (PS2 +0x27C, arcade +0x26B), so MAME kept its loader's. N1 enters Stage 6 with 3 (the join and the
  deaths in Stages 4 and 5, with `RPL_TEST_SPAWN_COUNT`), and the arcade would hold the same. The stage entry now
  carries it (`spawns`, export_stage.py / arcade_stage_entry.lua). With it N1's Stage 6 matches on every field over
  all 3299 updates the playback holds.


- **Stage 4 slowdown, before and after formats 32 and 33.** Two trace discs with `RPL_TEST_FORMAT_STAGE=5
  RPL_TEST_FREE_RANK SLOWDOWN_TRACE SLOWDOWN_TRACE_QUEUE`, one from `4792f17^` (format 31) and one from the current
  code (`RPL_TEST_SPAWN_COUNT` too), each against the same probed MAME Stage 4 run (`-drc`, `IBARA_DRC_FLUSH=1`,
  `TAPS`; the arcade side depends only on the recording, so one run serves both). Held refreshes PS2 / arcade:

  | Updates | Format 31 | Formats 32-33 |
  |---|---|---|
  | 79-913 (the same game in both) | 99.76%, 18 / 18, cost error 0.42 ms | the same |
  | 914-3952 | 99.14%, 4 / 22, 1.44 ms | 99.80%, 16 / 22, 0.46 ms |
  | 3953-4012 (the death) | 60.00%, 0 / 24, 6.75 ms | 93.33%, 28 / 24, 1.50 ms |
  | All (79-4012) | 98.68%, 22 / 64, 1.30 ms | 99.69%, 62 / 64, 0.47 ms |

  The slowdown model was not changed: following the arcade's game puts the PS2's holds on the arcade's. Under format 31
  the playback went another way from 914 (the player does not die at 3953 and reaches Stage 5), so its later rows
  compare two different games. After the death the PS2 holds 4 more refreshes than the arcade.

- **Stage 3, update 1517 (the comparison's input feed, fixed):** the PS2's player fires a volley two updates early.
  Fire is held from update 1396 on, and both sides fire every 8 updates (1495, 1503, 1511: rank +0x14 each, 2 shots x
  10). At 1517 the PS2 takes 0x34 (creep 0x10, volley 0x14, new-press bonus 0x10 at 0x0013B410) and the arcade fires
  at 1519. The recording itself has the press: its fields for update 1516 hold the edge word +0x24E = 0x10 with the
  held word 0x10 before and after (the player let go of fire and pressed it again between two updates). The PS2
  playback writes the recorded +0x24C..+0x255 at each update (rpl.c apply). The MAME feed (arcade_sync.lua) gives the
  arcade held words only, so its edge routine (0x0C05AF10, once a loop pass, the edge byte +0x24D) saw no press.
  export_stage.py now writes taps.tsv (each update whose edge word has a bit that was already held, with the PS2
  row's tick), and arcade_gate_match.lua's TAPS=taps.tsv ORs those bits in at the arcade's edge store 0x0C05AF24 in
  that tick (a debugger breakpoint: run MAME with `-debug -debugger none`). With it N1's Stage 3 (test rules from
  Stage 3: `RPL_TEST_FORMAT_STAGE=4`) matches on every field from entry to update 1835 (the game ends at 1836 on
  both). The fire timer is PS2 +0x25F..+0x265 / arcade +0x258..+0x25E (fire function 0x0013B2F0 / 0x0C0623D0, volley
  0x0013ACC0 / 0x0C0627D0). The MAME debugger watchpoint on the rank (`wpset 0c27dff8,4,w,...`, the tick condition on
  0x0C21F880, which holds the PS2's tick column) gave each rank change's caller.

  | Stage | Seed split | First split of the other fields |
  |---|---|---|
  | 1 (formats 36, 37) | none to 6453 (the Stage 2 entry) | none |
  | 3 (format 33, TAPS) | none to 1835 (game over at 1836) | none |
  | 4 (format 33) | none to 4012 (game over at 4013) | 3954 (rank, transient) |
  | 5 (format 34, word50) | none to 7783 (the end of the playback) | none |
  | 6 (format 35, spawns) | none to 3298 (the end of the playback) | none |


## Replays and stages

A replay is one input stream from the first update to the last, with no per-stage sections. It always plays under
its own format's rules, so it reaches its end. Inputs only stop fitting when an old recording is tested under newer
rules (`RPL_TEST_*`), which is a test-only situation. The per-stage entry fixtures (research/phase53, `run_export.py`)
already separate a run by stage for testing. `RPL_TEST_FORMAT_STAGE` plays from a given stage on under the current
format. With format 30 from Stage 3, N1 leaves its recording at update 18944 (1144 updates into Stage 3).
The enemy timing has changed there, and the recorded inputs no longer fit. The stage
before that still compares, and the loader gates and rank deltas of the recording are the old format's, so such tests
need `RPL_TEST_FREE_RANK` and allowance for gates.
