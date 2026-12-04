# Project status

Updated 2026-12-04 (UTC) at commit `98de97f`, branch `claude/ibara-black-label-ps2-rm9qnw`.

**Rule for every session (Claude or Codex):** read this file and `git log --oneline -20` before reporting status, and
update this file in the same commit as any change it describes. Facts here must be checkable against a commit. The
full dated list of every commit, by whom and on which branch, is in [docs/HISTORY.md](docs/HISTORY.md)
(regenerate with `python3 scripts/history_log.py > docs/HISTORY.md`).

## The 1.0 plan (agreed 2026-12-04)

Parity is no longer the bar for 1.0. 1.0 needs:

1. **Frozen game logic.** One replay format for the release, recorded runs made on it.
2. **Stage-by-stage parity on the recorded runs.** Each stage starts both machines from the PS2's state at stage
   entry (research/phase53), so a difference in one stage does not spoil the next. Target: Stages 5 and 6 first,
   for slowdown.
3. **Slowdown settled on Stages 5 and 6** against MAME, with PS2 and arcade in lockstep there. MAME's CV1000 timing
   is an approximation; the PCB is the later reference (PCB input player, `2d20e96`).
4. **One Noir run with parity** against MAME's Black Label.

After 1.0: parity on the remaining stages, slowdown against the PCB.

## Done toward 1.0

| Date | Who | Commit | What |
| --- | --- | --- | --- |
| 12-02 | Claude | `9013d7e` | Each game starts from the arcade's random seed (K88) |
| 12-02 | Claude | `a77b080` | OPTION > GAME SETTING with three rows, each PS2 / ARCADE (K89) |
| 12-02 | Claude | `302b0e4` | RANK ARCADE: the original arcade's rank (K90) |
| 12-02 | Claude | `a2da6e7` | SLOWDOWN ARCADE: per-update arcade cost model decides each hold (phase 51) |
| 12-02 | Claude | `dde1021` | SLOWDOWN ARCADE in Noir and Arrange too (K93) |
| 12-02 to 12-03 | Claude | `67de154` to `6cbca88` | RNG ARCADE draws as the arcade (K92, K96-K101, formats 13-24) |
| 12-03 | Claude | `b8cc120` | ARCADE MODE > CONFIG: EXIT works again (row number after the SLOWDOWN row was removed; test added) |
| 12-03 | Claude | `3bab2da` | Stage 2 freeze fixed (any ship, RNG ARCADE on): the cover-grid hook overwrote a leaf routine's return address |
| 12-03 | Claude | `d0b319b` | Format 25: the arcade's full-speed Left step on diagonals |
| 12-03 | Claude | `9ef907e` | Format 26: three enemy/shot rules; **Stage 1 parity on route M1** (seed to 6862, play fields to 6926) |
| 12-04 | Claude | `d9ba3a1` | Format 27: burst allocator; **Stage 2 parity on M1 for the first 2,200 updates** (every compared field) |
| 12-04 | Claude | `98de97f` | GAME SETTING row renamed RNG -> GAME LOGIC (menu text only) |

Route M1 is the user's Dyne P2 Arcade replay (format 24, 20,508 updates).

## In progress

- **Rest of Stage 2 on M1.** A full-length PS2 trace playback is running to export Stage 2 past update 2,200 for the
  MAME comparison (started 2026-12-04 00:25 UTC). Result not in yet.

## Left for 1.0

| Item | State |
| --- | --- |
| Stage 5 entry in the phase 53 fixture (Stages 2, 4, 6 exist) | Not started |
| Replays that reach Stages 5-6, recorded on the latest build | Needed from the user |
| Lockstep on Stages 5 and 6, then slowdown calibration there | Not started |
| Noir lockstep against MAME's Black Label | Not started; no Black Label parity work done yet (largest unknown) |
| Freeze the logic, record the release runs, write up results | After the above |

## Replay formats

Each recording keeps the rules of the format it was made with, so older replays play back as recorded.

| Format | Change |
| --- | --- |
| 8 | Bomb wait |
| 9 | Frames without an update (CONTINUE and pause kept) |
| 10 | Checkpoints every 512 updates |
| 11 | Boss-clear roses |
| 12 | GAME SETTING options |
| 13 | RNG ARCADE's arcade draws (rng_arcade.c) |
| 14 | SLOWDOWN ARCADE in Noir and Arrange |
| 15 | Black Label mixed rose merges |
| 16 | RNG ARCADE's bounded draws |
| 17 | RNG ARCADE scales every bounded draw |
| 18 | Cover-grid residue |
| 19 | Depth-grid residue |
| 20 | Effect allocation retries |
| 21 | Script op 3 scroll term |
| 22 | The other two effect allocators |
| 23 | Rose float phase and 16-bit bounded draws |
| 24 | Kind-18 explosion size |
| 25 | Full-speed Left step on diagonals |
| 26 | Types 9 and 12 run off screen, type 75 turns after its event, a piercing kill ends the shot |
| 27 | Burst allocator keeps its cursors on a failure |

