# PCB session → MAME in sync (work in progress)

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
