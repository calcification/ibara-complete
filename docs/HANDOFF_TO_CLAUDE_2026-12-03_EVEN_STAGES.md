# Arcade parity after Claude's K104 handoff

The [later-stage fixture](arcade-parity-k104/phase53-k104.patch) applies to Claude's branch at `6cbca8813bdf74fd5e85184bf2e3000ae2718f07` (K104, replay format 24). Apply with `git apply phase53-k104.patch` and follow `research/phase53/README.md`. It is a source-only diagnostic. It keeps the recorded format-15 rules up to each requested stage, then activates format 24 in RAM. On both Stage 2 routes all 15 pre-entry checkpoints matched. On the Stage 4 route all 66 pre-entry checkpoints matched. The newer RNG rules first differ from the original Stage 2 recording at the next sampled seed checkpoint at route update 9217 on both routes. Treat comparisons after that checkpoint as diagnostic playback.

Claude's subsequent cover-grid change fixes a Stage 2 freeze on a longer replay. The measurements here used the K104 commit above. [Follow-up commit](https://github.com/calcification/ibara-complete/commit/3bab2daf2eef72bf7321583e4258c12fd03f3fc0)

## Stage 2

The [update-475 investigation](arcade-parity-k104/stage2-update475.md) still holds on the new build. The first three enemies line up when MAME batches the opening background events and treats the first type-38 textures as ready. The next two disagreements also come from texture gates, with the PS2 waiting longer in both cases.

| Stage-relative sample | P1 | P2 |
| --- | ---: | ---: |
| First RNG mismatch in the loader-aligned baseline | 476 | 475 |
| First type-38 visible in PCSX2 / MAME baseline | 476 / 493 | 475 / 492 |
| First type-76 group visible in PCSX2 / MAME after only the opening type-38 controls | 557 / 535 | 555 / 534 |
| First type-6 visible after applying all recorded gate controls | 622 | 621 |
| First RNG mismatch with all controls | 650 | 622 |
| First score mismatch with all controls | 672 | 683 |

The main script's FF00 produces five type-76 enemies. Arcade handler `0x0C0614D0` calls factory `0x0C09F820` and tests texture readiness at `0x0C09F836`. The PS2 checks at `0x00163370` inside `0x00163350`. The clock advances equally on both platforms while the PS2 retries. P1's recorded checks fail at updates 534–555 and pass at 556. P2's fail at 533–553 and pass at 554. The `MATCH_WAVE_GATES` control holds the MAME FF00 record until the recorded ready answer. The wave then lines up on both routes.

The following type-6 factory consumes its script record even when the texture check fails. P1 fails at 599 and 610, then succeeds at 621. P2 fails at 598 and 609, then succeeds at 620. For those two failed attempts, the `MATCH_TYPE6` control forces the arcade texture result at `0x0C07A682` to false and preserves the script and retry cadence. With all controls, enemy counts and type sums match up to sample 671 on P1 and 682 on P2. P1's first bullet difference is at sample 650 (PS2 one, MAME zero), coinciding with its first remaining RNG mismatch. At P2's sample 622, PCSX2 advances RNG four times from the shared preceding seed while MAME advances three. The extra draw is the first one on native tick 9287, at PS2 `0x00136E48` in a helper that randomly selects a player target and then checks the selected player's flags. The traced enemy is in slot 8 (`0x0045ADE0`), where the first type-6 enemy appeared one sample earlier. The other three draws come from the same opening background effects on both platforms. To reproduce, build with `--rng-tick 9282` for P2 and run the Phase 49 MAME RNG tap with the Stage 2 probe as its final fixture, collecting arcade ticks 617–629. Adding the PCSX2 draw capture preserved the first 650 gameplay rows byte for byte.

## Stage 4

The format-24 test reproduced the first RNG mismatch at sample 1 and the first five-enemy wave at 116 in PCSX2 versus 130 in MAME. The first seed change on PS2 is 14 RNG steps relative to the shared entry seed. The two PS2 callers `0x00138794` and `0x001388C0` belong to the same type-7 player-shot handler at `0x001385D0`. The normal shot update at `0x00138CD0` walks 0x34-byte player-shot records at `0x0044C9C0`, dispatching by the kind at record offset 4 through the table at `0x00213090`. These draws start before the stage change. A stage-entry fixture that copies or reconstructs those live shots would let us compare their arcade counterpart and find the next divergence. The Stage 4 wave timing remains a separate open question.

## Verification

PCSX2 2.8.2, with local MIPS Linux GCC 12.2 trace builds. Pinned MAME master `50a26b443865e03d4fd4f6c0291586fc3918b541` ran both Stage 2 controls with `-nodrc` and the native Stage 4 comparison with `-drc`. With later-stage options disabled, the first 151 Stage 1 trace rows matched the unmodified K104 Lua output byte for byte. Repo unit discovery ran 76 tests with 17 skips. Production hooks, replay format, and patcher artifacts require no update for this diagnostic. The supplied card reaches Stage 5.
