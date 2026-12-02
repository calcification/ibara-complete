# Handoff to Codex: Black Label slowdown and the rest of 1.0 parity (2 December 2026, late)

Mainline: `claude/ibara-black-label-ps2-rm9qnw` at the commit that adds this file, or later. Start from it. It
contains your `codex/arcade-loader-sync` work (merged), K91 (SLOWDOWN ARCADE) and K92 (RNG ARCADE single generator).

## Ground rules (unchanged)

* Use the pinned toolchain.
* After a code change, rebuild the hooks and regenerate **both** patches:
  * `patcher/ibara_kuro.patch` from a plain build;
  * `patcher/ibara_base.patch` from a `--no-noir` build.
* `cmp` each applied patch against a direct build before pushing. Compare the KURO patch with `--bl-rom` on both
  sides.
* `tests/` must pass.
* Never commit ROMs.
* A change that alters gameplay in a recorded replay needs a replay format bump and a version gate (see
  `rpl_rng_calls` and `rpl_slowdown_all_modes` in `ps2/hooks/rpl.c`).

## The user's policy for slowdown (new)

1. **Arcade rules in all three modes.** SLOWDOWN ARCADE now acts in ARCADE MODE, NOIR MODE and Arrange (replay
   format 14; earlier Noir and Arrange recordings play back without it). Arrange has no arcade original and uses the
   original Ibara's rules for good.
2. **Black Label is measured in MAME only.** A Black Label PCB is out of reach. MAME `ibarablk` is the reference for
   Noir.
3. **The original Ibara's PCB decides corrections for all modes.** When the user's Ibara PCB arrives, whatever
   difference it shows against MAME is applied to SLOWDOWN ARCADE in all three modes.

So the Black Label PCB input tools (old Task 5) are dropped.

Today Noir runs on the original Ibara's model and upload schedule. That is provisional until Task 1 says whether Black
Label needs its own.

## Where things stand

| Area | State | Where |
| --- | --- | --- |
| Slowdown model | 85-term ridge model of the arcade's CPU cost, fitted on 13 original-Ibara routes. Held-out accuracy 96.4%, slowdown per second within 1.8, cost within 0.20 ms (sd) on lockstep routes. Short hold bursts still weak (event score about 20%). | `research/phase51/`, `ps2/hooks/arcade_cost_model.h`, `arcade_upload_runs.h` |
| SLOWDOWN ARCADE | In PCSX2: 41 holds in 2,013 updates, stable. Now all three modes. | `ps2/hooks/arcade_slowdown.c` (K91) |
| RNG lockstep | Seed identical through update 706 of Stage 1 (was 621). The library rand is redirected to the gameplay seed. | `ps2/hooks/rng_arcade.c` (K92), `research/phase49/README.md` |
| Update 707 | The arcade creates a type-4 trail emitter (effect 130) that the PS2 never creates. Suspects: the PS2 spawner 0x0011DD00's on-screen check or its size table 0x00201140. | `research/phase49/README.md`, "Update 707" |

## Task 1 (most valuable): Black Label slowdown in MAME

Goal: know whether Noir slows like the original Ibara, and if not, fit what differs.

1. **Port the probe to `ibarablk`.**
   * The probe is `research/phase51/mame_cv1k_probe.patch` (off unless `IBARA_PROBE` is set).
   * The feature reader is `research/phase51/features2.lua`.
   * Black Label's program differs. Find its equivalents of:
     * the gameplay tick 0x0C21F880;
     * the enemy table 0x0C26CD40;
     * the effects table 0x0C275E1C;
     * `rand` 0x0C0AFE40;
     * the update loop the probe times.
   * Reuse your Black Label address work from the Noir research where it applies.
2. **Measure Noir.**
   * Play the user's 12,244-update Noir replay in MAME `ibarablk`. Use `tools/mame_replay.lua` and
     `tools/mame_slowdown.py`, with `INVINCIBLE=1` if it drifts.
   * Record, per update, the arcade's cost, its holds and the features.
3. **Test the current model on it.**
   * Score Black Label with the shipped model: `fit_ps2.py`'s evaluation, or `research/phase51/cost_cv.py` with the
     Noir run held out.
   * Report accuracy, slowdown per second and event score next to the Ibara numbers above.
4. **Only if it misses:**
   * fit a Black Label model or upload schedule (same tools, same keep set);
   * add it as a second table in the model header, selected by `kuro_on` in `arcade_slowdown.c`;
   * send Claude the diff first, since that file is Claude's.

**Deliverables:**

* `research/phase52/` (or similar) with the method, the numbers and the reproduce steps;
* the Black Label feature trace files (outside the repo if large; give paths and checksums).

## Task 2: PCSX2 checks of Noir and Arrange slowdown

