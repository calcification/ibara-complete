# Phase 56 handoff: where things stand and how to carry on

For the next session working on the PS2 port's GAME LOGIC ARCADE. Read this, then STATUS.md (the findings, newest
first) and README.md (how runs are recorded and checked).

## Goal and method

Make the PS2's Arcade mode play the arcade's game exactly. The reference is a real arcade run recorded in MAME 0.289
(the user records it with tools/mame_record.lua and sends the log and the .inp). The run becomes a PS2 replay
(tools/mame_to_replay.py) that the PS2 plays; per-update rows and pool fingerprints from both machines are compared,
and the first update where they part is "the split". Each split is found, explained against the arcade's code, fixed
under GAME LOGIC ARCADE (or RNG / RANK / SLOWDOWN ARCADE), gated by a new replay format, and the run is replayed to
move the split later.

State (format 51): run 1 (29,927 updates, Stage 1 to Stage 3, score 203,593) plays to the end with every checkpoint;
shots, enemies, bullets and effects match the arcade at every update. Left: the items' +0x40 from 26,018 to 26,960
(rank 0x10, documented, not fixed). The player rows at 16,009, 19,119 and 26,011 were the arcade sampler's timing
(STATUS.md); with mame_rows.lua ROWS_AT_END=1 (run_pipeline.py's default) their row columns match, and only the
player pool fingerprint still differs at those three deaths (a field the rows do not show; next to look at).

## Standing rules (from the user)

- Work on branch `claude/keen-euler-bpq0a1`; commit and push when a step is done (the stop hook wants a clean tree).
  No pull request unless asked. No model names in commits.
- Never commit ROMs, disc images, or anything derived from them (disassemblies, dumps, the arcade program's bytes).
  scripts/check_repository_safety.py must pass.
- Never write test data into EE RAM 0x01D00000-0x01E80000 or 0x01EC0000-0x01EDFFFF.
- A change a replay can see needs a new replay format: bump RPL_FORMAT in ps2/hooks/rpl.c (with a line in its comment),
  add a `rpl_<name>()` gate there (`!(play_pending || cur == RPL_PLAY) || HEAD->version >= N`), use it in the hook,
  and bump FORMAT in tools/mame_to_replay.py.
- Test-only options (#ifdef TEST/TRACE defines) must change nothing when off: the release image must rebuild the same.
- After any change to ps2/hooks, run the release sequence below before committing.
- After building a trace disc, `git checkout ps2/prebuilt/kuro.json` (the build refreshes it).
- One PCSX2 at a time. MAME runs may run in parallel.
- In shell `rm`, quote paths as `"${S:?}/..."`.
- Keep the user informed in plain language; they test on real hardware (MemCard PRO 2: an .mc2 is our 8 MB card image
  without ECC, the same bytes as the .ps2 file).

## Release sequence (after a hook change)

```sh
S=<scratch>; I="$S/iso/Ibara (Japan).iso"
python3 scripts/build_ee_hooks.py
python3 scripts/build_black_label_iso.py "$I" --output $S/kuro.iso && \
  python3 scripts/make_patch.py "$I" $S/kuro.iso --output patcher/ibara_kuro.patch
python3 scripts/build_black_label_iso.py "$I" --no-noir --output $S/base.iso && \
  python3 scripts/make_patch.py "$I" $S/base.iso --output patcher/ibara_base.patch
# the ROM-filled builds must equal what the patcher makes from the patch:
python3 scripts/build_black_label_iso.py "$I" --output $S/kd.iso --bl-rom BLK.zip --ibara-rom IBARA.zip
python3 patcher/apply_kuro_patch.py "$I" $S/ka.iso --bl-rom BLK.zip --ibara-rom IBARA.zip; cmp $S/kd.iso $S/ka.iso
python3 scripts/build_black_label_iso.py "$I" --no-noir --output $S/bd.iso --ibara-rom IBARA.zip
python3 patcher/apply_kuro_patch.py "$I" $S/ba.iso --ibara-rom IBARA.zip; cmp $S/bd.iso $S/ba.iso
python3 -m pytest -q tests          # 84 tests (not the repository root: research/phase05's tests need their own cwd)
python3 scripts/check_repository_safety.py
```

Each image is 3.9 GB: watch the disk (the scratch allowance filled up once); delete the images after the cmp.

## What a fresh container needs (from the user; never committed)

- `ibara.zip` (the ibara set) and `ibarablk.zip` (Black Label), the original disc `Ibara (Japan).iso`.
- MAME 0.289 built for cv1k (README.md, "Checking a run"); here it was `ext/mame289/cv1k` under the scratch folder.
- PCSX2 built under `$WORK/ext/pcsx2/build/bin` with a BIOS (tools/pcsx2_session/README.md); tools/replay_check.py
  needs `WORK` set to that folder.
- The run files: the record log (`ibara_run_*.txt`) and the `.inp`, and a template card holding a player 1 Arcade
  replay (any PS2 recording of Arcade mode on side 1; run 1 used the N1 card).
- Python: capstone (for research/phase56/tools/shdis.py).

## One command: run → comparison

```sh
python3 research/phase56/run_pipeline.py WORK --run run.txt --inp run.inp --mame MAME --ibara-rom ibara.zip \
  --bl-rom ibarablk.zip --iso "Ibara (Japan).iso" --template N1.card [--frames0 N]
```

Checked on run 1: the arcade stage, from a freshly booted NVRAM, rebuilt run 1's rows, pools, gate and texture logs
byte for byte (with the old sampler; it now samples with ROWS_AT_END=1), and the card / disc / ps2 / compare stages
played all 29,927 updates and gave the comparison above. About 75 minutes for the arcade stage (the -debug gate pass
is the slowest) and 20 for the rest.

Stages (each skipped when its output exists; `--stage` picks some): arcade (MAME rows + pools, gate log, texture log,
in parallel; the gate pass runs under -debug and is the slowest), card, disc (a trace disc, never a release image),
ps2 (PCSX2 replay and export, ~15 minutes), compare (tools/arcade_sync.py and tools/pool_state.py diff into
WORK/compare.txt). Check a new run with tools/mame_playlog.lua first (README.md): recordings made with MAME's SH-3
recompiler may not play back (below).

## Finding a split

1. compare.txt names the first update and pool that differ. `tools/pool_state.py diff PS2 ARC --from N` moves on.
2. Dump the pools whole around it on the arcade: rerun tools/mame_rows.lua with `POOLS_DUMP="n0 n1, n2 n3"` (UPDATE
   ranges; the dump's lines are labelled tick = update + tick0, run 1: 322) and `ROWS_STOP_AT`; on the PS2 a disc with
   `RPL_XTRACE_POOLS_AT=<update>u` (up to _AT3) dumps the pools at those updates. `tools/pool_state.py detail` shows a
   slot's words side by side.
3. Find the code. On the PS2: the trace disc options in ps2/hooks/rng_arcade.c (RNG_ARCADE_TRACE=<tick>u logs every
   draw and effect allocation of that tick with its callers: research/phase56/tools/ps2_alloc_trace.py reads it; add
   RNG_ARCADE_TRACE_DRAWS_ONLY / _NO_HITS to fit the image, which must stay below 0x01F1F000). On the arcade:
   research/phase56/tools/shdis.py (SH-3 disassembly with literals) and arcade_calls.py (calls of a routine through
   a literal, e.g. rand_n 0x0C050D70 with its r4 bound: the quickest way to find the arcade twin of a PS2 call site).
   The PS2 code is MIPS (objdump of an EE RAM dump); `$gp` = 0x0033FCF0, the gameplay seed 0x00337D08.
4. Fix under the right option, new format, release sequence, replay the run, update STATUS.md (newest section at the
   top or bottom as it already is: currently appended).

## Dead ends and things already settled

- Settled by run 4: record with -nodrc; the playback must start from the NVRAM the recording started from (an
  empty folder's first boot waits longer and shifts the game's frame counter). MAME's SH-3 recompiler timing is not
  repeatable from run to run: run 3 (91,597 frames) leaves its own playback at
  different frames on different machines, including the recording machine. `-nodrc` timing differs from the boot on,
  so a `-nodrc` recording would need `-nodrc` playback. Open test: the user records a short player 1 run with -nodrc
  and both machines play it back with playlog -nodrc.
- Run 3 was played on the player 2 side: mame_to_replay.py makes player 1 replays only (the template is a player 1
  recording). Player 2 support would need a player 2 template and the side in the header (H_START_SIDE).
- Rank 0x10 after run 1's second continue: the arcade's time creep step comes at the end of a main-loop pass, so on a
  long pass (the death at 26,011) it lands in the next frame; the PS2 steps once more. Only live RANK ARCADE sees it
  (a replay carries the recorded rank). Left as it is.
- A MAME save state does not resume on this build. `install_write_tap` throws on this 64-bit bus ("integer value
  will be misrepresented"). What works for "who writes this word": a debugger watchpoint with no window, from a
  wrapper script that dofile()s tools/mame_rows.lua (ROWS_STOP_AT ends it):
  `cpu.debug:wpset(cpu.spaces["program"], "w", ADDR, 4, "1", 'logerror "W %08x pc=%08x pr=%08x\\n",wpdata,pc,pr; g')`
  then `cpu.debug:go()`, with `mame ... -debug -debugger none -log` (error.log in MAME's cwd; pc is the instruction
  after the store). Update 96 of run 4 took 49 s.
- The user's MAME (Homebrew 0.289, macOS) hides emu.print_info output: the Lua scripts write files (OUT=, ROWS=).
  `-noreadconfig` ignores mame.ini, so they pass `-rompath`; the autoboot script path is relative to MAME's cwd.
- A stray `dis.py` (or any module name) in a script's folder shadows Python's own and breaks unrelated imports.

## Before release: the loading split (the user's plan, 2026-12-07)

Keep everything as it is (GAME LOGIC ARCADE's loading rules, formats 38/39/41/49, live and in playback) until release.
Then:
- Release build, GAME LOGIC ARCADE live play: the PS2's own loading (no draw-only holds; the stage script waits on
  loads as on the base disc), with all the other arcade logic fixes. Its recordings play on the PS2 only.
- Replays converted from MAME runs: keep the arcade loading (holds, FF08 counts, texture events) in playback, so they
  play update for update; mark them in the header (a new replay format) rather than guess from the stream.
- A separate patch makes the developer build: arcade loading in live play too (as now), for recordings that can be
  checked against MAME with the project's tools (no PS2-replay-to-.inp converter exists).
- README wording the user drafted: GAME LOGIC PS2 (default) vs ARCADE; no "% of the arcade" figure (a converted
  run is exact until a split; base PS2 logic parts at once).

## Open items, roughly in order

0. Run 4 (Stage 1 to 4, type D, -nodrc) plays all 35,611 updates in step with the arcade at format 55 (STATUS.md
   "no bomb pieces at a game's start"). Its files: the user's log and .inp, a TYPE D card for --players-from (hold the
   type D buttons as Stage 1 loads, play to game over, save the replay), and the pipeline with --nodrc --empty-nvram
   --players-from. Trace discs need `--small` (the image is full); a whole run needs replay_check `--limit 700`.
1. A new player 1 run from the user (ideally also a -nodrc one), through run_pipeline.py.
   Run 4 (recorded with -nodrc from an empty NVRAM folder) plays back here exactly (STATUS.md, "Run 4"):
   run_pipeline.py --nodrc --empty-nvram.
2. Player 2 support in mame_to_replay.py (run 3).
3. The rank 0x10 creep (only if RANK ARCADE's live rank matters).
5. Ship select by buttons (format 52, STATUS.md "Ship select at Start"): test a continue in PCSX2 (hold shot / bomb
   and press Start on the continue screen).
4. The player record's fingerprint at run 1's three deaths (16,009, 19,119, 26,011): dump them (POOLS_DUMP with
   ROWS_AT_END=1, and RPL_XTRACE_POOLS_AT on the PS2) and compare with tools/pool_state.py detail.
