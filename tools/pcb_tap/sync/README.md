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
