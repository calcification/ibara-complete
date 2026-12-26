# Session 2, exact to the end of the analyzer data

Session 2 (logic analyzer on the stick, 60 fps capture; ibarao, player 2) now plays in MAME **picture for picture as on
the board** from refresh 2400 to 10618, the end of the analyzer's data: Stage 1 up to the bomb at the boss. The numbers
(analyzer frame r - 518 = MAME refresh r, video v = r + 301 - drops - 4) are those of `../session2`.

| File | What it does |
| --- | --- |
| `words.py` | the analyzer's samples → one input word per refresh, read 770 us before the vsync edge |
| `exact.py` | plays the words in MAME, compares every picture, settles the reads that were too close to call |
| `feed.lua` | plays solved words in one MAME run: trace, screens, or a `-record` run with `RECORDER=tools/mame_record.lua` |
| `holds.lua` | forces lost refreshes (the board's slowdown), through the blitter's busy flag |
| `holdcmp.py` | lost refreshes of the board, MAME's recompiler and the PS2's SLOWDOWN ARCADE, by gameplay tick |
| `boardholds.py` | the board's repeated pictures (lost refreshes), told from the capture's own by their noise |
| `framecmp.py` | whole-picture comparison of a finished `feed.lua` run |

`exact.py` finds all of it from the raw analyzer data in one unattended run of about 8 minutes (52 words settled, up to
refresh 10470; the board's holds after that were placed with `boardholds.py` and `feed.lua`).

What made it work:

- **Compare whole pictures**, not the ship's position. In sync the worst 16x16 block has under a tenth of its pixels
  off; any wrong word shows as 0.2 or more. The older +-2 px check let small errors through, and the game then parted
  hundreds of refreshes later (the old stop at 4096).
- **The read point is 770 us before the vsync edge**, but a few reads come up to 0.9 ms late, and contacts bounce. 52 of
  8,300 words needed settling (42 read later than the read point, 10 earlier; -0.62 to +0.81 ms).
- **Most repeated pictures are the capture's, not slowdown.** The capture repeats a picture (difference 0.2-0.4 levels)
  and skips another later. A picture the board shows twice carries new analog noise (0.8-1.3), and the lag against MAME
  moves +1 and stays. The board has none before refresh 10478.
- **A wrong word can hide.** Against a wall, a second direction moves nothing but the camera's fraction; the error
  shows only when it crosses a pixel (word 9619, seen at 9720). `exact.py` looks back 150 refreshes for these.
- **Use the interpreter (`-nodrc`) with the board's holds forced to replay the board; use the recompiler (`-drc`) for
  MAME's own slowdown.** Both play the same game until the first hold; the interpreter never holds here.
- Once the board holds, a word belongs to a game pass, not a refresh. For the `.inp`, drop the lost refreshes' words
  and shift the rest (the game is then the same pass for pass, without forced holds).

The result (board 9 lost refreshes, MAME's recompiler 5, the PS2 28) is in
[docs/HANDOFF_PCB_SLOWDOWN_2026-12-25.md](../../../../docs/HANDOFF_PCB_SLOWDOWN_2026-12-25.md).

## Other sessions

The numbers above are session 2's. For another recording, `words.py` and `exact.py` take them from the environment:

- `K0`: refresh = analyzer frame + K0. It changes with the power-on (session 2: 518; session 3 of 2026-12-26: 477).
- `COIN`: the refresh of the coin, which is not wired. The credit shows about 12 refreshes later.
- `OFF`, `DROPS`: where the capture sits against MAME, and the video frames it dropped (may be empty).
- `KEEP`: save points held in memory (12, some 4.7 GB per solver; three at once need 9 on a 16 GB machine).
- `MASK`: parts of the picture not judged in a range of refreshes (see `exact.py`).
- `BAD`: how much of a 16x16 block may differ in a picture that fits (0.14; 0.2 for the captures of 2026-12-26).
- `LEVELS`: the capture's gray as offset and slope of MAME's ("9,.712" for the captures of 2026-12-26). Without it the
  STAGE 1 card alone reads as a mismatch there.

To find them: play MAME without inputs and match its attract pictures to the capture (OFF), see where they part (COIN)
and where the title cuts to black (Start + 5 refreshes, so K0), then try K0 +-2 with `exact.py`. A capture named `*.u8`
is 320x240 gray already. Each running `exact.py` takes about 4 GB. Where the board loses many refreshes in a row,
start from all its repeats as `--holds` (video frame - OFF + 1), leaving out runs of four or more (a still picture): one
or two at a time is all `exact.py` tries. In those captures a board repeat differs by 0.1-0.7 levels, and the capture's
own copies by 0.0. Two repeats in a row are two holds. Not every
repeat is a lost refresh: in a stage's intro the scenery moves every other refresh in MAME too.

`AUTO=1` reads the lost refreshes off the capture instead of trying them: `exact.py` plays 100 refreshes ahead, finds which
pass's picture each video frame shows, and holds where the video repeats a picture and does not catch up. `ZERO` is the
"steady place" its log names (give it when starting inside a slow stretch), `--slips` takes an earlier run's OUT.slips: from
such a refresh on, every control read is one refresh older (seen after a lost refresh; the picture then runs one more
refresh behind the controls).

When nothing fits, `exact.py` tries the last few stick changes each up to two refreshes earlier or later ("beam" in the log).
Look at every single loss it reports in a calm scene: it can be a picture the capture itself copied.
