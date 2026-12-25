# Handoff: an exact PCB → PS2 replay, to compare slowdown (2026-12-25)

## The goal

Make a **PS2 replay of a real PCB run that plays the same game as the board**, update for update. Then compare
where the board slows down with where the PS2's SLOWDOWN ARCADE slows down, on that same game.

The route:

    board inputs (logic analyzer / USB tap) + board video
        → MAME ibarao, fed those inputs so that it plays the board's game exactly
        → tools/mame_record.lua log + MAME .inp (-record)
        → research/phase56/run_pipeline.py → ARCADE '05 PS2 replay, checked in PCSX2 against MAME
        → board holds (from the video) against the PS2's holds, per update

**The PS2 half is done.** The remaining work is the first arrow: a clean PCB → MAME sync. After that comes a short
bridge script, then the slowdown comparison.

**When you stop, write your own dated `docs/HANDOFF_*.md`** (what you tried, what you found, where it stands, the next
step), then commit and push it.

## Read these first

1. `docs/HANDOFF_PCB_SYNC_2026-12-25.md`: the previous sync agent's handoff. It covers the data, the alignment, the
   exact sync to refresh 4095, the split at 4096 and what was ruled out. Its section "First thing to settle" is
   **answered**; see below.
2. `tools/pcb_tap/sync/README.md`: the whole sync history, from "Session 2: logic analyzer with vertical sync" on.
3. `tools/pcb_tap/sync/session2/README.md`: the session 2 scripts, their scratch layout and the order they were run.
4. `research/phase61/README.md`: ibarao against ibara, and the PS2's ARCADE '05.
5. `tools/pcb_tap/README.md`, "A PCB session as a PS2 replay": the one earlier PCB → PS2 bridge (P1, ibara, per pass).

## Settled: the PS2 can play ibarao exactly

The board is `ibarao` (2005/03/22, U4 CRC `8e6c155d`). The PS2 now has **GAME LOGIC ARCADE '05**, which plays
ibarao's program (research/phase61). Only two differences from ibara mattered:
- Ship types 5 and 6 at shot level 2 fire 4 shots, not 3.
- The startup memory bytes the cover grid reads (the patcher takes them from ibarao_u4).

Proof: 17 of the user's runs were played on MAME 0.289 ibarao (`-nodrc`, empty NVRAM) and converted, then played in
PCSX2. All 17 match MAME on every lockstep column (seed, scene, tick, position, score, enemies, bullets, types, rank,
scroll) to their game over.

The tools take ibarao as they are:
- `tools/mame_record.lua`, `mame_rows.lua`, `mame_players.lua` and `research/phase56/mame_gates.lua` apply the
  +0x30 data shift themselves.
- `run_pipeline.py` reads the set from the `.inp` header and stops if the log was made on another set.
- `mame_to_replay.py` makes an ibarao run an ARCADE '05 replay (game_opts 31, format 1030).

So **any MAME ibarao run you can make to match the board becomes an exact PS2 replay with no more PS2 work.** The PS2
side was tested with one-player and two-player runs (run 6 is a two-player run), and continues work too. The user
plays on the **2P side**: a lone player 2 from these board sessions hasn't been through the pipeline, so check that
early.

## Where the sync stands (from the previous handoff)

- MAME refresh r = analyzer frame r − 518. Coin at refresh 1548. Video frame = refresh + 301, minus capture drops.
- The board reads the P2 port at about −805 µs from the vsync falling edge (line 241). Per-frame read lines come from
  a watchpoint run.
- **Exact to refresh 4095** (about 38 s after Start) with `session2/lf3snap.txt`: the analyzer words at each frame's
  read time plus 15 automatic fixes. Ship to the pixel, score to the point.
- **The split at 4096:** MAME lands two extra 10-point hits, and scores 130 for a kill where the board scores 140.
  Ruled out: the program version, any single input change in LA 3470-3545, and a one-call RNG step at 3990-4092.
- Close (not exact) matching stays near the board to about refresh 6200.

## The plan

