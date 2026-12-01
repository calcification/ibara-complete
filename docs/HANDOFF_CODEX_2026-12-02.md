# Handoff to Codex, 2 December 2026

Mainline: `claude/ibara-black-label-ps2-rm9qnw` (K67–K84, including all of Codex's K68–K79 work). Start from it, not
from older `codex/*` branches. Current build: patch 48,043 bytes, disc SHA-256
`7f4c177cd37dcf333b74af69cacc635c8ab259d12ab04760b24e6fb61f7735a6` (patched == built), 69 tests pass.

## What changed since Codex's 1 December handoff

| ID | Change |
| --- | --- |
| K80 | Practice STAGE SELECT / START POSITION popups fixed in every mode (K79's hook sent rows 0–2 to PLAY DATA) |
| K81 | Every added row opens the retail drop-down list instead of cycling on Circle; Arcade SLOWDOWN and the L2+R2 test removed from the build |
| K82 | `tools/replay_check.py`: plays every replay on a card image in PCSX2 and checks its end state; patch literal cap split into hook image (128 KB) and other data (16 KB) |
| K83 | Boss health bar shows for the Stage 3 boss and Stage 5's second form (PCSX2 check pending); replay folder names read the CD clock directly |
| K84 | Replay format 9: frames without a game update (CONTINUE, pause) keep their pad-block input |

Also: the hook toolchain is pinned (see below), the RAM map is measured (`research/phase47/LOADER_GATES.md`), and
`docs/PRIORITIES_2026-12-01.md` holds the overall list.

## Ground rules

* **Toolchain:** Ubuntu 24.04 `gcc-mips-linux-gnu` 12.4.0 and `binutils-mips-linux-gnu` 2.42 (`PINNED_TOOLCHAIN` in
  `scripts/build_ee_hooks.py`). With another compiler, `build_ee_hooks.py` builds but does not refresh
  `ps2/prebuilt/*.json` (use `--any-toolchain` only after asking), and release discs use the committed images.
* **Claude is working on** the replay code (`ps2/hooks/rpl.c`, `game_start.c`, `replaymenu.c`, `endrun.c`) and the
  option menus (`options.c`, `practice_loadout.c`). Leave those alone; for replay questions run `tools/replay_check.py`.
* **Before pushing code:** rebuild the hooks, regenerate `patcher/ibara_kuro.patch`, check that a patched disc equals a
  direct `--bl-rom` build (`cmp`), and run the tests. The patch test compares the committed patch with the committed
  hook image, so both change together.
* **Memory:** the game's stage data reaches 0x017DA000 (Stage 6). Our buffers: test traces 0x01900000 (`TRACE_LO`),
  gap runs 0x01CF0000, replay 0x01D00000, card 0x01E80000, hook image 0x01F00000+. Keep new buffers out of
  0x00980000–0x017DA000.

## Tasks, in priority order

### 1. Roses during the boss bullet cancel

Black Label drops roses while it clears bullets after a boss; the port does not. Codex's `554e3e9` notes
(`research/phase17/BOSS_CANCEL_FEEDBACK.md`) list the drop count and level as open. Measure them per boss in MAME
(the cancel parts are in `research/phase17/README.md`), then add them to the cancel in `ps2/hooks/bl_enemy.c`.
Done when each boss kill in PCSX2 drops the same roses as MAME.

### 2. Banner rectangles for logo texture 876

`docs/LOGO_SPEC.md` measures the title (875) and Mode Select (945) draws, but not the small 鋳薔薇 and IBARA plates
in texture 876 (attract and high-score banners). Capture those draws in PCSX2 (source rectangle, sprite size,
blend), add them to `LOGO_SPEC.md`, and add them to `ENTRIES` in `tools/logo_reference.py` so the artist pack crops
them. Documentation and tooling only.

### 3. Stage 6 parity

From Codex's own list: Stage 6 rose-form duration and barrage, and matched player-damage and pod-fire measurements
against MAME. Use a rolling capture and record the stage counter before a full-stage logger campaign.

### 4. Slowdown groundwork (research only)

Slowdown will return as one CONFIG option for all three modes (the user's decision). For now: settle on one MAME
version as the timing reference and get the PCB tap kit (`tools/pcb_tap/`) ready for the original board.
`ps2/hooks/arcade_slowdown.c` stays out of the build; no game code until the option's behaviour is decided with the
user.

### 5. Arcade and Arrange RAM check

The RAM map covered Noir only. Build with `LIVES_TEST` and `RAM_CANARY` (both in `kuro.c`), play Arcade and then
Arrange from Stage 1 through Stage 6, save a state every few minutes, and run `tools/ram_canary.py` on them. Done when
the marked ranges stay untouched (or the writes are documented and our buffers moved).

## Useful tools

* `tools/replay_check.py CARD ISO` (needs `WORK`, the PCSX2 work directory from `tools/pcsx2_session/`): checks every
  replay on a card; `.mc2` cards are converted.
* `tools/ram_canary.py STATES...`, `tools/logo_reference.py ISO OUT`, `tools/mc_read.py` (`--check`, `--get`, `--to-ps2`).
* Noir Practice from the menu: the cursor starts on GAME START (row 0); STAGE SELECT and START POSITION (TOP / BOSS)
  open drop-downs, so any boss can be reached quickly.
