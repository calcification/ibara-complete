# Handoff to Codex, 29 November 2026

Branch `claude/ibara-black-label-ps2-rm9qnw` (head d54338a and this note). Codex's
`codex/noir-release-replay-drift` (d156b63) is merged into it, so its replay work continues here.

## Shipped since K65

| ID | What | Notes |
|---|---|---|
| K66 | Replay format 4 | `ps2/hooks/rpl.c`, `game_start.c`; read [LOADER_GATES.md](../research/phase47/LOADER_GATES.md) first |
| K67 | Stage 3 boss freeze fixed | Replay buffer moved from 0x01700000 (Stage 4 loads data up to about 0x01740000) to 0x01D00000, 1.5 MB |

Format 4 has three parts:

* **Loader gates:** the texture residency check 0x00135D70 and script commands FF08, FF0C, FF10, FF27 and FF28 are recorded per update, including between updates (via 0x0013BFA0). Playback replays the answers and holds on the draw-only path 0x0012E1EC.
* **Stage 1 start:** every mode except Practice starts its replay at Stage 1.
* **Start state:** the header also saves the shot counter 0x00338F48..54, the pod records, the background slots 0x00470A40 and the camera 0x00338DD4. A clean start clears the shot pool 0x0044C9C0..0x0044EA40.

Results in PCSX2, through the real REPLAY menu:

* Noir, 3 runs, and Arcade, 1 run, are identical at every update, both in checkpoints and in 8 pool hashes.
* Arrange's end state matches.

Formats 2 and 3 still load.

Release patch: 41,490 bytes. The built disc's SHA-256 is e49354f4c4f606540aa9ce70ca76cdac1b2d948969ebe9b65d059bef78686ae0, and a patched disc is byte-identical to it. 67 tests pass. `make_patch.py` `MAX_DATA_TOTAL` was raised to 80 KiB, because the hook image is about 82 KB.

## Test tooling

* **Trace defines in `rpl.c`** (described in LOADER_GATES.md):
  * `RPL_TRACE`, with `RPL_CK_EVERY=1u`
  * `RPL_RNG_TRACE`; needs the patch `(0x00111050, 0x0C0580C4, "jal", "rpl_rng_entry")`
  * `RPL_HASH_TRACE`
  * `RPL_HP_TRACE`
  * `RPL_POOL_AT=n`

  The trace buffers live at 0x01650000..0x016F0000 and are only safe in Stage 1.
* **`LIVES_TEST`** in `kuro.c` keeps P1's stock topped up during long PCSX2 runs.
* **Noir Practice from the menu:** PRACTICE, then confirm on the hidden row 0, which sits above STAGE SELECT and is drawn off-screen in Tate. Practice continues from stage to stage.

## Open items (user hardware notes from the K65 build, Noir)

1. **Noir pause-menu Restart (K69).** The retail restart bypasses
   the player-start hook at 0x001CE6E0. When the pause menu returns
   Restart (3), Noir now queues ship selection for the active sides.
   It uses the regular selector once the restarted stage is ready.
   In PCSX2 2.8.2, two consecutive restarts from normal Stage 1
   opened ship select at its first step and held the stage clock.
   The two confirmed ships (Spread B, then Straight C) reached
   gameplay and matched the CONFIG fighter word. Hardware check
   H24 exercises the same sequence.
2. **Boss bullet-cancel feedback (K68).** Noir now calls the PS2's
   native erase animation. [The follow-up trace](../research/phase17/BOSS_CANCEL_FEEDBACK.md)
   also found arcade rose drops. Their level and rank behavior still need to be ported.
3. **Hardware retests:** H22 (play Noir through the Stage 3 boss into Stage 4), then H20 and H21 (save a replay and play it back in each mode).
4. **Replays still to do:**
   * Rank and slowdown options in the header.
   * Practice replays are outside the current scope.
   * [Format 5](../research/phase47/README.md#replay-format-5) covers Arrange CONFIG, two-player metadata, and delete from the list.
   * one full-length run per mode through every stage, checked with the trace build. Stage transitions are covered by the gates, but only Stage 1 has been traced per update.
5. **Effects pool size:** `game_start_reset` clears 532 effect records, but the effects pool has 576 (0x00468340..0x00470A40). This is harmless today because only inactive records are cleared.
