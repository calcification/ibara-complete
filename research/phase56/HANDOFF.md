# Phase 56 handoff: how to work splits, and how two sessions share the work

For any session working on the PS2 port's GAME LOGIC ARCADE (and RNG / RANK / SLOWDOWN ARCADE). Read this first,
then STATUS.md (every finding, in order, with the evidence) and README.md (how runs are recorded and checked).

## Where things stand (2026-12-10, replay format 64)

Format 64 (2026-12-10): the arcade's load timing (format 38's early answers and the holds after them, format 39's
background answers) applies only to a replay made from an arcade run (game_opts bit 3, set by tools/mame_to_replay.py).
A game played on the PS2 waits for its disc as the retail game does. Format 63's longer hold froze live play on a real
PS2 for up to 10 seconds (the user's run 10), and the user chose normal loads for live play. Runs 1, 4, 5, 6, 7 give the same comparison
as at 63; a live PCSX2 recording replays itself with fast CDVD (10,602 updates, 10,601 checks). A live recording
therefore no longer has the arcade's load timing: in MAME, GATE_MATCH gives the arcade the PS2's residency answers.
The user's run 10 (live, real PS2) matches MAME to its end that way, with START_ROWS (tools/boot_residue.py),
CLEAR_P2, CLEAR_FREE and MATCH_TICK (which now also sets the frame counter): STATUS.md "Run 10 in MAME" has the command.

Format 63 (2026-12-10): a recording made on a real PS2 parted from its playback in PCSX2 at Stage 2's load (run 9): the half-rate frames while the loader wait 0x00338F40 stays set depend on the disc. The hold after an early answer now lasts until that wait clears. Runs 1, 4, 5, 6, 7 match as before. A live check with a different load speed: PCSX2.ini [EmuCore/Speedhacks] fastCDVD = true for the playback, and RPL_TEST_INVINCIBLE so an automated recording lives long enough (STATUS.md "Run 9").

Format 62 (2026-12-09): live PS2 recordings replay themselves (they did not at 61: loader holds; STATUS.md "Format
62"). Runs 6 and 7 (player 2) also play to the end. Check live recordings too, not only converted ones: record in
PCSX2 (tools/pcsx2_session, `TEMPLATE=card tools/pcsx2_session/liverec.sh ISO OUT SECONDS [p2]`) on an image built with RPL_TEST_CHECK_EVERY=1 and
replay it: every update is a checkpoint.

| Run | What | Updates | State |
| --- | --- | ---: | --- |
| run 1 | Stage 1–3, type A, recompiler on | 29,927 | to the end at format 61 (rank 0x10 from 26,011 in free-rank traces and the items' +0x40 after it, documented) |
| run 4 | Stage 1–4, type D, `-nodrc`, empty NVRAM | 35,611 | to the end at format 61: every row column and every pool |
| run 5 | Stage 1 to the ending, type D, `-nodrc`, empty NVRAM, 13 continues, 677,039 | 88,655 | **to the end at format 61**: every row column and every pool (players, both shot lists, enemies, bullets, items, effects) at every update compared |

Run 5's only leftover: the players pool on some continues' own update (the two machines sample either side of the
press: not a game difference). All three runs were reconverted and replayed at format 61 (2026-12-08). Their
working folders: `$S/run5`, `$S/run4` (run file `$S/p57/run4.txt`, `$S/p57/inp/nodrc1.inp`, `--players-from
$S/p57/typeD_ecc.ps2 --nodrc --empty-nvram`), `$S/run1w` (`$S/p56/run1.txt`, `$S/p56/inp/run1.inp`, `--frames0 1190
--nvram $S/run1/nv0`, recompiler on); template `$S/card2/N1.card`. An arcade pools file made before shotsc was
traced (13 columns, not 15) reads shotsc as empty: remake it with mame_rows.lua.

## The method in one paragraph

The user records an arcade run in MAME 0.289 (`tools/mame_record.lua`, `-nodrc`, empty NVRAM) and sends the log and
the `.inp`. `research/phase56/run_pipeline.py` plays it back in MAME (per-update rows and pool fingerprints, the
loader gate and texture logs), converts it to a PS2 replay on a memory card (`tools/mame_to_replay.py`), builds a
trace disc, plays the card in PCSX2 (`tools/replay_check.py`), and compares (`WORK/compare.txt`). The first update
where anything differs is the split. Find why (both machines' code), fix it in the PS2 hooks under the right
option, give the change a new replay format, run the release sequence, replay, repeat until the run plays to its end.

## Two sessions in tandem

The user runs two sessions at once (one on the arcade `ibara` runs, one on other work such as Black Label splits).
Each session is its own container (own disk, PCSX2, MAME), so the one-PCSX2 rule holds per session.

- **Branches.** The main line is `claude/keen-euler-bpq0a1`. A second session works on its own branch made from it
  (e.g. `claude/<topic>-<date>`), merges the main line in often (`git fetch origin claude/keen-euler-bpq0a1 && git
  merge --no-edit FETCH_HEAD`), and its work comes back by a merge the user asks for. Never force-push either branch.
- **Replay formats.** RPL_FORMAT is compared for equality only (any number works). The main line takes the next
  numbers (61, 62, ...). A second session numbers its formats 1001, 1002, ... on its branch (RPL_FORMAT in
  ps2/hooks/rpl.c with its comment line, FORMAT in tools/mame_to_replay.py, any `rpl_<name>()` gate's version) and
  renumbers them to the next free main-line numbers when its branch is merged. Gates written as
  `HEAD->version >= N` must be renumbered with the format.
- **Files both sessions touch.** ps2/hooks/rng_arcade.c (patch definitions and the patch block: add yours as new
  blocks, never reorder others), ps2/hooks/rpl.c (the format comment: keep every line, newest first), tools/
  mame_to_replay.py, research/phase56/STATUS.md (append a section; do not rewrite others). Conflicts there are
  textual: keep both sides.
- **Generated files: never merge by hand.** ps2/prebuilt/kuro.json, patcher/ibara_kuro.patch,
  patcher/ibara_base.patch. After any merge, take either side and run the release sequence (below); commit what it
  makes.
- **Cross-checks before calling a fix done.** A fix for one game can break another's replay. Before a fix is final,
  replay the other session's current cards (or at least the run whose code you touched) and check they still play to
  their end with `end OK`. Each session's STATUS section names its runs and their commands.
- **Shared scratch? No.** Scratch folders are per container. Anything the other session needs (a run log, an
  `.inp`, a template card) comes from the user again; tools and findings go through git.

## Standing rules (from the user)

- Commit and push when a step is done (the stop hook wants a clean, pushed tree). No pull request unless asked.
  No model names in commits.
- Never commit ROMs, disc images, or anything derived from them (disassemblies, dumps, the arcade program's bytes,
  savestates, memory cards). `scripts/check_repository_safety.py` must pass.
- Never write test data into EE RAM 0x01D00000-0x01E80000 or 0x01EC0000-0x01EDFFFF. Trace images must stay below
  0x01F1F000; trace discs need `--small`.
- A change a replay can see needs a new replay format (above), with its line in RPL_FORMAT's comment. Only the
  current format plays.
- Test-only options (`#ifdef` TEST/TRACE defines) change nothing when off: after `python3 scripts/build_ee_hooks.py`,
  `git status` must not show ps2/prebuilt/kuro.json changed by a trace-only edit.
- After any change to ps2/hooks, run the release sequence before committing the patches.
- After building a trace disc by hand, put ps2/prebuilt/kuro.json back: `git checkout` it when the release is
  committed, else copy back the file you saved before the build (the build rewrites it; a release not yet
  committed would be lost). run_pipeline.py's disc stage does this itself. Delete trace images when done: each is
  3.9 GB.
- One PCSX2 at a time. MAME runs may run in parallel. Do not run release ISO builds while PCSX2 runs (a container was
  killed for memory once).
- In shell `rm`, quote paths as `"${S:?}/..."`. No foreground `sleep`.
- Keep the user informed in plain language; they test on real hardware (MemCard PRO 2: an `.mc2` is the 8 MB card
  image without ECC, the same bytes as the pipeline's `run.card`).

## Release sequence (after a hook change)

```sh
S=<scratch>; I="$S/iso/Ibara (Japan).iso"; B=ibarablk.zip; A=ibara.zip
python3 scripts/build_ee_hooks.py
python3 scripts/build_black_label_iso.py "$I" --output $S/kuro.iso && \
  python3 scripts/make_patch.py "$I" $S/kuro.iso --output patcher/ibara_kuro.patch      # then rm the image
python3 scripts/build_black_label_iso.py "$I" --no-noir --output $S/base.iso && \
  python3 scripts/make_patch.py "$I" $S/base.iso --output patcher/ibara_base.patch      # then rm the image
# the ROM-filled builds must equal what the patcher makes from the patch (compare sha1s, delete each image after):
python3 scripts/build_black_label_iso.py "$I" --output $S/kd.iso --bl-rom $B --ibara-rom $A
python3 patcher/apply_kuro_patch.py "$I" $S/ka.iso --bl-rom $B --ibara-rom $A
python3 scripts/build_black_label_iso.py "$I" --no-noir --output $S/bd.iso --ibara-rom $A
python3 patcher/apply_kuro_patch.py "$I" $S/ba.iso --ibara-rom $A
python3 -m pytest -q tests          # 87 tests (not the repository root: research/phase05's tests need their own cwd)
python3 scripts/check_repository_safety.py
```

One 3.9 GB image at a time (the disk allowance filled up once). About 40 minutes. Commit the hook change and the
patches separately or together; the tests fail on stale patches until the sequence has run.

## What a fresh container needs (from the user; never committed)

- `ibara.zip` (the ibara set), `ibarablk.zip` (Black Label), the original disc `Ibara (Japan).iso`.
- MAME 0.289 built for cv1k (README.md, "Checking a run"), and for slowdown work the probe build (`mame-probe`,
  research/phase51) with `-drc`.
- PCSX2 built under `$WORK/ext/pcsx2/build/bin` with a BIOS (tools/pcsx2_session/README.md); tools/replay_check.py
  needs `WORK` set to that folder.
- The run files: the record log (`ibara_run_*.txt`) and the `.inp`; a template card holding a player 1 Arcade replay
  (the N1 card); for a type other than A, a card with a PS2 Arcade replay played with that type
  (`--players-from`; run 4 and 5: the TYPE D card).
- Python: capstone (shdis.py); binutils-mips-linux-gnu (ee_dis.sh).

## One command: run → comparison

```sh
WORK=$S python3 research/phase56/run_pipeline.py $R --run $R/run.txt --inp $R/inp/run5.inp --mame MAME \
  --ibara-rom ibara.zip --bl-rom ibarablk.zip --iso "Ibara (Japan).iso" --template N1.card \
  --players-from typeD.ps2 --nodrc --empty-nvram --limit 3800
```

Stages (each skipped when its output exists; `--stage card,disc,ps2,compare` reruns the PS2 side after a fix,
having deleted `run.card trace.iso trace.json play x compare.txt`): arcade (MAME rows + pools, gate log, texture
log; ~75 minutes, once per run), card, disc (a trace disc), ps2 (PCSX2 replay and export; `--limit` is seconds:
~3,700 for run 5's 88,655 updates, 700 for 16,000), compare. The card it makes (`$R/run.card`) is the card for the
user (copy as `.mc2`). `$R/x/run/` keeps the PS2's per-update rows (ps2.txt), pool fingerprints (pools.txt) and the
replay's inputs (inputs.txt, for the slowdown measurement).

## Working a split: the playbook

Run 5's tick0 is 320 (update = tick − 320); run 1's 322. Arcade dumps and watch conditions use ticks.

1. **Read compare.txt.** Row columns (seed, x, score, enemies, ...) and the pools' first differing update. A pool
   that parts before any row is the earliest sign. `tools/pool_state.py diff PS2_POOLS ARC_POOLS --from N --show 40`
   lists every stretch: single updates at continues are the sampling artefact (below); stretches that end by
   themselves can still be real.
2. **Dump the pools whole around it.**
   - Arcade: `mame_rows.lua` with `POOLS=f POOLS_DUMP="n0 n1, n2 n3" ROWS_AT_END=1 ROWS_STOP_AT=n` (update ranges;
     the `.dump` lines are labelled by tick). Run in its own folder with a fresh copy of the start NVRAM, `-playback`
     the `.inp`, `-nodrc` for a `-nodrc` run. ~1 minute per 1,000 updates.
   - PS2: a trace disc with `RPL_XTRACE_POOLS RPL_XTRACE_POOLS_AT=<u>u` (+ `_AT2.._AT4` for four single updates;
     `RPL_XTRACE_POOLS_SHOTSC_AT=<u>u` for shotsc at u and u+1), played past them with replay_check `--keep`.
   - Compare: `tools/pool_state.py detail STATE.p2s ARC.dump --show 12` (fields that differ, per slot), then
     `tools/pool_state.py raw STATE.p2s ARC.dump POOL UPDATE SLOT` (the whole record side by side). A field that
     differs only in layout (bytes vs words) is not a difference: check byte by byte.
3. **Find who writes the value on the arcade.** `research/phase56/tools/mame_watch.lua`: `WP="ADDR LEN T0 T1"`
   logs every write with pc, pr and registers; `BP="PC T0 T1"` logs each call of a routine with its caller (pr) and
   arguments (r4..r7). Run with `-debug -debugger none -log` (error.log in MAME's cwd; ~1 hour to reach update
   85,000). A spawn's writes land while the tick still reads the update before the dump's label: watch a tick or
   two early. Run 5's whole chain (bullet angle → spawner → parent's angle → parent link) took four such runs.
4. **Read the arcade code.** `research/phase56/tools/shdis.py ibara.zip ADDR COUNT` (SH-3, literals resolved). Find
   a function's callers by searching the ROM for its address as a literal (arcade_calls.py, or a 4-byte search
   aligned to 4 in arcade_program.load()).
5. **Find the PS2 twin.** research/phase12/out/arcade_to_ps2.csv maps arcade functions to PS2 ones (where matched).
   Otherwise grep the PS2 disassembly (`research/phase56/tools/ee_dis.sh STATE 100000 262144 > text.txt`, kept in
   scratch, never committed) for a distinctive constant, offset (`,138(` for +0x8A) or store pattern. `$gp` =
   0x0033FCF0; enemies 0x0045A840 (stride 0xB4), bullets 0x00462F40 (0x54), players 0x0044C380 (0x290; the
   arcade's 0x280: its tail sits 0x10 further on), items 0x00453A40, effects 0x00468340, shotsb 0x0044D6C0, shotsc
   0x0044EA40 (tools/pool_state.py POOLS has every base).
6. **Fix** under GAME LOGIC ARCADE (rng_arcade.c patch block: swap one instruction word, or a `jal` to an asm
   trampoline, checking the words before and after so a different build is left alone; `on` both ways so turning
   the option off restores the port's word), or under RNG ARCADE for start-of-game state (residue). New format,
   release sequence, rerun the pipeline's PS2 stages, a STATUS.md entry with the evidence.

## Kinds of split seen so far (look here first)

- **Port arithmetic slips.** The port divides a slot by the record size twice (format 47: kind 0x31's turn; format
  60: a pair's parent link); reads a variable from small data instead of the table (format 51); an add through a
  register nothing set on the arcade, which the port fixed (format 56: the arcade's bug must be kept).
- **Slot residue.** Fields no spawn clears keep what the boot or the attract demo left on the arcade and zero on the
  PS2 (formats 32, 36, 40, 48, 53, 58, 61). The replay header carries the arcade's start residue (mame_rows.lua
  `# residue`, 2,344 bytes); a new field means a bigger residue, the patcher's grid tag, and every run's `# residue`
  remade (`ROWS_STOP_AT=5` in a new folder with an **empty** NVRAM folder: a folder MAME has saved into plays
  another attract demo and gives other bytes). The tell: a watch shows the field written once, at tick 0, by pc
  0xA0000098 (the boot's flash copy), and the PS2's game start clears that pool or never sets the field.
- **Loading and textures.** The arcade never waits on loads; the PS2 does (formats 38, 39, 41, 42, 49, 57). The
  pipeline's gate and texture logs give the arcade's answers.
- **Order of passes.** The port moves things in a different pass than the arcade (format 59: an ended background
  layer kept moving its attached records).
- **Converter-only splits.** Input mapping (bomb on pad bit 0x10, not 0x80), a Start pressed in play (dropped unless
  it ends a continue screen), ship selection at Start and continues (format 52), KEY CONFIG. No hook change, no new
  format unless the replay's content changes.
- **Not splits.** The players pool on a continue's own update (sampled either side of the press); fingerprint fields
  with the wrong layout (the player's +0x268 word: PS2 +0x268 is the arcade's +0x261 charge and +0x26B its +0x263,
  layout 'm' since format 61; 'h' and 'b' each made false stretches); rank creep from a long main-loop pass after a
  death (run 1, rank 0x10, only in live RANK ARCADE). Before chasing a pool stretch with no row difference, check
  the field's layout with `pool_state.py raw` on two or three dump pairs where the value is nonzero.

## Making the converter cover everything (next, with the user's runs)

The user will record runs that feature: player 1 and player 2, two players at once, every ship type, every option
formation, the secret extends, boss milking (long boss fights), and anything else unusual. What the converter does
now: player 1 or player 2 alone (`--side`, else detected; runs 6 and 7, STATUS.md); any fighter type from any
template (the ship word comes from the arcade's start record; types A, C and D checked); ship by the buttons held
at Start and at continues; KEY CONFIG; continues and late credits; Start only on continue screens.
To add:
- Two players at once: both sides' inputs, a join's ship choice and its residue (the absent player's record is
  cleared only for one-player games: CLEAR_P2 in arcade_sync.lua).
- Each type / formation: one short run each; check the player record at the first update (pool_state raw players).
- Long boss fights, extends, heavy slowdown: nothing new in the converter; watch rank, score and the slowdown
  holds (SLOWDOWN ARCADE's model is fitted, not exact: a hold the PS2 misses is a timing split, below).

## Slowdown (SLOWDOWN ARCADE)

The PS2 holds an update (draws without one) when its model of the arcade's cost passes 16.57 ms
(ps2/hooks/arcade_cost_model.h, trained on phase 51's sources). A replay carries the arcade's holds, so slowdown
never splits a converted run; it matters for live play. Measuring a run: the probed arcade (`mame-probe`, `-drc`,
research/phase51/features2.lua over tools/arcade_sync.lua) plays the PS2 replay's inputs (`$R/x/run/inputs.txt`)
with `CONTINUES` (research/phase56/continues_from_log.py on the run log) and `RANK_TRACE=$R/x/run/ps2.txt` (the
`-drc` arcade's own rank drifts from its slowdown and splits the game: run 1 at 22,751, run 5 at 21,022). Then
`probe_costs.py`, `cost_study.py` leave-one-out (STATUS.md "A new slowdown model?"). Run 5's result is in STATUS.md.

## Dead ends and settled questions

- Record with `-nodrc` from an empty NVRAM folder; play back the same way (`--nodrc --empty-nvram`). Recompiler runs
  do not replay repeatably (run 3).
- A MAME save state does not resume on this build; `install_write_tap` throws on this 64-bit bus. Use mame_watch.lua.
- The user's MAME (Homebrew 0.289, macOS) hides emu.print_info output: scripts write files. `-noreadconfig` ignores
  mame.ini, so pass `-rompath`; the autoboot script path is relative to MAME's cwd.
- A stray `dis.py` (or any module name) in a script's folder shadows Python's own.
- build_trace_disc.py refuses an existing output image: delete it first. Symbol addresses move between builds with
  different defines: read trace.json's "syms".
- RPL_XTRACE_FRAMES and RPL_XTRACE_POOLS share 0x01A00000: one at a time.

## Before release: the loading split (the user's plan, 2026-12-07)

Keep everything as it is (GAME LOGIC ARCADE's loading rules, formats 38/39/41/49/57, live and in playback) until
release. Then:
- Release build, GAME LOGIC ARCADE live play: the PS2's own loading (no draw-only holds; the stage script waits on
  loads as on the base disc), with all the other arcade logic fixes. Its recordings play on the PS2 only.
- Replays converted from MAME runs: keep the arcade loading in playback, so they play update for update; mark them
  in the header (a new replay format) rather than guess from the stream.
- A separate patch makes the developer build: arcade loading in live play too (as now), for recordings that can be
  checked against MAME with the project's tools.
- README wording the user drafted: GAME LOGIC PS2 (default) vs ARCADE; no "% of the arcade" figure.

## Open items, roughly in order

1. The converter for every case (above), with the user's feature runs. Player 2 alone is done (run 6).
2. The rank 0x10 creep: closed, not to be fixed (the user, 2026-12-09: live rank does not matter that much).
