# PCB session → MAME in sync (work in progress)

**Session 2 is exact to the end of its analyzer data, and plays on the PS2: see [session3/README.md](session3/README.md).**
What follows is the earlier work on session 1.

The goal is to play a recorded arcade PCB session in MAME, then on the PS2, so that slowdown can be compared on the same
run. The session is a stick tap log (`tap.py`, 1000 Hz USB) plus a 60 fps capture of the board through a RetroTINK 4K
(triple buffer on, no frame lock). The capture and the tap stay out of the repository.

Set `PCBSYNC` to a work directory holding `ext/mame/cv1k` (master MAME, cv1k driver), `ibara_rom/`,
`pcbcap/cap.mp4` and `pcbm/` (outputs). For the scripts that read `pcbm/v70.gray`, make that file with:
`ffmpeg -i cap.mp4 -t 70 -vf crop=1375:1080:270:0,scale=320:240,format=gray -f rawvideo v70.gray`.
The capture has the game area at x 270..1645 and is sideways. MAME's native screen (320x240, `screen:pixels()`) and
a snapshot turned by -90° line up with it.

## Pipeline

1. `diffs2.py cap.mp4 diffs2.txt` writes, per video frame: mean |diff| to the previous frame, pixels > 30, pixels > 60, max.
2. `timeline2.py diffs2.txt timeline.txt 20` classifies each frame:
   - **H (board hold)**: almost no pixels changed (fewer than 20 above 30) but mean ≥ 0.3, inside a moving scene. A board
     hold carries analog noise.
   - **RetroTINK repeat**: an exact copy, mean < 0.3. It is not a hold.
   - **J**: catch-up frame of the comb at 460 + 1920k, which carries one extra board frame.
   - Part of the Stage 1 water scrolls only every other frame, so "the background didn't move" does not mean a hold.
3. `passes2.py timeline.txt tap passes.txt C L` writes one line per board game pass: "video_frame hexbits". Bits are
   1 U, 2 D, 4 L, 8 R, 0x10 B1, 0x20 B2, 0x80 Start, 0x100 Coin.
   - Board frames are timed on the board's own clock: between two J frames, D video frames hold D+1 board frames.
   - The input for a pass is the tap state at that time + C - L/60.
   - Best found: C = 23.500, L = -1. The video's Start press at 27.81 s cuts the screen at frame 258.
4. `../pcb_passes.lua` (via `runm.sh DIR PASSES SNAP LAST`) feeds MAME on the game pass counter 0x0C286298, starting
   at refresh 2300.
   - It snapshots every SNAP passes as `pNNNNNN_vNNNNNN.png`.
   - It logs refresh, passctr, idx, video, scene, tick, held, P1 x/y (0x0C2837A4/A8 = record +0x10/+0x14, 16.16) and
     score 0x0C283A04.
   - +0x10 is the vertical axis on screen: screen x ≈ value − 13.
5. `resolve.py passes.txt out.txt workdir 0 LASTPASS -2` (with `KFIX=1`) places each input change.
   - It drives MAME through `mame_server.lua`/`mclient.py`: FIFOs, `buffer_save`/`buffer_load` (instant and
     deterministic), and `screen:pixels()`.
   - At each change of the nominal input it tries the change one pass early, on time and one pass late. For one-pass
     intermediate states, such as diagonal splits, it also tries the neighbours, OR and AND.
   - Each option runs 6 (or 16) passes ahead. The option's screen is compared with the capture, at full capture
     resolution, only where the options' screens differ. The capture frame is VM[b-1] + K, with K fixed at −2.
   - It takes about 4 minutes per 2600 passes.

## Checks

- `hudsheet.py S DIR out.png p1,p2,... -1` puts the HUD score crops side by side: the capture's row on top, MAME's below.
  K = −1 is right for the score.
- `scorek.py` measures, for each MAME score change, the frame where the capture's score changes. In sync the result is
  steadily −1 from pass 959 to 1750, so the capture latency held over that stretch.
