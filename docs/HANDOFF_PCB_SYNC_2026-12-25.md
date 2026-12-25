# Handoff: PCB recording → MAME → PS2 replay (2026-12-25)

## Goal

Produce a **PS2 replay of a real PCB run that plays the same game as the board**, so that slowdown on the PCB and on
the PS2 can be compared on the same run, frame by frame. The route is: PCB inputs (logic analyzer) → MAME `ibarao` in
exact sync with the board's video → arcade log (`tools/mame_record.lua`) → `tools/mame_to_replay.py` → PS2 replay.

**When you stop, write your own handoff the same way** (a dated `docs/HANDOFF_*.md`: what was tried, what was found,
where it stands, the next step), commit it and push it.

## Rules that carry over

- The user's recordings (videos, `.sr` analyzer files) and everything derived from them (frame files, `.npy`, score
  reads, input files) stay in scratch. **Never commit them.** Code and notes only.
- Never commit ROMs, disc images or anything derived from them. `scripts/check_repository_safety.py` must pass.
- Replay-visible changes need a format bump in both `ps2/hooks/rpl.c` (RPL_FORMAT) and `tools/mame_to_replay.py`
  (FORMAT). It is 1029; the keen-euler session holds 1030; this line of work took 1031+.
- Commit with `git commit -qm "..." -- paths`; no amend, no force-push; no PR unless the user asks.

## First thing to settle: the board is `ibarao`, the PS2 pipeline is `ibara`

The user's board shows "2005/03/22 MASTER VER.." with nothing after it: **`ibarao`** (U4 CRC `8e6c155d`), not the
2006 update `ibara` (U4 `d5fb6657`). Session 1 and session 2 both confirm it by behaviour (ibarao stays exact much
longer: 3109 vs 2402 in session 1, 4095 vs 3800 in session 2).

The PS2 replay work (`research/phase49`, `phase56`, `tools/mame_record.lua`, `tools/mame_to_replay.py`, the
`docs/HANDOFF_TO_CODEX_2026-12-02_ARCADE_SYNC.md` flow) was built on `ibara`, and **ibarao's game data sits 0x30 bytes
above ibara's** (seed 0x0C1F61A8, pass counter 0x0C2862C8; `mclient.py` handles it with `RAM_SHIFT`). The two
programs' RNG first differs at pass 2213. Before any sync work pays off you need to know:
1. Does the PS2's Arcade (Original) mode follow `ibarao` or `ibara`? Play one MAME `ibarao` run and one `ibara` run
   (same inputs) through the PS2 replay pipeline and see which one the PS2 matches past ~2213.
2. If the PS2 follows `ibara`, an `ibarao` PCB run cannot become an exact PS2 replay without the PS2 taking ibarao's
   behaviour. Report this to the user before going further.
3. Either way `mame_record.lua` / `mame_to_replay.py` need the 0x30 shift (or a system switch) for ibarao logs.

## Data (all in the user's Dropbox, root folder, or uploaded to the chat)

| Item | Where | Notes |
|---|---|---|
| Session 2 video (Dec 23) | Dropbox `/20261223-002511-2.mp4` (2.3 GB, 270 s, 60.000 fps, 1920x1080) | Game area x 269..1650, sideways. LGP2 capture. |
| Session 2 analyzer | `session2.sr` — **uploaded to the chat, not in Dropbox.** Ask the user to re-upload it. | sigrok, 1 MHz, 8 ch: D0 U, D1 D, D2 L, D3 R, D4 Shot, D5 Bomb, D6 Start, D7 Vsync; active low. Coin not wired. Stops at 189.7 s (USB contention). |
| Session 1 video (Dec 10) | Dropbox `/20261210-144319.mp4` (1.7 GB, 194 s) | With the USB tap log (session 1, see `tools/pcb_tap/sync/README.md`). |
| Full run video (Dec 18) | Dropbox `/20261218-154211.mp4` (11.8 GB, 22:42) | A whole game to the ending. No analyzer. |
| ROMs | Dropbox `ibara.zip` (holds `ibara_u4` and `ibarao/ibarao_u4` plus the shared u2/u23/u24) | Never commit. |

Stream videos with ffmpeg straight from a Dropbox temporary link (Dropbox `download_link`); the disk is small.

## What is established (session 2)