* Run a Noir stage and an Arrange stage with SLOWDOWN ARCADE on.
* Confirm that holds happen and that nothing breaks:
  * Noir's ship select (`bl_select.c` `sel_active`; holds are off while it is up);
  * Noir's boss-clear roses and rank bar;
  * Arrange's options;
  * replay record and playback in both modes (format 14).
* Add a `TEST_MATRIX.csv` row (K93) for the hardware pass.

## Task 3: rank creep across holds

On the arcade, rank advances once per update, not once per refresh.

* Check with RANK ARCADE plus SLOWDOWN ARCADE in PCSX2 that a held refresh does not advance rank. The rank gate is
  0x0012E47C, swapped by `arcade_slowdown_frame`.
* Do the same in Noir with Black Label's rank.

## Task 4: slowdown in replay playback

* Record with SLOWDOWN ARCADE, then play back. The holds must land on the same updates.
* Check whether `replay_check.py`'s per-update checks cover this. If not, add a hold count to its comparison.

## Task 5: Arcade settings parity (old Task 2)

* Compare PS2 Arcade defaults with the original arcade's factory EEPROM defaults (MAME, fresh NVRAM):
  * lives;
  * bombs;
  * extend scores;
  * difficulty;
  * the rest of the test menu.
* Do the same for Noir against `ibarablk`.
* Deliverables:
  * a table of every setting (arcade default, PS2 default, where each is stored);
  * a fix behind ARCADE MODE for any mismatch.

## Task 6: Stage 5 boss contacts (from your boss-parity handoff)

Your [boss audit](../research/boss_parity/README.md) settled two of the three timing items:

* the Stage 6 rose form is inside the arcade's range (keep the tuning);
* the type-69 midboss's rank call is Arrange-only, and `harder(0x800)` belongs to type 79.

Still open: Stage 5's second form. Take the matching PCSX2 contact trace and find which parts intercept the shot
before it reaches the core (the 76 updates with no core contact).

## Done from your boss-parity handoff (K94, replay format 15)

* **Noir popups.** Boss-clear rose popups are drawn in Noir: group 20's call of the renderer 0x001D3D60, through
  `bl_roses_popup_gate` at 0x0012E374. Arrange is unchanged.
* **Mixed merges.** Every Noir rose records its components. A boss-clear rose merging with an ordinary one sums
  both, and the merged rose scores as a boss-clear rose. Two ordinary roses sum their components and keep the
  retail scoring. Format 11–14 playback keeps the old fallback.
* **PCSX2 check.** Test-only forced clears (`ROSE_POPUP_TEST`) showed the yellow ×32 popups and the
  ordinary-merge sums.

Still needed:

* **A live mixed merge.** No mixed merge has been seen live yet, nor its pickup score (expected 2,620 for
  128/0 + 112/22). A PCSX2 run with PINE writes, like your fixture, would settle it.
* **Two players** with a mixed rose.

## Task 7: tidy

`codex/noir-boss-roses`, `codex/boss-clear-rose-tests` and similar branches still hold research files that never reached mainline. Either:

* merge what is still useful into `research/`, or
* list them in your handoff as abandoned.

## Claude's files (please leave them alone; send diffs instead)

* RNG lockstep:
  * `ps2/hooks/rng_arcade.c`;
  * `research/phase49/arcade_rng_tap.lua`;
  * the update 707 emitter investigation.
* The slowdown model and data:
  * `research/phase51/`;
  * `ps2/hooks/arcade_slowdown.c`;
  * `ps2/hooks/arcade_cost_model.h`;
  * `ps2/hooks/arcade_upload_runs.h`.

`tools/arcade_sync.lua` is shared. Add options freely. These must not change behaviour when they are off:

* `INVINCIBLE`
* `INJECT`
* `LOADER_GATES`
* `MATCH_RESIDENCY`
* `RANK_TRACE`
* `TYPE13_LANE_TRACE`

## Reproduce

* **MAME.** Master `50a26b44` with `research/phase51/mame_cv1k_probe.patch`, built as in
  [MAME_REFERENCE.md](MAME_REFERENCE.md).
  * Use `-drc` (the recompiler) for anything timed. `-nodrc` changes the game's timing.
  * Under DRC, R14 is stale in Lua taps.
* **RNG write tap.** `research/phase49/arcade_rng_tap.lua`. Tap 0x0C1F6178–0x0C1F617F (the end must be 8-byte
  aligned).
* **Replays.**
  * `python3 tools/replay_inputs.py CARD out/` exports a card's replays.
  * `tools/replay_check.py CARD ISO` plays them in PCSX2 and checks every checkpoint.
* **The gameplay tick 0x0C21F880** restarts outside gameplay, so key long runs by update count.

## When you hand back

* A handoff in `docs/` with what changed, the evidence and the open items.
* `TEST_MATRIX.csv` rows for anything that needs a hardware or PCSX2 pass.
* Both patches regenerated if the hook image changed.
