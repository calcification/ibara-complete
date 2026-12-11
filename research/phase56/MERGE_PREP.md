# Merge prep: the Arcade line (formats 62+) and the Black Label / Noir line (formats 1001+)

Written 2026-12-09, refreshed 2026-12-11 on `claude/keen-euler-bpq0a1` (Arcade line, format 64; **ready to merge:
this line stops committing at the commit that adds this refresh**). The Noir line is `claude/kind-darwin-wx2mu8`
(head 696a14c, format 1018). Both lines branch from 76db123 (format 61). **Nothing has been merged.** A trial merge
of 696a14c into the Arcade head in a throwaway worktree (2026-12-11) gave the conflicts listed below; it was then
discarded.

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
| 87284b3 | format 64 committed (row above) with HANDOFF / STATUS sections | see "The loader gate" below |
| 96587d7 | tools/arcade_sync.lua: a live PS2 recording (run 10) plays in MAME to its end. MATCH_TICK also sets the frame counter 0x0C286298 from frames0; CLEAR_FREE also zeroes free 0x50 shots; held buttons kept from Start; continue coin and gap fixes | ibara only, no conflict (Noir did not touch arcade_sync.lua) |
| db4600f | tools/pcb_tap/usb_tap.swift (Mac USB logger for a no-solder PCB tap) + README section | new file, no conflict |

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

## Conflicts (trial merge of 696a14c into db4600f, 2026-12-11)

| File | Hunks | Resolution |
|---|---|---|
| ps2/hooks/rpl.c | 2 | (1) the `RPL_FORMAT` line: take a new number above both (see below); its comment lists 62, 63, 64 (Arcade) and 1001-1018 (Noir). GATE_EARLY / GATE_KEY and the game_opts header check (`< 16u`) auto-merged; the Noir loader gates (1002) need a check that they also mask with GATE_KEY. (2) the loader gate's `arcade` condition in gate(): **a decision, see "The loader gate" below** |
| tools/mame_to_replay.py | 12 | combine: `convert(..., side, p2start, noir, game_opts)`. Noir runs are side 1 only for now (assert it). Input words: noir → `noir_words`, else the side-aware layout. Template check: mode 0 or 2, side from `--side`. P1 +0x25B bytes: Noir's branch, else the side's record base. Keep both `--side` and `--game-opts`. Browser title: the side's score plus the mode label. FORMAT = the merged number. **Default game_opts: 15 for Arcade (as now), 13 for Noir (Noir's 5 plus format 64's bit 3)**, or a converted Noir replay plays with the retail loads and parts at its first load |
| tools/mame_rows.lua | 1 | keep the Arcade line's `p2_prev` (P2 record) but read it at `P1 + PSTRIDE + o` for `o = 0, PSTRIDE - 4` and use `CAMERA`, so ibarablk reads its 0x2A0 records |
| research/phase56/STATUS.md | 1 | both appended sections: keep both, Arcade sections first |
| patcher/ibara_base.patch, patcher/ibara_kuro.patch, ps2/prebuilt/kuro.json | binary / 452 | **never hand-merge**: take either side, then regenerate with the release sequence |

rng_arcade.c, run_pipeline.py and mame_gates.lua merge cleanly.

## The loader gate (rpl.c gate(), the second conflict)

The two lines changed the same line for different reasons:
- Base (76db123): `!kuro_on && !EE_RAM(u32, 0x00338F44u) && (rpl_game_opts() & 1u)`.
- Noir (401af5f, format 1001): `arcade_rules()`, which is `!ARRANGE && (rpl_game_opts() & 1u)`: the arcade's load
  answers in Noir too (Black Label runs the same loader code). It also dropped the `!0x00338F44` test (the PS2's own
  opening wait); the commit does not say why. **Ask the Noir session whether that was deliberate.**
- Arcade (format 64): `!kuro_on && !EE_RAM(u32, 0x00338F44u) && (rpl_game_opts() & 9u) == 9u`: only in a replay made
  from an arcade run (bit 3). Live play waits for the disc as the retail game does: format 63's holds froze a real
  PS2 for up to 10 s (the user's run 10), and the user chose normal loads for live play.

Suggested merge: `arcade_rules() && !EE_RAM(u32, 0x00338F44u) && (rpl_game_opts() & 8u)`, i.e. Noir's widening plus
format 64's restriction (drop the `0x00338F44` test only if the Noir session confirms it had to go). Consequences:
live Noir play also gets the retail loads (the same real-PS2 freeze applies to it), and converted Noir replays need
bit 3 (default 13, above). A live recording of either mode then needs GATE_MATCH when played in MAME (STATUS.md "Run
10 in MAME"); research/phase53/arcade_gate_match.lua knows the ibara set's check only (0x0C057A50), so a Noir one
needs ibarablk's address first.

## The merged format

Only the current format plays, so the merged build needs one number for both lines. Suggestion: **1019**, continuing
the Noir line's numbering (the larger, now at 1018), with the Arcade line moving to 1019+ from then on. 62, 63 and 64 stay documented in the
comment list. Every card then needs regenerating: the Arcade runs 1, 4, 5, 6, 7 (reconvert with FORMAT = 1019) and the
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

- After the merge, a check that tools/arcade_sync.lua's run 10 recipe (STATUS.md "Run 10 in MAME") still matches on
  a merged trace disc: arcade_sync is untouched, but the trace disc and rng_arcade.c are not.
- The PCB tap's video-to-log alignment step (tools/pcb_tap: usb_tap.swift is written but untested on a Mac).

- The user's next two-player run: recorded on the PS2 at the new format, self-replay checked, then played in MAME.
- P2's bomb slowdown in Stage 1 (the user called it interesting; details pending).
- A P2 Start during play pauses the PS2; arcade_sync aborts a gap if the arcade updates.
- Converter coverage: type B, two players at once, option formations, secret extends, boss milking.
