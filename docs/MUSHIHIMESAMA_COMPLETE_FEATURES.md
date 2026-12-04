# Mushihimesama Complete: feature list for Codex

Written 2026-12-04 at the end of Ibara Complete's main development, for the PS2 Mushihimesama (Taito, SLPM-66056
is the Japanese disc; its IOP driver matches Ibara's, see [NEXT_MUSHIHIMESAMA.md](NEXT_MUSHIHIMESAMA.md)).

**Scope of this file.** Everything a "complete" PS2 Mushihimesama needs *besides new game modes*: the menus, settings,
CONFIG options, replays, video, practice, patcher, arcade-parity settings and the tools to verify them. A later
Claude session adds the modes themselves (Ver 1.5, the 360's Novice modes, and so on). Codex's job is to give those
modes a home: menu rows, settings, replays and save handling that work the same way as the existing modes.

Read first, in this order: [NEXT_MUSHIHIMESAMA.md](NEXT_MUSHIHIMESAMA.md) (engine facts to look for again, lessons),
[STATUS.md](../STATUS.md) (how Ibara got to parity and what 1.0 means), `patcher/README.md` (what a user sees).

---

## 0. Ground rules carried over from Ibara

These were learned the hard way; each one cost days when ignored.

1. **Ship nothing copyrighted.** The patch is copy instructions from the user's own disc plus our generated code.
   Art, music and arcade facts come from the user's own MAME ROM set at patch time, checked by size and CRC
   (`patcher/apply_kuro_patch.py`: `read_bl_rom`, ROM tables). `scripts/check_repository_safety.py` before every commit.
2. **The ISO never grows.** New code and art go into existing disc space (`scripts/build_black_label_iso.py` refuses
   a larger image).
3. **Hook C is built n32** (`-mabi=n32`, 16-byte stack frames). Taito's EE code spills 128-bit registers; o32 C
   corrupted `gp` after thread switches. Code entered mid-function must not touch s-registers (`-ffixed-s0..s7`).
4. **Never call into a leaf routine's middle with `jal`.** A leaf keeps its return address in `$ra`; a `jal` hook
   overwrites it and the routine returns into itself forever (Ibara's Stage 2 freeze, `3bab2da`). Jump out with `j`
   and jump back.
5. **Replays are forever.** Any change a replay can see needs a new replay format number and a version gate
   (`ps2/hooks/rpl.c`, `rpl_*()` gates). Old recordings keep their rules.
6. **Reproducible builds.** Pinned toolchain, committed prebuilt hook image (`ps2/prebuilt/kuro.json`), and the
   applied patch must be byte-identical to a direct build (`cmp`), with and without the optional ROMs.
7. **Test data stays out of the game's RAM.** Keep a RAM map (Ibara: commit `f7ddc8a`, stage data peaks at
   0x017DA000) and a canary test (`tools/ram_canary.py`). Stage data grows late in the game: Ibara's replay
   buffer was overwritten at Stage 4 until it moved (`d54338a`).
8. **Every added menu row uses the game's own widgets** (its drop-down list, help lines, sounds), never a new UI.
9. **Status lives in the repo.** Keep a `STATUS.md` and regenerate a commit history (`scripts/history_log.py`).

---

## 1. Mode Select and menu structure

| Ibara feature | What it does | Mushihimesama equivalent |
| --- | --- | --- |
| Extra Mode Select row (`NOIR MODE`, third row) | Switches the new mode's rules on at once; EXIT switches them off | One row per added mode (Ver 1.5, Novice, ...), added by the modes session; Codex prepares the row mechanism and naming |
| Row label from the disc's own letterforms | `scripts/native_menu_label.py` builds a label from existing menu lettering, no new font | Same: every new label is assembled from glyphs already on the disc |
| Header plaque in the mode's colour (blue NOIR MODE) | Mode identity without new art | A distinct colour per added mode from the palette already used on the disc |
| NOW LOADING banner skipped behind the selector (K40) | Faster menus | Check if Mushihimesama has the same banner |
| Per-mode menus: GAME START, PRACTICE, REPLAY, CONFIG, KEY CONFIG | Each mode has the same set | Each added mode gets the same set as the existing modes |

**Design language.** Ibara's Black Label mode is called **NOIR MODE**: inspired by the arcade name (Black Label ->
noir), not a copy of it, and drawn only with lettering already on the PS2 disc. Do the same for Mushihimesama:

- Name added modes by their idea, not their trademark (Ver 1.5's harder bullets, the 360's Novice), in the disc's
  own font.
