# Session 2 scratch scripts (as used, not cleaned up)

These are the working scripts from the session 2 sync (logic analyzer + video). They were run from a scratch
directory laid out as:

    $S/s2/        these scripts, run with cwd here; work dirs w_* are created here
    $S/la2/a.npy  the analyzer samples (uint8 per µs; bits 0-6 = U D L R B1 B2 Start, active low; bit 7 = vsync)
                  made from session2.sr: the logic-1-N chunks of the zip, concatenated in order
    $S/v2/v.gray  the capture, 320x240 gray: ffmpeg -i VIDEO -vf crop=1381:1080:269:0,scale=320:240:flags=area,format=gray -f rawvideo v.gray
    $S/v2s/sc.gray the 2P score area, 110x300 gray: ffmpeg -i VIDEO -frames:v 11000 -vf crop=110:300:1540:780,format=gray -f rawvideo sc.gray
    $S/pcbsync    PCBSYNC (ext/mame/cv1k, ibara_rom/)

Paths inside the scripts are relative to that layout (for example `../v2/v.gray`, `w_rl1/error.log`). All need
`PCBSYNC`, `MAME_SYSTEM=ibarao`, and most set `PLAYER=2` and `EVERY=1` themselves.

Order used:
1. `run.py` / `la_frames.py` (in ..): per-frame words from the analyzer at a fixed phase (`fp-750.txt` etc.).
2. `readlog.py FRAMES WORK 518 1548 N`: logs the beam line of every P2 port read (debugger watchpoint, `-nodrc`).
3. `build_rt.py ERRORLOG 518 -805 OUT`: words sampled at each frame's actual read time (TAU0 −805 µs). Gives `rt805.txt`.
4. `lafix.py IN OUT WORK LO HI`: the streaming fixer (ship offset + exact score). `lf3snap.txt` = rt805 plus the 15 fixes
   listed in ../README.md ("fixes in lf3snap").
5. `vocr.py` + `vknn2.py`: the board's score from `sc.gray` (nearest neighbour on digit cells, trained on MAME's score
   where they agree). Output `vscore2.npy` (video frame -> value, margin).
6. `scorecmp.py`, `firstsplit.py`: where MAME's score parts from the board's.
7. `ssearch.py`, `seedprobe.py`: single-change and RNG-step searches at the split.
8. `lafix_close.py`: close (not exact) matching with whole-screen correlation, to keep MAME near the board.
9. `passlog.py`, `bursts.py`, `fgrab.py`: MAME pass counter per refresh, slowdown-burst comparison, full grabs.