### 1. Build the bridge first, with what is already exact (small; do this first)

Turn a fed MAME session into the pipeline's inputs. Nothing does this yet for this data:
- `tools/pcb_tap/pcb_record.lua` (= `mame_record.lua` + `pcb_passes.lua` under `-record`) is **P1-only,
  ibara-only** (the pass counter 0x0C286298 with no +0x30) and **per pass**.
- The session 2 sync feeds **P2 words per refresh** through `sync/mame_server.lua` (`PLAYER=2`, `EVERY=1`).

Write a recorder like `pcb_record.lua`: `dofile` `tools/mame_record.lua`, then a feed that applies the session 2
words to P2's fields at the same in-frame time `mame_server.lua` uses. Run it on **ibarao** with `-record run.inp`,
`-nodrc`, an empty NVRAM folder, empty cfg and `-noreadconfig -noplugins`, exactly as `research/phase61` recorded the
runs. Then:
1. **Check that the `.inp` repeats the feed.** Play `run.inp` back with `mame_record.lua` alone. The log must equal
   the fed one (seed, tick, score, positions every frame). If it doesn't, the feed's timing inside the frame
   isn't what the `.inp` captures; fix that before anything else.
2. Run `research/phase56/run_pipeline.py WORK --run run.txt --inp run.inp …` (see "Commands" below). Play to refresh
   ~4095 and stop. The converter handles a log that ends mid-play: the last update owns only its own frames.
3. Expect a PS2 replay that matches MAME for the ~2,000 updates of the exact stretch. That proves the whole chain
   on board data: **board = MAME** (session 2) and **MAME = PS2** (the pipeline) give **board = PS2** for that
   stretch.

Note the session-2 bridge's numbering: frame/refresh offsets (518, 1548, +301) are MAME refreshes from power-on,
and the pipeline's update numbers start at Stage 1's first tick.

### 2. Push the exact sync past 4096

Try the previous handoff's untried ideas first: input pairs or triples over LA 3400-3600, chosen by score; shots
against the video near 4096; sub-pixel position; `-nodrc` against the recompiler at the split; the every-7th-frame
late read. Two more, from the ibarao work (both untested guesses):
- **RAM at power-on.** MAME starts work RAM in the same state every time; a real board's RAM holds whatever it powered
  up with.
  ibarao reads startup bytes it never writes: the cover grid reads the u4 copy's leftovers (research/phase61). Any
  other field read before it's written would differ on the board, and the differences could show up late. Look for
  reads of never-written RAM in the 4000-4096 window (a MAME watchpoint run, as in phase61). Check enemy hit and
  score code first, since the split is two extra 10-point hits and a 130/140 kill.
- **Score per kill.** 130 against 140 for one kill is a 10-point difference in one award. Find the code that scores
  that enemy (the arcade enemy update table is ibara 0x0C1D9668, ibarao +0x30) and see what decides 130 against 140
  (a hit count, a timer, the shot type that landed). That turns the split into one question about one variable.

### 3. Once the game slows down, feed by game pass, not by refresh

A per-refresh feed only works while the board and MAME hold on the same refreshes. MAME slows down **less** than the
board (`docs/MAME_REFERENCE.md`, `research/phase22`: MAME runs CPU-bound work 42-54% fast). Once slowdown starts,
the same refresh is a different game pass on each machine, and a per-refresh feed puts the inputs on the wrong
passes. Feed one board pass's input per MAME game pass instead, the way `pcb_passes.lua` does (the pass counter is
0x0C286298 + 0x30 = 0x0C2862C8 on ibarao). For that you need the board's pass for each refresh, from:
- the video: a held picture is a refresh with no pass. Session 1's notes: a **board** hold carries analog noise (few
  changed pixels, mean ≥ 0.3), while an exact copy (mean < 0.3) is a **capture** repeat and must not count;
- or the analyzer, if a pass shows in the input-read timing.

That pass-per-refresh list **is** the board's slowdown, the very thing to compare. Getting it right serves both jobs.

### 4. The comparison

