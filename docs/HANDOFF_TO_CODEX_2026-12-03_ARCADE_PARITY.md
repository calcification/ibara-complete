# Handoff to Codex: Arcade-mode parity in parallel (3 December 2026)

Mainline: `claude/ibara-black-label-ps2-rm9qnw` at the commit that adds this file, or later. Start from it.

The user's goal for 1.0 is parity: the same inputs give the same game as the arcade, MAME first. Claude is working
through Stage 1 of route L6 one divergence at a time. That chain is serial, so these tasks are the ones that do not
wait on it. They replace the open tasks of the 2 December handoff for now, except where noted.

## Ground rules (unchanged)

* Use the pinned toolchain. After a hook change, refresh the prebuilt image (`python3 scripts/build_ee_hooks.py`).
* Regenerate **both** patches: `patcher/ibara_kuro.patch` from a plain build (no `--bl-rom`), `patcher/ibara_base.patch`
  from a `--no-noir` build (`scripts/make_patch.py`).
* `cmp` each applied patch against a direct build, with the same ROM sets on both sides: `--ibara-rom` for both
  patches (the patcher now requires it), plus `--bl-rom` for KURO. `tests/` must pass.
* Never commit ROMs or data read out of them. Addresses and descriptions are fine. Anything the game needs from the
  arcade program goes in a tagged, zeroed slot that the patcher fills from the user's `ibara.zip` (see `GRID_TAG` in
  `patcher/apply_kuro_patch.py`).
* A gameplay change that a recorded replay sees needs a replay format bump and a version gate (`rpl.c`: see
  `rpl_rng_scale_all`, `rpl_grid_residue`). The format is now 24.
* `tools/arcade_sync.lua` is shared: add options freely; with them off, behaviour must not change.

## Where lockstep stands

Route L6 (Arcade NORMAL, RNG and RANK ARCADE, loader gates) against MAME master `50a26b44`, `-drc`, with
`CLEAR_FREE=1 CLEAR_P2=1` (the attract demo's leftovers cleared, see Task 2): seed, score, enemy and bullet counts
identical on **every update of the recording** (Stage 1 to update 2513). Details in
[research/phase49](../research/phase49/README.md). Longer routes (Task 4) are now what limits the comparison.

| Update | Cause | Fix |
| --- | --- | --- |
| 622, 703 | library `rand` calls | K92: one generator |
| 707 | `rand(n)` remainder against the arcade's scaling | K96 (format 16) |
| 991 | power-of-two bounds kept their low bits | K97 (format 17) |
| 1118 | cover-grid rows 10-15 hold flash bytes from boot on the arcade | K98 (format 18) |
| 1369 | the depth grid's boot residue | K99 (format 19) |
| 1500 | type-23 bursts: effect slots when the table is full | K100 (format 20) |
| 2020 | movement-script op 3's wrapped scroll term | K101 (format 21) |
| 1868, 1987 | the attract demo's leftovers (free enemy slots, P2's record) | not emulated; `CLEAR_FREE=1 CLEAR_P2=1` |
| 2035 | effect allocators: cursors on a failure, halving retry | K102 (format 22) |
| 2123 | rose float phase without the slot term; rand_n keeps 16 bits | K103 (format 23) |
| 2387 | kind 18's explosion size read past the table | K104 (format 24) |

All of these act through OPTION > GAME SETTING > RNG ARCADE, in ARCADE MODE only.

### Tools

* `research/phase49/build_trace_disc.py`: a trace disc (per-update rows at 0x01900000, also during playback).
* `tools/replay_check.py CARD ISO --syms syms.json --out DIR`: plays a card's replays in PCSX2 and saves a state per
  entry (`A0.p2s`, ...). A replay recorded in an older format plays with the old rules: to test new fixes on it,
  raise the version in its header and fix the Adler sum (as `research/phase49` describes).
* `tools/arcade_sync.lua`: plays the same inputs in MAME (`REPLAY`, `LOADER_GATES`, `MATCH_RESIDENCY=1`, `OUT`).
  New: `COIN_AT`, `CLEAR_FREE`.