- `shiptrack2.py` compares ship positions: the MAME sprite is matched into the capture.

## Where it stands

| Input | Score matches the PCB up to |
|---|---|
| Nominal (C, L only) | pass ~1100 |
| resolve.py, first version | pass ~1260 |
| resolve.py, full-resolution compare | pass ~1400 |
| resolve.py, K fixed at −2 | pass ~1640 |

- Measuring K at each decision made it worse; so did fixing K at −1 or −3.
- From about pass 1660 MAME scores up to ~190 more for a while. At 1739 the scores are equal again, and by 2600 they
  are ~2000 apart.

Open problems:

1. **Ambiguous presses.** The board reads the stick once per frame. A press within a millisecond or two of that moment
   can't be placed from the tap. A 3 ms change of C changes which presses land where.
2. **No backtracking.** Greedy choice can't fix a mistake that only shows later. The next step would be a check on the
   score, or on the ship position, that backtracks over the last few decisions.
3. **Capture repeats and catch-ups.** The RetroTINK repeats and skips frames with no frame lock: three repeats, a jump,
   three repeats at 460, 1181 and 2350 in each 1920-frame period, plus single repeats. Frame lock should remove these.
4. **Other recording methods.** Anything that gives the board's real sampling moment would remove problem 1. For
   example, the tap could also log vertical sync: a vsync line from the PCB into the stick's microcontroller, or
   any spare input the tap can see.

## Clock analysis (second pass, on the same session)

Reproduced: `resolve.py` from `passes2.py`'s inputs (C 23.500, L −1, `KFIX=1`, K −2) gives the same run. `bestk.py`
on its snapshots holds a screen match of 0.5-0.6 to about pass 2240, then drops (0.3 at 2300, 0.1 by 2540).

* **One board clock fits.** `clockfit.py` fits sample time = T0 + Pb × board frame to `resolve.py`'s decisions that
  won by a margin of 0.04 or more (49 of them, passes 800-1650). All but one fit, with 0.2 ms to spare, for Pb
  16.664-16.668 ms (about 60.004 Hz). The tap's timestamps sit on the USB's 1 ms frames (gaps are whole
  milliseconds, ±0.05 ms). So the tap is precise, and the board samples at one point of its frame.
* **The read is at a fixed point.** `readtime.lua` puts the game's input routine (0x0C05AF10) at beam lines 242-244
  in play, just after vblank, with about 0.15 ms of spread (MAME, `-nodrc`).
* **`passes2.py`'s clock runs fast.** Against that clock it is 0.04 % fast (60.028 Hz): 7 ms per 1000 passes. This
  is why its changes drift, and why `resolve.py` moves more of them from about pass 1660.
* **The clock alone is not enough.** `clockpasses.py` (inputs from the fitted clock, with an optional per-input
  latency `LAT`) plays worse than `resolve.py`'s inputs from pass ~1220. Two low-margin resolver choices are needed:
  passes 1021 and 1165, both Down pressed while Left is held. Reverting either one drops the match from 0.6 to
  about 0.45. Both changes reach the tap about 3 ms after the clock's sample for their pass, yet the board took them
  in that pass. Others contradict a fixed 3 ms Down latency: 1105 (Down added to Right, also +3.2 ms, not taken)
  and 1495. A per-input latency fit (`jfit` in the session notes) is under-determined. Running `resolve.py` from the
  clock's inputs did worse than from `passes2.py`'s.

So, from this recording, a few presses per hundred sit inside a window of about ±3 ms that neither the tap nor the
board clock can resolve. The capture then has to decide them, and a whole-screen comparison is too weak to decide them
all. The cause of the ±3 ms is not known. It may be the USB encoder's own scan or debounce per switch, or the DA-15 and
USB paths seeing the lever at different moments.

## Score and ship checks (third pass)

Two checks are sharper than the whole-screen match.