With an exact PS2 replay, each update has three hold counts:
- the board's (from step 3);
- MAME's (its log: refreshes per tick);
- the PS2's SLOWDOWN ARCADE (a trace disc built with `SLOWDOWN_TRACE`; see `research/phase54/slowdown_compare.py`,
  which already joins PS2 predictions against an arcade log by tick).

Extend `slowdown_compare.py` to take the board's holds in place of (or next to) MAME's. The SLOWDOWN ARCADE model
(`research/phase51`-`56`) was fitted to MAME, so expect the PS2 to follow MAME where they differ. Report per stretch
where the board holds more than both, and by how much. Don't retune the model; that's the next decision for the user.

## Data

All of it is the user's: in their Dropbox, or uploaded to the chat. The previous handoff's "Data" table lists each
file:
- the Dec 23 session 2 video, and `session2.sr` (**chat upload only; ask the user to upload it again**);
- the Dec 10 session 1 video with its USB tap log;
- the Dec 18 full run video (no inputs);
- the ROMs (`ibara.zip` with `ibarao/ibarao_u4` inside; the patcher also takes `ibarao.zip` beside it).

Stream video from a Dropbox temporary link with ffmpeg; don't download whole files.

## Commands (as used for the 17 ibarao runs, research/phase61)

    # record (inputs replayed from an .inp; for the bridge, -record instead and your feed script)
    IBARA_REC=run.txt mame ibarao -rompath ROMS -nvram_directory EMPTY_NV -cfg_directory EMPTY_CFG \
        -input_directory INP -playback run.inp -exit_after_playback -noreadconfig -noplugins \
        -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 -nodrc \
        -autoboot_script tools/mame_record.lua
    # arcade passes + replay card, then the PS2 playback and the comparison
    WORK=$SCRATCH python3 research/phase56/run_pipeline.py W --run run.txt --inp INP/run.inp --mame mame \
        --ibara-rom ibara.zip --bl-rom ibarablk.zip --iso "Ibara (Japan).iso" --template N1.card \
        --nodrc --empty-nvram --stage arcade,card
    WORK=$SCRATCH python3 research/phase56/run_pipeline.py W … --limit 900 --stage disc,ps2,compare

`W/compare.txt` should show every column "matches throughout"; `W/ps2.log` should show "played N/N … end OK".
The trace disc (`disc`) is the same for every run: build it once and hard-link it into each work folder with
`trace.json`.

## Rules

- The user's recordings (videos, `.sr`, tap logs) and everything made from them (frames, `.npy`, score reads, input
  files, `.inp`, replay cards) stay in scratch. **Never commit them.** Code and notes only.
- Never commit ROMs, disc images or ROM-derived bytes. `scripts/check_repository_safety.py` must pass.
- A replay-visible change needs a format bump in both `ps2/hooks/rpl.c` (RPL_FORMAT) and `tools/mame_to_replay.py`
  (FORMAT). It is 1030 now. The PCB line of work took 1031 and up.
- After any `ps2/hooks` change, rebuild the patches and `ps2/prebuilt/kuro.json` with the release script; never merge
  them by hand. Run `python3 -m pytest -q tests` (92 pass).
- No PR unless the user asks; no force-push; no model names in commits.

## Pitfalls met on the ibarao runs

- **Disk.** Every MAME NVRAM folder holds a 133 MB flash copy, and PCSX2 savestates are large too. Delete `nv_*`,
  `rec/nv` and `play/*.p2s` after each run, or the disk fills mid-run and the stage fails partway.
- **Run one PCSX2 at a time.**
- **`run_pipeline.py` skips any stage whose outputs exist.** To redo the PS2 stage, delete `W/x` and `W/play`.
  Deleting `ps2.log` alone isn't enough.
- **A game over that reaches the ranking** holds the tick, then counts a timer down from 1200 in scene 2 (most likely
  the name entry). The converter now ends the play there (`entry_start`); a board run with a high score will hit it.
- The attract demo after a game over puts both players in play. The converter and `mame_rows.lua` stop at the play's
  end, so feed nothing useful past it.