- Reuse the disc's frames, colours and sounds; tint, don't redraw.
- Help text (two lines per row, Japanese) in the game's existing style; Shift-JIS strings in the hook C, like
  `gs_rng` in `ps2/hooks/game_options.c`.

## 2. OPTION menu

| Ibara | Notes for Mushihimesama |
| --- | --- |
| **OPTION -> GAME SETTING** (`ps2/hooks/game_options.c`): GAME LOGIC, RANK, SLOWDOWN, each PS2 (default) / ARCADE | Same screen and rows. Mushihimesama has no rank in the Ibara sense: replace RANK with whatever the arcade has that the port does differently (check), or drop the row. Values saved with settings and recorded in replays |
| **SCREEN SETTING -> SCREEN MODE**: Yoko interlaced, unfiltered; TATE R / TATE L full-frame 240p (240 active lines, NTSC) | `ps2/hooks/video.c`, `scripts/build_ee_hooks.py video_profile`. Mushihimesama is a vertical game: Tate 240p matters most |
| Settings saved on the card with a PS2 Browser title (`IBARA / SETTINGS`, `settings.c`, `mcfile.c`) | Separate file next to the retail save, never in it; old values carried forward; unknown values ignored |

## 3. Per-mode CONFIG rows

Every added row opens the retail drop-down (Up/Down, Circle sets, Cross cancels) and saves on leaving CONFIG.

| Row | Ibara behaviour | Default |
| --- | --- | --- |
| RANK GAUGE | On-screen rank bar (Arcade: hides the stage name to make room) | Arcade OFF, Noir ON. Mushihimesama: only if the game has a rank-like value worth showing |
| HEALTH BARS | Boss core HP using the game's own HUD sprites (`boss_health.c`) | OFF in arcade-style modes, ON in Arrange |
| AUTO BOMB | A hit spends a full bomb to save the ship (`auto_bomb.c`) | OFF |
| PLAYER STOCK, BOMB STOCK, EXTEND, CONTINUE (Arrange) | Arrange's starting stock and extends, original values by default | As the original |
| FIGHTER TYPE / ship choice | Per-player ship choice when a mode has no select screen | Where the mode needs it |
| KEY CONFIG | Shared layout between modes with the same buttons | Match Mushihimesama's modes |

## 4. Practice

| Ibara | Notes |
| --- | --- |
| PRACTICE in each mode (STAGE SELECT, START POSITION; K80 fixed their popups) | Same in every mode, added modes included |
| BOMB STOCK (0-4 or DEFAULT) and WEAPONS loadout rows (`practice_loadout.c`, K79) | Mushihimesama: bomb stock and power level; ship choice |
| Practice isolated from retail play records and saves | Must not write rankings or Play Data |
| Restart keeps the stage, re-applies the loadout | Same |

## 5. Replays (the largest system; copy it whole)

Files: `ps2/hooks/rpl.c` (recorder/player, formats), `replay.c`, `replay_events.c`, `replaymenu.c`, `endrun.c`,
`mcfile.c`; tools `tools/replay_check.py`, `tools/mc_read.py`, `tools/replay_inputs.py`.

