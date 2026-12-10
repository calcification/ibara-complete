# Merge prep: the Arcade line (formats 62+) and the Black Label / Noir line (formats 1001+)

Written 2026-12-09 on `claude/keen-euler-bpq0a1` (Arcade line, format 64 since 2026-12-10). The Noir line is
`claude/kind-darwin-wx2mu8` (head abfcf0a, format 1016). Both lines branch from 76db123 (format 61). **Nothing has
been merged.** A trial merge in a throwaway worktree gave the conflicts listed below; it was then discarded.

## What the Arcade line did after 76db123

| Commit | What | Matters to the Noir line because |
|---|---|---|
| ba875e5, 63f8585 | Runs 5, 1, 4 at format 61: match to the end | baseline checks (STATUS) |
| 162c069 | Converter: player 2 runs (`--side`, auto-detected; `# p2start` in mame_rows.lua; P2 record built from the template's P1) | conflicts with the Noir branch of `convert()` |
| f318c5d | Converter: the ship word (+0x04) comes from the arcade's start record, so `--players-from` is not needed for any type | Noir still warns about it and uses `--players-from`; the same approach may work for BL (0x2A0 record) |
| 95a0a18 | Run 7 (P2, type C) matches to the end | |
| 66115cc | Rank creep closed (live rank need not be exact) | |
| 0a3bb59, 5592cc1, 095f5d8 | PS2 to MAME: tools/replay_inputs.py exports continue screens (`G` lines) and the ship (`ship`, `xyboth`); tools/arcade_sync.lua feeds continue screens frame by frame, coins only when needed (a credit in the machine is game logic), holds the ship's buttons at Start, writes the full 2,344-byte residue and `# p2start`. Round trip of runs 6 and 7 matches | ibara only; arcade_sync has no ibarablk addresses |
| f141502 | rng_arcade.c `rng_arcade_enemy_residue`: a P2 who joined in the opening keeps its own position (P2 vanished at Stage 1 in the user's 2P PS2 run 8) | auto-merges; sits after Noir's `kuro_on && !rpl_residue_own()` return, so Noir is only affected when it carries its own residue (1008). Check a 2P Noir start once |
| 6c6eba8 | `RPL_TEST_CHECK_EVERY` test option (CHECK_EVERY, default 512); findings on live recordings | off by default, changes nothing |
| 132be9a | **Format 62:** a loader gate answered ready early under GAME LOGIC ARCADE carries `GATE_EARLY` (bit 15); playback sets `loader_freeze` after that update, and the look-ahead hold skips early events. `GATE_KEY` 0x7FFE masks the key. Live PS2 recordings now replay themselves | replay-visible. Noir uses GAME LOGIC too (`arcade_rules()`), so live Noir recordings had the same desync. The merged line keeps this |
| (format 63) | the hold after an early answer lasts until the loader wait 0x00338F40 clears (a real PS2's recording parted in PCSX2 at a load: run 9) | replay-visible; Noir's early answers take the same hold, so a Noir recording on hardware gets the same fix |
| (format 64) | the arcade's load timing only in a replay made from an arcade run (game_opts bit 3, mame_to_replay.py writes 15); live play loads as the retail game; 63's longer hold removed (it froze a real PS2 for up to 10 s) | replay-visible; Noir already skips the arcade answers (`kuro_on`); the merged converter must set bit 3 |
| (also) tools/pcsx2_session/liverec.sh | records live PS2 play and turns the RAM buffer into a card | new file, no conflict |

The Arcade line's hook image grew by 16 words (64 bytes) over 76db123: no space issue.

## The Noir line's disc layout change (10b6e04)

The baked block at 0x01F00000 was 98% full. The Noir line now links `overlay_sources` (bl_select_data.c,
bl_select.c, bl_tex.c, bl_rankbar.c, bl_boss_roses.c, bl_enemy.c) to run at 0x000C0000-0x000FFFFF, carries them in
the executable at 0x01800000 and copies them down in ps2/hooks/boot_ovl.S, the new entry point (then jumps to
0x00100008). The baked block is 71,124 bytes. The Arcade line's changes are all in rpl.c and rng_arcade.c, which stay
in the baked block, so the move does not affect them. Points to keep in mind after merging:
- 0x01800000 is used at boot only (the stage data reaches it later). Test builds that write to RAM must keep off it
  before the copy, as well as off the replay areas (0x01D00000-0x01E80000, 0x01EC0000-0x01EDFFFF).
- The Noir line moved the pool trace areas (0x01B00000-0x01B7A800, records from 0x01B7B000) because the items pool is
  now 320 slots. tools/pool_state.py must match whichever build made a trace.
- The trace disc builders (research/phase53, phase55) go through scripts/build_ee_hooks.py and should pick up the
  overlay. This needs one check: build a trace disc after merging and boot it.

## Conflicts (trial merge of abfcf0a into 132be9a)

| File | Hunks | Resolution |
|---|---|---|
| ps2/hooks/rpl.c | 1 | only the `RPL_FORMAT` line. Take a new number above both (see below) and add a comment line saying it holds 62 (GATE_EARLY) and 1002-1016 (Noir). GATE_EARLY / GATE_KEY auto-merged; the Noir loader gates (1002) need a check that they also mask with GATE_KEY |
| tools/mame_to_replay.py | 8 | combine: `convert(..., side, p2start, noir, game_opts)`. Noir runs are side 1 only for now (assert it). Input words: noir → `noir_words`, else the side-aware layout. Template check: mode 0 or 2, side from `--side`. P1 +0x25B bytes: Noir's branch, else the side's record base. Keep both `--side` and `--game-opts`. Browser title: the side's score plus the mode label. FORMAT = the merged number |
| tools/mame_rows.lua | 1 | keep the Arcade line's `p2_prev` (P2 record) but read it at `P1 + PSTRIDE + o` for `o = 0, PSTRIDE - 4` and use `CAMERA`, so ibarablk reads its 0x2A0 records |
| research/phase56/STATUS.md | 1 | both appended sections: keep both, Arcade sections first |
| patcher/ibara_base.patch, patcher/ibara_kuro.patch, ps2/prebuilt/kuro.json | binary / 452 | **never hand-merge**: take either side, then regenerate with the release sequence |

rng_arcade.c, run_pipeline.py and mame_gates.lua merge cleanly.

## The merged format

Only the current format plays, so the merged build needs one number for both lines. Suggestion: **1017**, continuing
the Noir line's numbering (the larger), with the Arcade line moving to 1017+ from then on. 62, 63 and 64 stay documented in the
comment list. Every card then needs regenerating: the Arcade runs 1, 4, 5, 6, 7 (reconvert with FORMAT = 1017) and the
Noir run cards.

## Who does what (to agree)

1. One session merges (suggest the Noir line, since it holds the larger change and the overlay build), after the
   other has pushed its last commit and stopped committing.
2. Resolve the table above, then regenerate patches and kuro.json with the release sequence.
3. Run `scripts/check_repository_safety.py`.
4. Checks before anyone builds on it:
   - Arcade runs 1, 4, 5, 6, 7 reconverted and played to the end with the compare pipeline (as STATUS lists them).
   - A Noir run (the newest that matched on the Noir line) played to its last matched update.
   - A live 1P and a live 2P Arcade recording with liverec.sh on a build with `RPL_TEST_CHECK_EVERY=1`: each replays
     itself (format 62's fix still holds).
   - A live Noir recording, the same way (the early-gate fix should cover it; it was never tested on Noir).
   - A trace disc built and booted (the overlay copy with --define builds).
5. After that, each line works on its own branch from the merged head again, with one format number sequence.

## Open on the Arcade line (unchanged by the merge)

- The user's next two-player run: recorded on the PS2 at the new format, self-replay checked, then played in MAME.
- P2's bomb slowdown in Stage 1 (the user called it interesting; details pending).
- A P2 Start during play pauses the PS2; arcade_sync aborts a gap if the arcade updates.
- Converter coverage: type B, two players at once, option formations, secret extends, boss milking.
