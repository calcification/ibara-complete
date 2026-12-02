# Handoff to Codex: parallel work while Claude builds SLOWDOWN ARCADE (2 December 2026, night)

Mainline: `claude/ibara-black-label-ps2-rm9qnw` at `9a84cc0` or later. Start from it. The ground rules in
[HANDOFF_CODEX_2026-12-02.md](HANDOFF_CODEX_2026-12-02.md) still hold:

* use the pinned toolchain;
* after a code change, rebuild the hooks, regenerate **both** patches (`patcher/ibara_kuro.patch` from a plain build,
  `patcher/ibara_base.patch` from a `--no-noir` build) and `cmp` each against a direct build before pushing;
* `tests/` must pass.

Claude stays on the slowdown model. The user's goal for 1.0 is parity: same inputs, same game as the arcade, and slowdown
right (MAME first, then the user's PCB when it arrives). Your tasks below are the parity work that does not touch
slowdown.

## Where slowdown stands (for context; do not edit)

[research/phase51/README.md](../research/phase51/README.md):

* **Cost decides holds.** The arcade holds an update exactly when its CPU cost passes about 16.57 ms.
* **The model.** Cost is predicted from loop counts read out of the game's tables.
* **Validation.** It was tested with each part held out: seven Stage 6 routes and the user's 84,618-update Arcade
  replay (Stages 1–5). The model calls the hold right on 96.3% of updates and is within 1.8 held frames per second.
* **Next (Claude).** Step 3 reads the same counts from PS2 RAM; then the hold decision goes into
  `ps2/hooks/arcade_slowdown.c` as SLOWDOWN ARCADE.

**Claude's files, please leave them alone:**

* `research/phase51/`
* `ps2/hooks/arcade_slowdown.c`
* the mapping of the PS2 effects table and player-shot tables (step 3)

`tools/arcade_sync.lua` is shared. Claude added `INVINCIBLE=1` (training runs: invincible P1, feeds through stage
transitions, counts updates by tick changes). Add options freely, but keep the existing ones working.
`INVINCIBLE=1`, `INJECT=1` (the default), `LOADER_GATES`, `MATCH_RESIDENCY`, `RANK_TRACE` and `TYPE13_LANE_TRACE`
must not change behaviour when they are off.

## Task 1 (most valuable): push lockstep past update 622

This continues your Phase 49/50 work ([research/phase49/README.md](../research/phase49/README.md),
[research/phase50/README.md](../research/phase50/README.md)). On the L1 route (Arcade NORMAL, RNG + RANK ARCADE, your
loader barriers):

| What | Identical through update |
| --- | --- |
| Rank | 707 |
| Seed | 621 |
| Score | 682 |
| P1 position | 1,262 |

**The first difference.** At update 622 the arcade's RNG runs one LCG step ahead (`0x979ACDEB → 0xA6697748`). The
first type-13 plane appears with Y = 448 on the PS2 and Y = 559 in MAME. Same X (368), same HP, same base score.
Matching only that plane's Y (`TYPE13_LANE_TRACE`) fixes the first kill (681) and the first volley (726). The seed
difference stays.

**Suggested path:**

1. Find the type-13 creation path in both programs:
   * arcade enemy table 192 × 0xB4 at 0x0C26CD40;
   * PS2 enemy table at 0x0045A840.
2. Find the caller that draws the extra random number:
   * arcade `rand` 0x0C0AFE40, seed 0x0C1F6178;
   * PS2 `rand` 0x00110FE0.

   A write tap on the seed with the PC, in the interpreter (`-nodrc`, where the PC is exact), names the caller.
3. Decide whether it is a port difference to fix on the PS2 side (like RANK ARCADE's five words), or a timing
   difference the loader barriers should absorb.
4. The other residency misses still to map:
   * type 13 at 594;
   * two type-15 checks at 1400.

**Why it matters beyond parity.** Every update added to the identical stretch gives Claude verified game state for
checking the PS2-side slowdown counts.

**Deliverables:**

* `research/phase49` (or a new phase) updated with the new first difference;
* any PS2 fix as an option-gated change, with a `TEST_MATRIX.csv` row.

## Task 2: Arcade settings parity

Compare the PS2 Arcade defaults with the original arcade's factory EEPROM defaults (MAME with fresh NVRAM is the
reference):

* lives;
* bombs;
* extend scores;
* difficulty;
* anything else in the arcade's test-menu settings.

Then check the continue and two-player cases in lockstep (Phase 50's open list: life loss, continue, pickups).

**Deliverables:**

* a table of every setting (arcade default, PS2 default, where each is stored);
* the fix for any mismatch, behind ARCADE MODE so the retail PS2 behaviour stays the default.

## Task 3: known timing and content differences

From the earlier lists ([PRIORITIES_2026-12-01.md](PRIORITIES_2026-12-01.md) and the previous handoff):

* **Stage 6 rose form.** About 10% short.
* **Stage 5 boss.** About 1.5% fast.
* **Stage 6 midboss (type 69).** The PS2 calls harder 0x800 at 0x00162FD8. It is unconfirmed whether Arcade reaches it.
  Play Arcade with RANK ARCADE to it and compare with MAME.

**Deliverable:** for each, measure against MAME (base Ibara for Arcade, `ibarablk` for Noir) and name the cause
before changing anything.

## Task 4: boss-clear roses, remaining items

Production code is in `ps2/hooks/bl_boss_roses.c` (replay format 11+).

* **Popup.** Check the popup on screen (PCSX2 screenshots).
* **Mixed merges.** A boss rose merging with an ordinary rose currently falls back to stock scoring: decide the
  Black Label behaviour from MAME `ibarablk` and match it.
* **Two players.**

## Task 5: PCB input tools for Black Label

[docs/PCB_INPUT_PLAYER.md](PCB_INPUT_PLAYER.md) covers the original Ibara only:

* `pcb_player/main.py`;
* `tools/pcb_inputs.py`;
* the `PADLOG=` option of `arcade_sync.lua`.

Make the same path work for `ibarablk`: a pure (no writes into the game) per-frame control log from a MAME run of
`tools/mame_replay.lua`, converted to `inputs.bin`. The user's PCB has not arrived yet; the tools should be ready
when it does.

**Deliverables:**

* `PADLOG=` support in `mame_replay.lua` (or a shared helper);
* the doc updated;
* a test in `tests/test_pcb_tap.py` or a new test file.

## Optional research: MAME's interpreter and recompiler disagree

On the pinned master `50a26b44`, the same Stage 6 fixture holds:

* **interpreter** (`-nodrc`): 602 refreshes for 600 updates;
* **recompiler** (`-drc`, the reference): 988.

If you have time, find which cycle counting differs; [docs/MAME_REFERENCE.md](MAME_REFERENCE.md) has the build.
Low priority: the slowdown work uses the recompiler.

## Reproduce

* **ROMs** (the user's; never commit them):
  * base `ibara.zip`, fetched through `dl.dropboxusercontent.com`;
  * `ibarablk.zip`.
* **MAME.** Master `50a26b44` with `research/phase51/mame_cv1k_probe.patch` applied. The probe is off unless
  `IBARA_PROBE` is set, and the patch also fixes Lua write taps on master. Build as in
  [docs/MAME_REFERENCE.md](MAME_REFERENCE.md).
* **Replays.**
  * `python3 tools/replay_inputs.py CARD out/` exports every replay on a card.
  * The user's cards hold an 84,618-update Arcade run and a 12,244-update Noir run.
  * A drifted run plays to its end with `INVINCIBLE=1`.
* **SH-3 disassembly.**
  * Capstone, SH-3 little-endian.
  * The ROM is little-endian 16-bit words: swap the halves of 32-bit literals.
  * Do not name a script `dis.py`.
* **The original Ibara's gameplay tick 0x0C21F880** restarts and counts down outside gameplay, so key long runs by
  update count, not by tick.

## When you hand back

* A handoff in `docs/` with what changed, the evidence and the open items.
* `TEST_MATRIX.csv` rows for anything that needs a hardware or PCSX2 pass.
* Both patches regenerated if the hook image changed.