* **The score, read at full resolution.** `scoreocr.py crop` cuts the score out of every frame of the 1080p capture
  (4.3 capture pixels per game pixel, against 1 in `v70.gray`). `scoreocr.py read` learns digit templates from the
  capture where MAME's score is known to agree, then reads all 81,724 frames. In sync the capture's score at frame vf
  equals MAME's after the pass shown at vf, pass for pass. `mame_server.lua` now also reports the score and the
  camera (0x0C3929E0) after each pass.
* **The ship's place.** RAM gives the ship's place in MAME's frame: column = x + 3, row = y − camera + 3. Up raises
  x, Right raises y, and a pass of straight movement is 3.5 px (2.9 diagonally). The 28 px patch around it is found in
  the capture within ±14 px. In sync the offset holds at 0 or 1 px. One misplaced stick change shifts it by about 3 px,
  and the shift stays.

Tools:

* `posresolve.py` places each ambiguous change (within 4 ms of a sample) by the ship's offset over the next 24
  passes. The two placements usually differ clearly (an error of 0-0.5 px against 2-4 px). From `res.txt`'s start
  it moved 15 of 121 changes. It found 1022 and 1166 again, plus 1423, 1676, 1698, 1847, 1869, 1985, 2011, 2039,
  2085, 2120, 2366, 2368 and 2823.
* `scoresolve.py` finds the first pass where the scores part for RUN passes. It then tries moving each change in the
  window before that pass across its sample boundary, and keeps the move that pushes the parting furthest.

Results (score exactly equal, 10 passes in a row):

| Input | Score matches the PCB up to |
|---|---|
| resolve.py, K −2 (`res.txt`) | pass 1641 (and a kill 36 passes late at 1675) |
| scoresolve.py from res.txt | pass 1863 (a 20-point gap; within 100 points to 2027) |
| posresolve.py from res.txt's start | pass 1847 (10-30 points apart; within 100 points to 1927) |

With posresolve.py's inputs, the ship stays within ±1 px of the board's to about pass 2285. Then it is 2-3 px off,
and lost from 2385: the scores have already parted, and the enemies differ by then (the capture shows a ring-shaped
enemy that MAME does not).

The shot timing matters a great deal. B1 is pressed once, at pass 906, and held. Moving that press one pass either
way parts the scores at pass 939. So the shots' phase is set by the press. What parts the scores at 1847 is still
open. There the ship is within a pixel, and none of the single moves within 4 ms that `scoresolve.py` tried helps.

### Sub-pixel ship check and joint placement

`posresolve.py --v2x` matches the ship in the capture at twice the game resolution (`crop=1375:1080:270:0`,
640x480 gray), with a parabolic peak fit. The offset in sync is steady to about 0.1 px. A stick change in the wrong
pass that changes the ship's path by only a diagonal's 0.6 px now shows. Changes within 12 passes of each other are
placed together: every combination is played, and the one with the smallest mean offset is kept. One wrong choice
can otherwise make the next one look wrong.

From `res.txt`'s start (passes 900-2500, margin 0.1) the score is exactly the board's up to **pass 2402**, and within
10 points to 2545. The 1847 parting came from an Up press at 1707 that the tap logs 0.89 ms after the clock's sample
for pass 1706, yet the board took it in 1706. It was found together with the Down presses at 1698-1701 (the tap's
own placement, which a one-at-a-time choice had rejected).

The presses that had to be moved sit up to ~3 ms on either side of the clock's sample (−3.1 … +2.9 ms). That is a
varying delay between the USB log and the board, not a fixed offset. A wider window (W) and the video are what place
them.

At passes 2580-2680 a midboss (the long crane arm) moves differently on the board, though the ship is within 0.2 px.
MAME kills it at 2679 (+1010) and the board around 3011. No single move within 6 ms between 2250 and 2450 fixes it. The
cause is open: a small earlier difference (one 10-point hit missing at 2402), a board setting, or an emulation
difference.

