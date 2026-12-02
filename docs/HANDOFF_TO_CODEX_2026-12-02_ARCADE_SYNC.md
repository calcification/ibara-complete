# Handoff to Codex: arcade lockstep, slowdown tools, K85–K87 (2 December 2026, evening)

Mainline: `claude/ibara-black-label-ps2-rm9qnw` at `40c123a` (or later). Start from it. 72 tests pass. The ground
rules in [HANDOFF_CODEX_2026-12-02.md](HANDOFF_CODEX_2026-12-02.md) still hold (pinned toolchain; rebuild hooks,
regenerate the patches and `cmp` against a direct build before pushing code). One change to them: Claude is handing
over, so the replay code (`rpl.c` and friends) is yours too.

## What landed since the morning handoff

| ID | Change | State |
| --- | --- | --- |
| K85 | Replay format 10: checkpoints (score, seed, scene/tick) every 512 updates; `tools/replay_check.py` reports the first divergence | PCSX2 pass |
| K86 | Playback closes recorded pauses before they draw; the overlay adds " P" once the run has paused. Your boss-clear roses are in production as `ps2/hooks/bl_boss_roses.c` (format 11 replays keep them; formats 2–10 play the old roseless clear, `rpl_boss_roses`) | PCSX2 pass; hardware pending |
| K87 | Patcher: NOIR MODE only with the **complete** ibarablk set (u4, u2, u23, u24 by size and CRC). Without `--bl-rom` it applies the new `patcher/ibara_base.patch` (retail Mode Select, no NOIR row; `build_black_label_iso.py --no-noir`) | both patcher outputs byte-identical to their builds |
| — | `tools/mame_slowdown.py` + `tools/mame_replay.lua`: Noir replays from a card played in MAME's Black Label, one recorded update per BL update, logging held refreshes | works; see below |
| Phase 49 | `tools/arcade_sync.lua` / `.py`: PS2 **Arcade** replays in lockstep with MAME's original Ibara | first pass; **your main task** |
| K90 | RANK ARCADE is live (`ps2/hooks/rank_arcade.c`): your five words, switched at runtime in ARCADE MODE only, plus the tick-320 Stage 1 entry rank. Static audit of every rank call in both programs and the lockstep result (rank identical to update 707) in [research/phase50](../research/phase50/README.md). Next lockstep difference: one extra arcade RNG draw at update 622 | PCSX2 + MAME pass |
| K89 | OPTION > GAME SETTING: RNG, RANK, SLOWDOWN, each PS2 (default) / ARCADE (`ps2/hooks/game_options.c`). RNG ARCADE applies K88's seed (PS2 keeps the port's). RANK and SLOWDOWN do nothing yet: read them with `rpl_game_opts()` (bit 1 RANK, bit 2 SLOWDOWN; the recording's values during playback, replay format 12) when the arcade rank and slowdown rules land | PCSX2 pass |
| K88 | Each game starts with the arcade's seed (0x3039 Arcade/Arrange, 0 Noir), also after a restart; new recordings need no seed injection (`INJECT=0` matches as far as injection did) | PCSX2 + MAME pass |

Both patches change together with the hook image: regenerate both when the image changes
(`make_patch.py ... built.iso --output patcher/ibara_kuro.patch` from a plain build, and from a `--no-noir` build for
`ibara_base.patch`); `tests/test_patcher.py` checks both.

For lockstep recordings set OPTION > GAME SETTING > RNG to ARCADE (otherwise the seed carries over as on the retail
port, and `tools/arcade_sync.lua` injects it).

## Main task: zero drift between a PS2 Arcade replay and the arcade

The user's goal: same inputs, same game, so every remaining difference is a port difference (and the same run gives
the arcade's slowdown for the slowdown model). Read [research/phase49/README.md](../research/phase49/README.md) first:
it has the arcade address map, the method and the findings. Summary:

* Same RNG in both. The arcade resets its seed at each game start; the PS2 does not. With the PS2's start state
  injected at the arcade's first Stage 1 update (seed, rank, P1 position, the auto-fire bytes P1 +607..+613 → arcade
  +600..+606), the seed stays in step for **277 updates**.
