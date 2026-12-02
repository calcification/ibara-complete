# MAME reference for slowdown (2 December 2026)

Use **MAME master at commit `50a26b443865e03d4fd4f6c0291586fc3918b541` (2 December 2026)**, built with only the
CV1000 driver, as the arcade slowdown reference. Pin the commit in every result.

## Why master, not a release

The newest release is 0.289 (31 July 2026). Every CV1000 and SH-3 timing change since then is only in master:

| Commit | Date | Change |
| --- | --- | --- |
| `69fb86bd` (#15685) | 2026-08-21 | SH7709S background cycle accounting and bank conflict checks |
| `957db015`, `a60f95ea`, `a5cc550d` | 2026-08-08/09 | SH DRC and interpreter cycle counts, delay slots, SLEEP on the DRC |
| `5948b7f6` (#16063) | 2026-09-09 | SH7709S cache port contention |
| `bc671bf7` (#16274) | 2026-10-07 | CV1000 blitter bus request gaps between uploaded chunks |
| `4d62a436` | 2026-10-15 | SH cycle accounting fix for branches and delay slots |

Measured against a real Ibara PCB with buffi's 20-test CV1000 benchmark, as tabulated by the spelunkomp project
(it built MAME from master "as the newest CV1000 code is in no release yet"): current MAME's mean error is **7.5%**,
against **27.7%** for shmupmame 5.4. The blitter and mixed game workloads are within about 1% (RAMP GAME 1,701 vs
1,694; GAME FRAME 171.8 vs 171.3 fps). The remaining error is CPU-bound: CPU LOGIC ramp 2,135 vs 1,503 (MAME 42%
fast), CPU MEMORY 14.7 vs 20.1 MB/s, CPU FLUSH 604 vs 886 µs. So MAME master still slows down less than the board where
the game is CPU-bound, and about right where it is blitter-bound. research/phase22 found 0.289 within 0.5% of the board
on the two mixed workloads, with CPU LOGIC 54% fast.

Not MAME: spelunkomp, a native port of the CV1000 games, reports a 0.7% mean error against the same board. It does not
run arbitrary inputs from a script, so it cannot replace MAME here; it is a cross-check if it ever does.

Sources: [spelunkomp benchmark table](https://github.com/zmnpl/spelunkomp) ·
[buffi's PCB benchmark](https://buffis.com/arcade/benchmarking-cv1000-pcb-vs-mame-and-mister/) ·
[Shmupmame 5](https://shmupmame.wordpress.com/2026/03/06/shmupmame-5/) · MAME `git log mame0289..master` for
src/mame/cave/cv1k*.cpp and src/devices/cpu/sh.

## Build

```sh
git clone https://github.com/mamedev/mame.git && cd mame
git checkout 50a26b443865e03d4fd4f6c0291586fc3918b541
make SUBTARGET=cv1k SOURCES="$(ls src/mame/cave/cv1k*.cpp | paste -sd,)" NOWERROR=1 OPTIMIZE=2 SYMBOLS=0 -j"$(nproc)"
```

The result is `./cv1k`, a MAME that knows only the CV1000 games.

## Playing PS2 replays in it

```sh
python3 tools/mame_slowdown.py CARD.mc2 OUT_DIR --mame ./cv1k --rompath ROMS [--invincible]
```

`tools/replay_inputs.py` exports each replay's inputs per game update; `tools/mame_replay.lua` coins in, picks the
recorded ship and type on Black Label's select screen, confirms it so that Stage 1 starts on the replay's own stage
tick, then feeds one recorded update per Black Label game update and logs each refresh without one. Only Noir replays
are played (Arcade and Arrange have no Black Label counterpart).

## First result (2 December 2026)

The user's hardware Noir replay (format 8, 12,244 updates, Stage 1 into Stage 2), `--invincible`:

| MAME | Held refreshes | Where |
| --- | ---: | --- |
| 0.264 (Ubuntu package) | 0 | none |
| master `50a26b44` | 15 | updates 6,900–6,959, late in Stage 1 (Stage 2 starts at update 7,502) |

Two master runs gave identical results. Stage 1 started on the replay's own stage tick (511) in both. Without
`--invincible` the arcade player died at update 464 in 0.264, where the PS2 run went on: the two games drift apart
quickly, so compare slowdown stretch by stretch, not as one run.