Details in `tools/pcb_tap/sync/README.md`, sections from "Session 2: logic analyzer with vertical sync".
- **Player 2.** The user plays on the supergun's 2P port. `mame_server.lua` `PLAYER=2` (P2 controls and start; coin
  stays Coin 1). P2 record = P1's + 0x280: x 0x0C283A54, y 0x0C283A58 (minus camera), state 0x0C283A4C, score
  0x0C283CB4 (ibarao addresses).
- **Alignment.** MAME refresh r plays analyzer frame r − 518 (frame k = k-th vsync falling edge). Coin at refresh 1548
  for 6 frames. Video frame = refresh + 301, minus one for each capture drop (the LGP2 records 60.000 fps against the
  board's 60.0124 Hz: first drop at video 3596, then about every 4832 frames).
- **Read time.** The game reads the P2 port 0x04000134 once a frame, usually at beam line 241 (some frames 242-243,
  about one in seven at 251-252, 0.7 ms later). The board's read point is about **−805 µs from the vsync falling edge
  for a line-241 read**; per-frame read lines come from a debugger watchpoint run (`session2/readlog.py`).
- **Exact sync to refresh 4095** (about 38 s after Start): analyzer words at each frame's read time plus 15 automatic
  fixes (listed in the README). The ship matches to the pixel and the score to the point (score read from the video,
  `session2/vocr.py` + `vknn2.py`; the board's display trails RAM by 0-3 frames).
- **The split at 4096.** MAME lands two extra 10-point hits and gets 130 for a kill where the board gets 140. Ruled out:
  the program version; any single input change in LA 3470-3545 (one exception, dropping Left at LA 3521, reaches 4170
  but has no analyzer edge near the read point); a one-call RNG step at any frame 3990-4092 (the RNG agrees to at
  least 4020). The ship is within a pixel through 4110.
- **Close (not exact) matching** (`session2/lafix_close.py`, whole-screen correlation) keeps MAME near the board to
  about refresh 6200; there MAME kills a 5,000-point enemy 140 frames earlier than the board, and they drift apart.

## Ideas not yet tried for the split

- Several simultaneous input changes (pairs/triples) chosen by score, over a wider window (LA 3400-3600).
- Shots and collisions below the picture: compare MAME's shot objects with the board's shots in the video near 4096
  (the shot sprites are visible); sub-pixel ship position (MAME's 16.16 coordinates) against the board's.
- The recompiler against the interpreter (`-nodrc`) from a buffer state before 4096: session 1 found them identical
  for 209 passes, but check at this split. Also MAME master vs the build in `PCBSYNC`.
- The every-7th-frame late read (line 251-252): its 0.7 ms shift is in the candidate windows, but whether the board
  has the same read schedule as MAME near 4096 was never measured.

## Slowdown measurement from video (for later, and a caveat)

`tools/pcb_tap/slowdown/video_slowdown.py` counts repeated pictures during moving scenes. On the Dec 18 run it finds
about 2% skipped updates overall, peaks of 20-32% over 2 s near 6:20, 7:30, 15:20-15:47, 16:17 and 17:31-17:40, and a
capture artefact of ~7 repeats every 32.0 s (`--art-period 32 --art-phase 38.7`). **Caveat:** session 1's notes
(README "Pipeline", step 2) found that a *board* hold carries analog noise (few changed pixels, mean ≥ 0.3), while an
*exact* copy (mean < 0.3) is a capture repeat. `video_slowdown.py` does not separate the two, so its counts may include
capture repeats. Apply that split before using its numbers.

Earlier work (`docs/MAME_REFERENCE.md`, `research/phase22`) found MAME runs CPU-bound work 42-54% fast against a real
Ibara PCB in a benchmark, and the PS2's SLOWDOWN ARCADE model (`research/phase51`-`56`) was fitted to MAME. So MAME
probably slows down less than the board where the game is CPU-bound — exactly what an exact PCB→PS2 replay would show.

## Code

- `tools/pcb_tap/sync/mame_server.lua` (`PLAYER=2`, `EVERY=1`, `X` debugger command), `mclient.py`, `la_frames.py`.
- `tools/pcb_tap/sync/session2/`: the session 2 scripts as used (see its README for the scratch layout and order).
- `tools/pcb_tap/slowdown/video_slowdown.py`.