* `research/phase49/lockstep_compare.py ps2.p2s arc.txt`: the first update whose seed differs.
* MAME write taps: the callback gets an 8-byte-aligned offset and a mask; the upper half of the 64-bit word is the
  lower address. Use `-nodrc` when you need PC/PR in a tap (DRC leaves them stale), `-drc` for anything timed.

## Task 1 (most valuable): lockstep from the start of any stage

Today every comparison starts at Stage 1, so a divergence at Stage 1 update 1369 hides everything after it.

1. At the first update of stage N, copy the PS2's game state into MAME, as `INJECT` does for Stage 1 (seed, rank,
   player position and fire state). Add what a later stage needs: score, lives, bombs, shot level and pods, rank, the
   ship and type, and anything else the arcade's player record holds that the PS2 run has.
2. Export it from the PS2 side: a trace-disc row or a savestate at the stage's first update, and a per-stage input
   slice (`tools/replay_inputs.py` already splits by update).
3. New `arcade_sync.lua` option, e.g. `START_STAGE=n STATE=file`: boot, go to stage n (the stage-select or a direct
   write of the stage number before the stage loads; find which the arcade allows), inject, then feed inputs.
4. Show it working: on L6 or a longer route, start at Stage 2 and report the first divergence with
   `lockstep_compare.py` (it may need a row offset).

Deliverable: the option, a short method note in `research/phase53/` (or similar), and the first divergence of each
stage the routes reach. Send Claude the list; do not fix `rng_arcade.c` yourself, but do propose fixes.

## Task 2: find every read of boot leftovers

K98 was the arcade reading RAM that gameplay never writes; it holds program bytes copied from the flash mirror at
boot (the loader copies 0x39508C bytes from a 2 MB flash). There may be more.

1. MAME tap over the arcade's work RAM above the program image (0x0C200000-0x0C39508C, and anything else the loader
   fills): record every address written after boot (from the first scene change on).
2. A read tap over the same range: report reads of addresses never written since boot, during gameplay, with PC and
   the gameplay tick. Run it on L6 and on a long route through several stages.
3. For each PC: what the routine does, whether the PS2 counterpart sees zeros instead, and whether it can change the
   game. Note the cover grid (0x0C221068, rows 10-15) is known.

Also separate leftovers from the attract demo, which depend on `COIN_AT` and so are not one arcade behaviour: Claude
found two (free enemy slots, P2's record in a one-player game; research/phase49 "Updates 1868 and 1987"), and
compares against MAME with `CLEAR_FREE=1 CLEAR_P2=1`. Report any others the same way.

Deliverable: a table of PCs, address ranges, and what each means, in `research/`. Fixes go behind RNG ARCADE with a
format bump, and arcade data they need comes from the user's ROM set as above; send Claude the diff for `rng_arcade.c`, or put a new hook in its own file.

## Task 3: one-command lockstep

Today: build the trace disc, play the card in PCSX2, run MAME, compare. Make one script (e.g.
`tools/lockstep.py CARD ENTRY --iso ... --bl-rom ... --mame ...`) that does all of it and prints the first divergence
with both sides' rows. It should reuse the PCSX2 and MAME runs when the disc or inputs have not changed. Kill PCSX2
once the wanted entry's state is saved.

## Task 4: more routes

Record long ARCADE MODE replays (RNG and RANK ARCADE on) that reach later stages, with bombs, deaths and a continue,
or ask the user for them. Task 1 needs them. Keep the cards outside the repository; give paths and checksums.

## Task 5: Arcade settings parity (from the 2 December handoff)

Unchanged: compare the PS2's ARCADE MODE defaults with the arcade's factory EEPROM defaults (MAME, fresh NVRAM) for
lives, bombs, extends, difficulty and the rest of the test menu; table plus fixes behind ARCADE MODE.

## Claude's files (send diffs instead)

* `ps2/hooks/rng_arcade.c`, `research/phase49/`
* `research/phase51/`, `ps2/hooks/arcade_slowdown.c`, `ps2/hooks/arcade_cost_model.h`, `ps2/hooks/arcade_upload_runs.h`

## When you hand back

A handoff in `docs/` with what changed, the evidence and the open items; `TEST_MATRIX.csv` rows for anything that
needs a PCSX2 or hardware pass; both patches regenerated if the hook image changed.