* **Main drift source: disc loading.** The PS2's Stage 1 script waited 342 updates on FF27 and 34 enemy spawns missed
  residency; the arcade's script has no such command, so its enemies arrive 319 updates earlier. Every replay records
  each loader answer per update (op 0x81: kind << 12 | argument << 1 | result; kinds in
  `research/phase47/LOADER_GATES.md`). Next: make the arcade wait where the PS2 waited.
  * The arcade interpreter (0x0C060E50) compares each record's time with the script clock 0x0C283CA4 and dispatches
    FFxx commands through the table 0x0C163354; a handler returning 0 is retried. The PS2's equivalent
    (0x001157F0..) uses `$gp-28400` (pointer) and `$gp-28448 >> 16` (0x00338DD0, a 16.16 value that looks like the
    vertical scroll) as the clock. First check what the PS2's clock and scroll do during the FF27 wait (add them to
    `RPL_XTRACE`), then stall the arcade the same way (script and code are in RAM: a barrier record or a stub handler
    the Lua script controls per update).
  * Residency misses: decide whether a PS2 miss drops the spawn or retries it next update, then skip or delay the same
    spawns on the arcade.
* **Rank creep:** the arcade's stored rank creeps 0x10 per update from the first update; the PS2 Arcade's stays flat
  for ~600 updates and the replay's per-update rank field is 0. Re-check after loading is matched; if it persists it
  is a port difference.
* After that: Arcade settings (PS2 `arcade[8]` config vs the arcade's EEPROM defaults: lives, bombs, extend,
  difficulty) and the 2-player and continue cases.

### Reproduce

* ROMs (the user's, never commit): base Ibara `ibara.zip` from the user's Dropbox link (fetch through
  `dl.dropboxusercontent.com`; the `www.dropbox.com` link redirects to a per-request host the network policy refuses);
  `ibarablk.zip` as before.
* MAME: master `50a26b44`, CV1000 only ([docs/MAME_REFERENCE.md](MAME_REFERENCE.md) has the build line and why).
  Lua write taps do not work in master (64-bit bus values); use the Ubuntu MAME 0.264 with `-nodrc` for taps (game code
  is the same).
* PS2 trace run: build a disc with the `RPL_XTRACE` define (patch `HOOKS["kuro"]["defines"]` in a local builder, as
  `research/phase17/build_boss_rose_probe.py` does), record an Arcade game in PCSX2, savestate, then read the recording
  (0x01D00000, header + stream) and the trace (`TRACE_LO` 0x01900000, 32 bytes per update) from the savestate.
  `tools/replay_inputs.py REPLAY.DAT OUT` accepts the bare recording.
* Arcade run: `REPLAY=OUT/<name>.txt OUT=arc.txt cv1k ibara -rompath ROMS -nothrottle -video none -sound none
  -skip_gameinfo -noreadconfig -cfg_directory C -nvram_directory N -nonvram_save -autoboot_delay 0
  -autoboot_script tools/arcade_sync.lua`, then `python3 tools/arcade_sync.py ps2_trace.txt arc.txt`.
* SH-3 disassembly: `pip install capstone` (5.x has SuperH); the program ROM is little-endian 16-bit words, so decode
  with `CS_MODE_SH3 | CS_MODE_LITTLE_ENDIAN` and swap the halves of 32-bit literals. Do not name a script `dis.py`.

## Noir slowdown tool (done, for reference)

`python3 tools/mame_slowdown.py CARD OUT --mame cv1k --rompath ROMS --invincible`. On the user's hardware Noir replay:
MAME 0.264 held 0 refreshes, master 15 (updates 6,900–6,959, Stage 1 boss). Black Label is a different program from
the PS2 port, so these runs drift quickly (the BL player died at update 464 without `--invincible`). Stage 1 is aligned
on the replay's own stage tick. Once the Arcade lockstep works, the same approach could return to Noir only where
Noir and BL share code.

## Still open from before

* Hardware: K84–K86 replays (Arcade with continue and pause; a format 11 Noir run through a boss clear), H34.
* Roses: popup rendering on screen, mixed merges (boss rose + ordinary rose falls back to stock scoring), two players.
* Codex's own list in `docs/PRIORITIES_2026-12-01.md` (title art, Stage 6 rose form ~10% short, Stage 5 boss 1.5%
  fast, slowdown model).
* The environment allowlist has an unneeded Dropbox host (`uc4d8c4b8bd3c181562037d559ae.dl.dropboxusercontent.com`);
  the user may remove it.