### RTC and EEPROM ruled out

Neither the clock nor the EEPROM (rtc9701) explains the midboss.

- **Clock.** MAME sets the RTC from host time. A preload shim that shifts `CLOCK_REALTIME` by −40,000,000 s and
  +23,456,789 s does reach the game (ADJUST TIME shows the shifted date). Seed, score and ship to pass 2700 are
  identical to the unshifted run.
- **Boot path.** With no EEPROM file the game writes its defaults at boot. With a saved EEPROM it boots the other
  way: the pass counter reads 2151 at refresh 2300 (not 1728), and the attract demo has 13 extra slowdown frames.
  The game reseeds at start, though. With `PC0=2151` the seed, score and ship from pass 500 to 2700 are identical to
  the blank-EEPROM run. The capture's frame timing matches the blank-EEPROM boot (no extra slowdown frames).
- **A played game writes nothing.** With ranking save off, the EEPROM (and the NAND) after an 80,000-pass run are
  byte-identical to the ones written at boot.
- **Each settings byte.** Flipping each of bytes 0x00-0x1F, with `PC0=2151`:
  - 0x10-0x1F change nothing.
  - 0x01, 0x03, 0x06, 0x09 and 0x0E change the run. All of them are on the DIP SWITCH SETTING screen (coin,
    starting coin, demo sound, difficulty1, ranking save). The board's screen matches MAME's for all of them.
  - Flipping 0x00, 0x05 or 0x07 makes the game discard the EEPROM and write defaults, so they are validity markers,
    not settings.

So no stored value the board could hold, other than those on its DIP screen, changes the game.
`MAME_ARGS="-nvram_save"` and an `nv/ibara/eeprom` in the work dir reproduce these runs.

### The midboss follows the RNG, and the board's RNG is one call ahead from 2196

The game's RNG is C `rand()` at 0x0C0AFE40: seed (0x0C1F6178) = seed × 0x41C64E6D + 0x3039, returning bits 16-30.
`srand` is at 0x0C0AFE90, and `random(n) = (rand() × n) >> 15` is at 0x0C050D70. The code runs from RAM, so the
offsets in the ROM image are the addresses minus 0x0C000000.

- **The arm aims at random.** Every 30 passes (counter at +0x98) each part of the crane arm (enemies 22 and 31)
  resets its aim at +0x88 to base +0x8A plus `random(256) − 128` (code at 0x0C077BB0). So the arm's pointing
  follows the RNG, not the ship.
- **Explosion styles are random too.** At pass 2363 the board draws a large segmented ring where MAME draws a
  small smoke burst. Poking random seeds into MAME at 2350 gives the ring for 2 of 7 seeds.
- **Explosions date the split.** For each kill, the explosion is replayed from a buffer state (`B`/`R`) with the
  real seed and with three random seeds, and each is compared with the video (60 px window, best K of −4…−2).
  Up to the kill at 2191 the real seed wins clearly (about 0.85 against 0.45). From 2219 on it does no better
  than chance.
- **One call fixes it for a while.** Stepping MAME's seed by one call before pass 2197, 2198 or 2199 (not before
  2196 or 2200) does three things:
  - the ring at 2363 appears (0.14 → 0.77);
  - explosions from 2261 to 2339 match at 0.81-0.92;
  - the score matches the video to **2545** instead of 2402, so the missing 10-point hit is gone.

  The lower arm (part 31) then points as on the board at 2550. The upper arm (22) still does not, so the board
  makes more extra calls later.
- **Not the inputs, not the CPU core.** Moving the three input changes in 2202-2215 by ±3 passes only makes the
  matches worse. From the same saved state, the interpreter (`-nodrc`) and the DRC core give identical seeds, scores
  and positions for 209 passes.