| Feature | Detail |
| --- | --- |
| Every game is recorded (K63) | Per update: pad words, the rank delta, loader-wait answers ("gates": the game's texture/loader waits are recorded and answered on playback so load times cannot desync, format 4) |
| Start state | Seed, settings, ship, stock, background/camera, full shot pool; a game starts clean (K62) |
| Save at the end of a run (K64) | Native dialog; one replay per save file; date, stage, score columns; Square deletes with the native confirm (No selected) |
| REPLAY in every mode's menu (K65) | Playback overlay, P shown once the run had paused; exiting stops the music |
| CONTINUE and pause kept (K84, format 9); recorded pauses skipped (K86) | |
| Checkpoints every 512 updates (K85, format 10) | The checker reports the first diverging checkpoint |
| Format number, not product version, in the file | `RPL_FORMAT`; each gameplay change adds a number with a one-line description |
| Two-player playback and deletion; Arrange replay settings saved | Codex, 11-29 |
| Restart discards the attempt; new run records from Stage 1 | |
| Checker | `tools/replay_check.py CARD ISO` plays every replay on a card in headless PCSX2 and reports a matching end or the first divergence |

## 6. Arcade parity settings (the PS2 / ARCADE switches)

| Setting | What ARCADE does in Ibara | Mushihimesama |
| --- | --- | --- |
| GAME LOGIC (`rng_arcade.c`, code name RNG ARCADE) | Starts from the arcade's seed and draws every random number as the arcade does; runs the arcade's rules where the port differs (allocators, script ops, enemy rules: formats 13-27) | Same approach. Find the port's differences by lockstep, not by reading |
| RANK (`rank_arcade.c`) | The arcade's rank, including its time creep while the disc loads | Only if relevant |
| SLOWDOWN (`arcade_slowdown.c`, `arcade_cost*.h`) | Predicts the arcade CPU's time per update from the game's objects and holds a refresh past 16.57 ms | Same method: fit a cost model against MAME, then the PCB |

The patcher requires the user's arcade ROM set when an ARCADE setting reads facts from the arcade program
(Ibara: the background grid's leftover bytes). Mushihimesama's MAME sets: `mushisam` (and clones `mushisama`,
`mushisamb`) in `src/mame/cave/cv1k.cpp`. There is no Ver 1.5 arcade set in MAME, so Ver 1.5 parity needs another
reference (the 360 / PC release); plan for that early.

## 7. Video and presentation

- Tate 240p with 240 active lines; Yoko interlaced without filtering (`video.c`).
- Boss health bars, rank gauge, HUD margins and weapon/stock bars all reuse the game's own sprites.
- Mode-specific music from the user's ROM where the arcade version differs (Ibara decodes YMZ770 AMM audio from the
  ROM: `patcher/amm_decode.py`, `bl_music.py`; Mushihimesama's CV1000 uses the same sound chip).
- Art from the user's ROM: `patcher/apply_kuro_patch.py` tagged segments, Phase 20 blitter loggers to find it.

## 8. Patcher and release

- Two patches: with and without the optional ROM set (`ibara_kuro.patch`, `ibara_base.patch`), both from plain
  builds, both checked by `cmp` against direct builds, both under the size cap in `scripts/make_patch.py` (tested).
- Windows drag-and-drop `.bat`; the patcher reads only, verifies the output's SHA-256, deletes it on mismatch.
- `tests/` (pytest) covers hooks, patcher, replay inputs, PCB tap; extend it for every new feature (Ibara caught the
  CONFIG EXIT row bug, `b8cc120`, only after adding a test).

## 9. Tools to copy (game-independent)

| Tool | Path |
| --- | --- |
| EE hook toolchain, bake into the ELF, PNACH output | `scripts/build_ee_hooks.py`, `ps2/link.ld`, `ps2/hooks/stub.S` |
| Disc rebuild (same size), patch maker, patcher | `scripts/build_black_label_iso.py`, `scripts/make_patch.py`, `patcher/` |
| Menu label from disc lettering | `scripts/native_menu_label.py` |
| PCSX2 headless driving, savestate reads | `tools/pcsx2_session/`, `scripts/pcsx2_headless.py`, `scripts/p2s_tools.py`, `scripts/pcsx2_pine.py` |
| Memory card reader, replay checker | `tools/mc_read.py`, `tools/replay_check.py` |
| PS2 <-> MAME lockstep (replay fed to MAME update by update, loader waits matched) | `tools/arcade_sync.lua`, `tools/arcade_trace_ps2.py`, `research/phase49`, `research/phase53` (stage-entry fixtures) |
| Lockstep debugging (disassembly, per-tick dumps, RNG registers) | `research/tools/` and its README (method) |
| Arcade CPU cost model for slowdown | `research/phase51`, `ps2/hooks/arcade_cost*.h` |
| PCB input player (Pico firmware, MAME per-frame log, compare) | `tools/pcb_tap/`, `docs/PCB_INPUT_PLAYER.md` |
| Status and history | `STATUS.md` pattern, `scripts/history_log.py` |

Addresses in these tools are Ibara's. Each tool keeps them in one place (constants at the top or a profile), so
porting is mostly finding the same routines in Mushihimesama by pattern (NEXT_MUSHIHIMESAMA.md lists which).

## 10. Suggested order for Codex

1. Identify the disc and executable; port the toolchain, patcher, safety check and tests; build a no-op patch that
   applies byte-identically.
2. Map the frontend: Mode Select, OPTION, CONFIG, PRACTICE, their row tables, dispatcher, help pointers, drop-down
   (Ibara phases 4 and 17). Add one harmless row end to end as the template.
3. Settings file on the card, then the replay system (recorder, gates, start state, menu, checker). Replays first,
   because every later gameplay change needs the format gate.
4. CONFIG rows, Practice loadout, health bars, video.
5. GAME SETTING with the three switches present but PS2-only until lockstep work fills in ARCADE.
6. Leave clean hooks for the modes session: a Mode Select row template, a per-mode settings block, per-mode replay
   folders and a mode id in the replay header.
