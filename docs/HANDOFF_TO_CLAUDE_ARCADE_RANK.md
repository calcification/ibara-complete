# Original Ibara rank for the global RANK option

The source-only probe is [build_arcade_rank_probe.py](../research/phase49/build_arcade_rank_probe.py).
It applies five verified retail word changes to a local test ISO and traces the resulting gameplay.
Use Arcade → Normal for this probe. The release menu, saves, replays and patcher can be integrated
on the global-options branch.

## Rules shared by the arcade and PS2

Both store inverse rank. Lower means harder. The original arcade word is `0x0C27DFF8` and the
PS2 word is `0x00338EB4`.

| Quantity | Original arcade | Retail PS2 | Result |
| --- | --- | --- | --- |
| Initial rank and easier clamp by difficulty setting | `0x0C161AE0` | `0x00205F70` | Same eight values from `0xF80000` to `0xC00000`, step `0x80000`; default `0xD00000` |
| Second difficulty table | `0x0C161B00` | `0x00205F90` | Same eight values `800000,600000,400000,200000,100000,80000,40000,0` (hex) |
| Time step table | `0x0C161B20` | `0x00205FB0` | Same eight values 4 to 32 by 4, with a native `rand(2)` addition during initialization |
| Harder event | `0x0C060350` | `0x00129DF0` | Original and PS2 Arcade subtract only if current rank is greater than the amount. PS2 also checks the loader flag |
| Easier event | `0x0C060D60` | `0x00129DC0` | Both clamp to the difficulty's easier ceiling. PS2 also checks the loader flag |
| Life-loss rank relief table | `0x0C16D400` | `0x00213070` | Same values `400000,200000,100000,80000,40000,20000,200000,200000` (hex); keep the PS2 table |
| Script's rank reduction | `0x0C0615D0` | `0x00115490` | Both multiply rank, ceiling and the second difficulty value by 3/5, truncating |
| Enemy HP scaling | `0x0C0A1530` | `0x00126C10` | Base HP plus `(base * ((0x01000000 - rank) >> 16)) >> 7` in Arcade |

The time-creep caller on SH-3 is `0x0C05A980`, which passes the step at `0x0C393068` to the
harder routine. In MAME 0.276, default Normal native idle loses exactly 16 stored units per
gameplay update across the first 400 Stage 1 updates. Firing adds 20 on regular fire events and
36 on the first measured press, on top of the 16-unit step. The PS2 port also has
per-shot rank calls. Keep those calls and all existing per-event amounts for the first integration.
The observed default arcade step is 16, whereas the PS2's unseeded initialization has produced
both 16 and 17. Preserve the init RNG draw even if the Arcade rank branch fixes its result to
the observed base step. The RNG option and the rank option can then be tested independently.

## What the prototype validated

The prototype removes the loader condition from the time-creep path, both event helpers and
the initializer's rank offset. It uses the existing difficulty step table while leaving
`rand(2)` in the call sequence. It does not touch script, pad, slowdown or RNG hooks.

On PCSX2 2.8.2 the prototype's rank decreased by 16 even while FF27 held the stage script
and the PS2 was still advancing gameplay updates. With the Phase 49 opening and residency
barriers and a single injected starting rank, MAME 0.276 and PCSX2 agreed on **every rank sample
from update 0 through 746**, including the shot costs. There were no per-update rank writes on
the MAME side. At 747 the PS2 had an extra `0x1000` event while both engines applied `0x24`
for that update's creep and fire event. Score and enemy trajectories were already different.
Keep that event open until comparable pickups and life-loss paths are lined up.

A second 850-update route idled, fired for 80 updates, released shot and used a bomb.
The two rank traces matched at **all 850 updates**. That includes `0x34` at the first shot
press, `0x24` at follow-up fire events and `0x5010` at the bomb event, all including
the 16-unit time step. This validates the PS2's existing rank costs for those inputs.
The sampled bomb event does not distinguish every bomb subtype or the held-bomb path.

The same experiment deliberately left the initial Stage 1 rank difference visible on a
native-start control. The held-shot PS2 prototype entered Stage 1 at `0xCFD7B4`; native
MAME with its own opening entered at `0xCFE980`, a gap of `0x11CC`. Their stage ticks at
entry were 566 and 320. They share the start table, but opening length and shot history can
charge different amounts before the replay starts. Account for the opening separately from
the in-stage step. The idle test isolates the time difference. The PS2 entered at
`0xCFDCA0` and native arcade at `0xCFEC00`, exactly `246 × 16 = 0xF60` units apart.
A fixed correction of `0x11CC` would only reproduce the held-shot sample.

## Stage 1 entry normalization

The opening trace starts from `0xD00000` at game initialization and follows every admitted
update. The original arcade enters Stage 1 on gameplay tick **320** and this PS2 Arcade
Normal path enters on **566**. The two rank trajectories agree through tick 320 on the
tested routes when shot is sampled on the same update. The PS2 loader flag clears during
the opening at tick 161 in the idle trace, then starts a separate load at Stage 1 entry.
Using only the live loader flag to choose the rank cutoff would miss that distinction.