In MAME, passes 2196-2199 make these RNG calls (from a breakpoint trace, DRC with `-debug`):
- 2196: `random(256)` for the arm;
- 2197: `random(7)` from 0x0C07A594, for enemy 38;
- 2199: 32 calls, mostly from the effect routine at 0x0C0AB958 and the debris code at 0x0C0AB1A6/1B6/1D4.

The effect routine spawns a child effect, and calls `rand()`, only for effects inside the screen bounds and only
when the effect list has a free slot. So the board's extra call most likely comes from an effect or debris count
that differs, not from a gameplay object.

Tools: `W <addr> <hexbytes>` writes memory, and `X <command>` runs a MAME debugger command (start MAME with
`MAME_ARGS="-debug -debugger none -log"`). A breakpoint such as
`bpset c0afe40,1,{logerror "R %08x\n",pr; g}` logs every `rand()` caller to `error.log` without slowing a DRC run
much. Memory write taps don't work for main RAM under DRC.

The file states (`S`/`L`) are applied at the next frame boundary. A run continued after `L` is not the run that made
the save. Use the buffer states (`B`/`R`), which are exact. `L` of a state saved by another run now keeps that run's
refresh count.

### The board runs `ibarao`, the original 2005 program

MAME has two Ibara programs. They differ only in the U4 program ROM; the graphics and sound chips are the same.
- `ibara`: "2005/03/22 MASTER VER.., '06. 3. 7 ver.", the 2006 update;
- `ibarao`: "2005/03/22 MASTER VER..", the original.

Everything above was run on `ibara`. The same inputs (`pr4.txt`) on `ibarao`:
- match the board's score to **pass 3109** (`ibara` parted at 2402);
- give 25,720 at pass 2700 and 41,790 at 3000, both exactly the board's;
- kill the crane-arm midboss as the board does.

The two programs' RNG first differs at pass 2213. That is the "extra call" the seed probe found: it was the
program, not the board.

`ibarao`'s game data sits 0x30 bytes above `ibara`'s, for example the seed at 0x0C1F61A8 and the pass counter at
0x0C2862C8. The server takes `RAM_SHIFT`, and `mclient.py` sets it from `MAME_SYSTEM`, which now defaults to
`ibarao`. Addresses given elsewhere in this file are `ibara`'s. Add 0x30 for `ibarao`, and use
`mclient.Mame.ram_shift` in scripts that read memory directly.

The passes file was resolved against `ibara` after about 2400. Resolving again on `ibarao` should carry the sync
past 3109.

### Refit on `ibarao`

Results, by where the score first parts from the board's:

| Passes file | Exact to | Notes |
|---|---|---|
| pr4 on `ibarao` | 3109 | |
| `posresolve` from pr3 (first 2200, ±4 ms, sub-pixel) | 3109 | |
| + Left release at 3067 one pass later | 3115 | The tap logs it 5.55 ms before the clock's sample. The ship stays within 0.4 px through 3100 instead of drifting 1.9 px. |
| + Up press at 3101 one pass later | 3345 | Logged 5.19 ms before the sample. Found by playing every ±1 combination of the changes in 3101-3115 against the score. |
| `posresolve` from 3116 (clock 5 ms earlier, ±5 ms) | 3355 | Within about 500 points of the board to about 4450. |

**The clock drifts.** At 1706 the board took a press logged 0.89 ms after the clock's sample. At 3067 and 3101 it
sampled more than 5 ms before the clock's prediction. So by pass 3100 the T0/Pb clock is about 5-6 ms late
against the board, more than the ±3-4 ms window used so far. The clock should be refitted, piecewise or with a drift
term, from placements the score has confirmed.

**Where position stops helping.**
- At 3126 the log shows Right pressed, released and pressed again within 3 ms. From there the image match is off by
  about (0.4, −0.8) px. No ±1 placement of the changes in 3126-3137 removes it. A one-pass shift moves the ship
  2.9-3.5 px, so this is probably a sprite difference (banking), not position.
