# Handoff: the board's session plays on the PS2, and the first exact slowdown comparison (25 December 2026)

Follows [HANDOFF_PCB_TO_PS2_2026-12-25.md](HANDOFF_PCB_TO_PS2_2026-12-25.md); its steps 1-4 are done for session 2.

## What works

| Link | Check | Result |
| --- | --- | --- |
| board → MAME (ibarao) | every picture of the capture against MAME's, refresh 2400 to 10618 (the end of the analyzer data) | the same, but for a few pictures the capture itself skipped or repeated |
| MAME → `.inp` | the recording played back alone | identical, 10,610 frames |
| MAME → PS2 (PCSX2, ARCADE '05) | `run_pipeline.py`, 8,499 updates | seed, position, score, enemies, bullets, types, rank and scroll match on all of them; replay ends OK |

The PS2's items pool fingerprint differs in two stretches (836..2430, 2492..4606), the harmless difference that
`research/phase61` describes. The stretch is Stage 1 up to the bomb at the boss. How the sync was solved, and with
which tools: [tools/pcb_tap/sync/session3/README.md](../tools/pcb_tap/sync/session3/README.md).

## Slowdown on the same game: ticks 326..8818

| | Refreshes lost | Where |
| --- | ---: | --- |
| Board | **9** | the bomb: ticks 8688, 8689, 8691*, 8693, 8695, 8697, 8699, 8701, 8703 |
| MAME `-drc` | 5 | 8688, 8689, 8691, 8693, 8697 |
| MAME `-nodrc` | 0 | |
| PS2 SLOWDOWN ARCADE | **28** | 25 at the bomb (8688..8709 every update, then 8711, 8713, 8715), and 1187, 1190, 1194 |

\* This one falls where the capture skipped pictures: it is in refreshes 10482..10485 (ticks 8690..8692). The count
of 9 is sure (the lag against MAME, and the game stays in sync to the end only with all 9). 8691 is the choice that fits
the pattern. The other eight show in the video as pictures the board drew twice.

So **the PS2 slows down about three times as much as the board here**, and MAME a little over half as much.

The PS2 model's own cost figure orders the updates correctly: every update the board held costs 20.33 ms or more, every
one it did not hold 19.58 ms or less (8,493 updates). The model holds from about 16.57 ms (`COST_DEADLINE_NS`). On this
stretch a deadline of 20 ms would give the board's 9 holds and no others.

**That is one event, a bomb.** It does not say whether the model's cost is too high for bombs only (then the bomb's
terms need work) or everywhere (then the deadline does). MAME's holds are a subset of the board's, so the earlier fit
to MAME's timing is not what makes the PS2 hold too often here: the model also overshoots MAME.

## For the user to decide

Nothing in the PS2 build was changed. Options:
1. More board data first (recommended): sessions with the analyzer that reach heavier parts (Stage 2 on, bullets
   cancelled by a bomb, Stage 6).
2. Move the deadline to about 20 ms now. It fits this session, but would also weaken slowdown elsewhere, where the
   model was fitted to MAME and no board data says what is right.

## Next steps

- Measure this run's per-update cost in MAME (`research/phase51/mame_cv1k_probe.patch`) and compare it with the model's
  at ticks 1187..1194 and 8688..8715, to see which term overshoots.
- `boardholds.py` finds the board's lost refreshes from the video alone. The rest of session 2's video, after the
  analyzer stops, and the full-run video can be scanned: they say where the board slows, though not on which inputs.

## To repeat it

The recordings, ROMs and everything made from them stay out of the repo. With the analyzer data as `a.npy` and the
capture as 960x720 gray frames from video frame 2690 (`h.gray`), `X=tools/pcb_tap/sync/session3`:

    python3 $X/boardholds.py h.gray 2690 repeats.txt all
    PCBSYNC=... python3 $X/exact.py a.npy h.gray 2690 repeats.txt WORK OUT      # OUT.words; stops where it cannot decide
    # the interpreter never holds, so from the board's first hold on the lag grows: list those refreshes in HOLDS
    WORDS=OUT.words HOLDS=board.holds TRACE=board.txt LAST=10618 mame ibarao -nodrc ... -autoboot_script $X/feed.lua
    WORDS=OUT.words TRACE=drc.txt LAST=10618 mame ibarao -drc ... -autoboot_script $X/feed.lua
    # the .inp: words by game pass (the lost refreshes' words dropped, the rest moved up)
    WORDS=pass.words RECORDER=tools/mame_record.lua IBARA_REC=run.txt mame ibarao -nodrc -record run.inp ...
    python3 research/phase56/run_pipeline.py P --run run.txt --inp run.inp --nodrc --empty-nvram --template T.card ...
    python3 $X/holdcmp.py board.txt drc.txt P/x/run/slowdown.txt

- The trace disc needs `--define SLOWDOWN_TRACE` as well: `run_pipeline.py` does not add it, so build the disc with
  `research/phase55/build_trace_disc.py` and put it in P as `trace.iso` / `trace.json` first.
- The template must be an **Arcade** replay in a folder named `BISLPM-66301RA...`: under `RN...` the PS2 plays it as Noir
  and it parts at once. A minute of Arcade play in PCSX2 makes one (`tools/pcsx2_session/liverec.sh`).
- `run_pipeline.py --holds` (forced holds in every MAME pass) is there but was not needed, and has not been run.