The probe's `--normalize-opening` flag takes the complete rank value at PS2 scene 1,
tick 320, after that update's creep and prior fire events are reflected in the sample.
It applies the captured value at the first scene 2 update, before `rpl_update()` records
the start state. For playback, the recorded start state takes precedence when the
replay restores it. The correction keeps the PS2 opening scripts, pads, fire state and
projectiles on their original paths.

| Opening input | PS2 rank at tick 320 | Native MAME Stage 1 rank | Normalized PS2 Stage 1 rank |
| --- | ---: | ---: | ---: |
| Idle | `0xCFEC00` | `0xCFEC00` | `0xCFEC00` |
| Hold shot from start | `0xCFE980` | `0xCFE980` | `0xCFE980` |
| First shot charged on tick 281 | `0xCFEB8C` | `0xCFEB8C` | `0xCFEB8C` |

In the held-shot route the first 32 volleys each cost 20 rank units. The unnormalized
PS2 entry had another 31 volleys and 246 increments of normal time creep. Capturing
rank at the common cutoff therefore preserves the early shot costs and accounts for
the extra time and volleys together. The late-shot case checks sensitivity to the input
boundary. Scheduling MAME's first charge one update earlier produces an extra 20-unit
volley at tick 320. Compare the observed shot charge update when the two emulators
sample host input at different times.

A fourth PCSX2 run started shooting only after tick 525. It entered with the same
`0xCFEC00` as the native idle route, while its shot state still indicated held fire.

In the release implementation, enable this only for **RANK = ARCADE** on the
verified base Arcade Normal opening. Clear the saved value on a new game, reset or
menu exit, and consume it once at Stage 1 entry. Skip it if the game takes a path
without a matching opening checkpoint. Test the other Game Start variants and restart
paths before extending the rule to them. After transfer, normal in-stage rank accounting
continues on subsequent admitted updates. Absolute entry rank agreement still leaves
input phase, loading and later combat as separate slowdown comparison work.

## Wiring the global choice

* In base Arcade, keep the current path for **PS2**. For **ARCADE**, use the five preimages
  in the builder as the reference for a mode-aware implementation. Gate the behavior on
  the active gameplay mode as well as the saved option. This probe measures original
  Ibara. Noir already has Black Label–specific rank rules with no time creep or shot cost.
  Arrange has no arcade counterpart. Keep their existing rules until their selector
  semantics are decided.
* Apply time creep once per accepted gameplay update. The retail site `0x0012E478`
  precedes the replay update gate at `0x0012E5CC`. The static probe is suitable for measuring
  a live recording. For integration, suppress the retail decrement in Arcade-rank mode
  and apply the same decrement after update admission and before recording the rank sample.
  Pauses and draw-only iterations should leave rank alone.
* Capture the mode in the replay format alongside RNG and slowdown. The stream already
  records the start-rank block and per-update rank deltas. Reapply the recorded rank choice
  before starting or restarting playback so in-update events run under the same rules.
  Older replays should select their existing PS2 path. Keep the user's global setting
  separate from the active replay's choice and restore it on exit.
* First acceptance check for the combined build is a cold Arcade Normal trace with
  **RNG = ARCADE**, **RANK = ARCADE**, and slowdown held constant. Verify one 16-unit
  decrement per admitted update, including during disc loading if the game updates.
  Compare held and tapped shot, full and fragment bombs, pickups, then life loss and continue.
  Verify the startup rank on the native arcade control before using its absolute rank for
  slowdown comparisons. A separate repeat on the pinned CV1000 MAME build should confirm
  the rank clock around real held refreshes.

## Reproduce

Build locally with the same cross toolchain as the Phase 49 test disc:

```sh
python3 research/phase49/build_arcade_rank_probe.py 'Ibara (Japan).iso' --output rank-probe.iso
python3 tools/arcade_trace_ps2.py arcade.p2s local-trace
```

Finalize the Arcade recording before taking the PCSX2 state. Follow the
[Phase 49 MAME procedure](../research/phase49/README.md#reproduce-the-loading-diagnostic),
enabling both loader barriers. Leave `RANK_TRACE` unset to test the rule, so the only
MAME rank injection occurs at update zero.

For the entry check, repeat the local PS2 build with `--normalize-opening` and export
with `python3 tools/arcade_trace_ps2.py arcade.p2s local-trace --opening`. Run original
Ibara in MAME with the same fresh cfg and nvram options, using
`-autoboot_script research/phase49/arcade_opening.lua` and `OUT=local-arcade-opening.txt`.
Leave `SHOT_AT` unset for idle, set it to 1 for held shot, or use 280 for the
matched late-shot case. Compare field 3 (inverse rank) through arcade tick 320, then
compare that final value with the PS2's first scene 2 row.