- At 3355 no ±1 combination of the changes in 3317-3356 helps, B1 at 3317 included. As at 3109, the board kills a
  200-point enemy a few passes sooner, so the cause is probably an earlier sub-pass difference in where the ship
  sits.

### Clock refit with drift, and press/release timing

Placements that the score confirmed (237 constraints, each "the board sampled this change before or after pass N")
fit an old-clock error of c = 0.7 − 0.0037 × (pass − 900) ms, with no violations, if the USB delay is up to 3.25 ms.
The effective clock with the drift folded in, including a mean 1.6 ms delay, is **T0 = 23.51914 s, Pb = 16.6623
ms**. Rebuilding from the tap log with it, with ±2 ms left ambiguous, gives the same sync as the hand fixes did.

**The board takes releases later than presses.** If presses and releases are fitted separately (new clock,
constraints to 3770):
- presses need an offset in about [+0.13, +1.58] ms, centre about +0.7;
- releases need about −1.7 … −3.7 ms, centre −1.85, spread about ±1.9.

So the board registers a release about 2.5 ms later than a press, relative to the tap's logged time. That is
probably switch contact bounce on release. `posresolve.py` and `scoresolve.py` take `--release-ms` to shift
release events (stick and B1/B2) later by this amount before placing them.

A flat shift doesn't place every release. The spread is as wide as the offset itself, and some releases bounce
across a whole pass. For example, Up released at 3115 had to go to 3116. `scoresolve.py` also rebuilds each pass
from the events, so it loses inserted taps. To go on from a hand-fixed or autofixed passes file, use a fixer that
edits the passes file directly.

| Passes file | Exact to | Notes |
|---|---|---|
| new clock, `posresolve` ±2 ms | 3115 | |
| + `scoresolve` (±2.2 ms) | 3345 | |
| + Up release 3115 → 3116 | 3516 | |
| + position autofix (3492 +1, 3812 +1) | 3674 | |
| + Right press 3614 → 3613, Right release 3625 → 3626 | 3772 | |
| + Left release 3653 → 3654 | 3894 | Four of the five fixes since 3345 are releases moved later. |

### Past 3894: deaths, and where the score stops being a fair test

