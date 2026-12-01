# Priorities, 1 December 2026

Mainline: `claude/ibara-black-label-ps2-rm9qnw`, fast-forwarded to Codex's candidate (its handoff
[HANDOFF_TO_CLAUDE_2026-12-01.md](HANDOFF_TO_CLAUDE_2026-12-01.md), hardware candidate `0288d3a`). Both agents work
from this branch.

## P0: unblock the hardware candidate

1. **Hardware pass on `0288d3a`** (user):
   * the saved Noir card replay through Stage 2
   * H22: Stage 3 boss into Stage 4
   * H23: boss erase
   * the CONFIG save prompt and its title; retail save untouched
2. ~~One mainline branch~~ (done: fast-forward to Codex's handoff).
3. ~~Reproducible build~~ (done). The committed patch reproduces from the committed prebuilt images: target
   SHA-256 `c11f58b7…a90b`. Two compilers had produced different code from the same sources.
   * Release discs now use the committed images.
   * Images record their toolchain and refresh only with `PINNED_TOOLCHAIN` (Ubuntu 24.04 gcc-mips-linux-gnu 12.4.0,
     binutils 2.42).
   * The committed images predate the pin ("unrecorded"). The next refresh, after the hardware pass, rebuilds them
     with the pinned toolchain, which changes the disc. Retest briefly after that.
   * Codex: install the same packages, or ask before refreshing with `--any-toolchain`.

## P1: correctness before more features

4. ~~RAM map~~ (done, LOADER_GATES.md): stage data peaks at 0x017DA000 in Stage 6; the replay buffer and card
   buffers are clear. Still to check: Arcade/Arrange stage data. Original item:
   * Confirm the replay buffer (0x01D00000, 1.5 MB) and the memory card buffers (0x01E80000) stay clear of stage data,
     which reached 0x01740000 at Stage 4.
   * Check the new settings save's buffers.
   * Use a `LIVES_TEST` build.
5. ~~Move the replay trace buffers~~ (done: `TRACE_LO` 0x01900000). Next, the full-length replay campaign:
   each mode through every stage transition, with per-update checkpoints and pool hashes. The traces overlap Stage 4's
   data today, so they are Stage 1 only.
6. ~~Patch literal budget~~ (done, K82: our hook image 75 KB of 128 KB; other data 3.8 KB of a 16 KB game-data guard). Original: 78.8 KB of the 80 KiB cap. Shrink the hook image rather than raising the cap again.
7. **Hardware regressions:**
   * a fresh replay after Pause → Restart; a replay after an Arcade finish
   * early exit and delete
   * an Arrange replay with changed stock settings
   * a 2P Noir replay
   * Auto Bomb
   * Practice loadouts
   * health bars

## P2: parity and content

8. Decide whether replays carry the Arcade slowdown and rank gauge settings.
9. Gameplay parity:
   * BL's rose drops during the boss bullet cancel
   * Stage 6 rose-form duration and barrage
   * player damage and pod fire measurements
10. Slowdown model: pin the MAME reference version, then the PCB tap reference windows (research/phase22).
11. Title art (with slowdown, the content gate before Full Bloom 1.0).

**Parked:** MemCard PRO2 loading (depended on the SD card); the Mushihimesama follow-on.

## Found on the way

* ~~K79 regression: Noir Practice STAGE SELECT~~ fixed in K80 (all modes: the retail row 1-2 handlers fall
  through to K79's hook, which sent them to PLAY DATA). Hardware check H31. Original note: Confirming STAGE SELECT opens the old PLAY DATA popup (DEFAULT /
  DATA 1) one row lower and the stage stays 1; the highlight and the cursor row disagree in Noir's shortened menu
  (`practice_loadout.c`, `PRACTICE_LOADOUT_PATCHES`). START POSITION is probably affected the same way. P0 for the next
  K79 pass; add to the hardware list.

## Replay checker (K82)

`WORK=<pcsx2 work dir> python3 tools/replay_check.py CARD.ps2 PATCHED.iso` plays every replay on a card image
through the REPLAY menu in PCSX2 (cold boot each, frame limiter off) and reports updates played, the end checkpoint
(score, seed, stage tick), stream errors and loader-gate counts. First run (test card): Arcade format 8 (2,315
updates), Arcade format 2 (2,809) and Noir format 8 (1,853) all played to a matching end with no unmatched loader
checks. Next: the user's hardware recordings through Stage 6.