(Format 4, `164c4b1`, added loader gates and the fuller start state; formats 5-7 are in `git log -S RPL_FORMAT -- ps2/hooks/rpl.c`.)

## Codex branches not merged

| Branch | What |
| --- | --- |
| `codex/arcade-even-stage-parity` | K104 Stage 2/4 parity findings (handoff used for Stage 2) |
| `codex/arcade-input-route` | Original Ibara inputs across MAME and PCSX2 |
| `codex/arcade-slowdown-hardware-test` | Controller-triggered slowdown hardware test |
| `codex/boss-clear-rose-tests`, `codex/noir-boss-roses` | Black Label boss-clear rose measurements |
| `codex/opl-mmce-pad-test`, `codex/iso-mmce-read-test` | Standalone OPL / MMCE testers |
| `codex/kuro-practice`, `codex/phase3-boot-validation`, `codex/noir-replay-late` | Early work, superseded or cherry-picked |

## How the project got here (by day)

Every commit is in [docs/HISTORY.md](docs/HISTORY.md). Totals: Claude 228, Codex 79, Josh's account 34 (includes
Codex sessions run as that account), initial import 2.

- **11-20.** Josh's account: research handoff, homebrew boot paths, launcher, progressive video. Claude: arcade vs Black
  Label code delta, EE code-injection pipeline, SH-3 to EE matcher, first Black Label features (K01-K12: XTC, weapon
  stock, shot levels, rank, enemy HP and fire timers), stage comparison tools, one-command ISO build.
- **11-21.** Claude: Black Label pods, held fire, shot cap, KURO in Mode Select, Tate/240p video, rank gauge, in-game
  options, instant KURO, bullet cancel, rank bar, ship select research. Josh's account: KURO navigation and patcher.
- **11-22.** Claude: ship select screen, hit sparks, graze sphere, XTC popup, ISO-size rule. Josh's account: KURO
  exit/rank/save fixes, Tate patcher, ship select before takeoff.
- **11-23.** Josh's account: NOIR MODE plaque and label, HUD, Game Over and save isolation, P2 joins. Claude: skip
  NOW LOADING (K40-K41), select theme decoder. Codex: slowdown hardware test.
- **11-24.** Codex: arcade slowdown deadlines and draw-cost fit, Noir XTC pods. Claude: select theme, Noir rank,
  stages 3-6 vs Black Label, PCB input tap kit, single loop.
- **11-25.** Claude: two-player select, Noir key config, Arrange CONFIG rows, graze sound, XTC glow, select screen
  backdrop and animation, stage music. Codex: stage logs, stage 6 rose timer, Hadou checks.
- **11-26.** Codex: stage 6 rose barrage, shot contacts, 80 seeded damage captures, pod rates, homing traces, logo
  capture. Claude: Hadou drops, stage 6 rose form (K58), two-player takeoff (K59), piercing shots (K60), homing
  headings (K61), load screens closed (IOP-bound).
- **11-27.** Claude: input lag (3 frames, same as MAME), replay experiment.
- **11-28.** Claude: a game starts clean (K62), memory card module, replays recorded/saved/played (K63-K65), format 4.
  Codex: Noir replay drift traced and fixed.
- **11-29.** Claude: freeze after the Stage 3 boss fixed (replay buffer moved). Codex: boss erase animation, Noir
  restart, Arrange replay settings, Auto Bomb, boss health bars, config persistence.
- **11-30.** Codex: OPL/MMCE testers, hardware feedback fixes, restart boundaries, K77.
- **12-01.** Codex: K78-K79 (config save, Practice loadouts), input verification. Claude: reproducible builds, RAM
  canary, K80-K84 (Practice popups, CONFIG rows, replay checker, boss bars, CONTINUE/pause in replays).
- **12-02.** Claude: checkpoints (K85), pauses/roses (K86), NOIR needs the BL ROM set (K87), lockstep with MAME
  (phase 49), arcade seed/settings/rank (K88-K90), PCB input player, slowdown cost model and SLOWDOWN ARCADE (phase
  51, K93), one RNG generator (K92), Noir rose popups (K94). Codex: loader waits, rank rules and creep, slowdown
  predictors, Stage 1 RNG traces.
- **12-03.** Claude: RNG ARCADE rules (K95-K101, formats 21-24), CONFIG EXIT fix, Stage 2 freeze fix, formats 25-26,
  Stage 1 parity on M1. Josh's account (Codex): K104 Stage 2/4 parity handoff.
- **12-04.** Claude: format 27 and Stage 2 parity (first 2,200 updates), GAME LOGIC rename, this file.