The player record's word at +0x08 (`ibarao` 0x0C2837CC) holds the ship's bank (low nibble, 1-9) and its state in
bits 4-5: 1 for 91 passes after a hit, 2 for 60 passes of invulnerability after that, then 0. With af5, MAME's ship
is hit at 3127 (the board's is too), at 4054 and at 5618. Its game ends at 5769, while the board plays on to 9000.

- **4054.** The board's ship lives. Many one-pass edits near 4054 avoid the hit. Of these, a one-pass Down tap at
  4042 that the log missed (lever bounce again) keeps MAME within 300 points of the board, at a lag of up to 8
  passes, to 5042. With that tap the next hit is at 5620.
- **3894.** The exact score parts here by 10 points. The board takes a 10-point hit at 3893, MAME at 3906, and after
  that the exact match holds in only about 10% of passes. The frames look the same, so the difference is below a
  pixel. No single placement within the log's ambiguity fixes it. A greedy exact-score search over the passes file
  only creeps forward, 3894 → 3958 → 3963 → 3968, and the moves it picks are up to three passes from the logged
  time, so it is overfitting. To go on from here needs a better check than the score. One option is the ship's
  sub-pixel position from RAM against a finer capture match, or the enemies' hit points.

## Session 2: logic analyzer with vertical sync

A cheap 8-channel USB logic analyzer (fx2lafw, sigrok-cli, 1 MHz) records the stick, shot, bomb and start lines
(D0-D6), and the board's vertical sync from the supergun's VGA plug (D7), from before power-on. The coin isn't
wired.

- **Vsync:** a 254 µs low pulse at 60.0124 Hz (16,663.2 µs), regular to ±0.6 µs, with no dropped samples. It
  starts 5.68 s after the inputs come alive, which is when the supergun powers on.
- **Bounce:** stick presses chatter for 2.4-2.8 ms; releases are clean. Buttons settle in under 0.05 ms.
- `la_frames.py REC.sr OUT.txt --phase US` writes one input word per board frame: the state PHASE µs after each
  vsync falling edge. `mame_server.lua` with `EVERY=1` stops at every refresh, so MAME can be fed one word per
  frame from reset.
- **Boot alignment matters to the frame.** At Start the game reseeds (seed 0x3039, tick 0), but the global pass
  counter runs on from boot. Starting the same inputs 2, 4 or 8 frames later, relative to boot, moves one RNG
  call by a frame at tick 598-599. So the offset between MAME's refresh and the board's frame must be exact. MAME
  shows its first picture at refresh 577. The video's attract demo, which takes no input, fixes the offset.
- The first recording stopped after 3 min 10 s, probably because the analyzer and the capture shared the Mac's
  USB. Record the video to the LGP2's card, or use 500 kHz.

### Session 2 sync results so far

- **Player 2.** The stick was on the supergun's second port: the score is on the 2P side, and the 2P ship differs
  from 1P's. `mame_server.lua` takes `PLAYER=2` (P2 stick, buttons and start; the coin stays Coin 1). Player 2's
  record is player 1's + 0x280: position 0x0C283A54/58, state word 0x0C283A4C.
- **Boot offset.** MAME refresh r plays analyzer frame r − 518, with the coin at refresh 1548. The video then
  matches MAME frame for frame (correlation 0.99, video = refresh + 301) through the attract demo, coin, start and
  stage intro. The LGP2 records at exactly 60 fps, so it drops one board frame about every 80 s; the first is at
  video 3596.
- **Read time.** The game reads the P2 port (0x04000134) once a frame, on line 241-243. Every 7th frame it reads on
  line 251-252, 0.7 ms later. Against the analyzer, the board's read point for a line-241 read is between −774 and
  −730 µs from the vsync falling edge. Within that window the ship matches the video to the pixel to refresh 2896
  (about 18 s of play). There the board's ship is a frame of movement ahead. The reason isn't settled; MAME's
  slowdown not matching the board's for one frame is one possibility.

### Session 2: exact score to refresh 4095, and the split there

- **Reading the board's score.** The video's 2P score area (crop 110x300 at 1540,780 of the 1920x1080 capture, digit
  places 36 px apart) is read by nearest neighbour against cells labelled with MAME's score where the two agree. Every
  checked frame from 2460 to 3900 agrees. The board's display trails RAM by 0-3 frames, so a frame counts as matching
  when its value is any of MAME's last 5.
- **The fixer.** It plays the analyzer words. At each lasting error (ship more than about 2 px off, or score
  mismatch) it goes back to a buffer checkpoint and tries, for the 40 frames before, the other reading of every frame
  with an edge within 1 ms of the read point, and the neighbouring frame's word. It keeps the best single change or
  pair if it is clearly better. Fifteen changes give an **exact score to refresh 4095**, about 38 s after Start.
- **The split at 4096.** MAME scores two extra 10-point hits, then a 130-point award where the board gets 140.
  - **Not the version:** the board shows "2005/03/22 MASTER VER.." (`ibarao`). The same inputs on `ibara` stay exact
    only to 3800.
  - **Not one input:** every single change in LA 3470-3545 (the other edge reading, the neighbouring word, each
    stick or button bit flipped) moves the split by at most 9 frames. The one exception, dropping Left at LA 3521
    (to 4170), has no analyzer edge within 1.5 ms of the read point.
  - **Not one rand() call:** stepping the seed one call either way before any frame from 3990 to 4092 never helps.
    Before 4020 it breaks the score at 4031, so the RNG agrees with the board's to then.
  - The ship is within a pixel of the board's through 4110. What is left is a shot or collision difference below what
    the picture shows (sub-pixel position, or emulation).
