# Arcade Stage 2 opening at update 475

Tested K99 (`c323b6695577a7038ce57dccd3a9c9d9a28de767`) in PCSX2 2.8.2 with the two Arcade Normal recordings from the supplied card. The diagnostic keeps the recorded format-15 behavior through Stage 1, then selects K99's Arcade RNG rules at Stage 2 entry. The MAME fixture starts Stage 2 with the recorded entry state and aligns the opening FF06 scroll command. Update numbers are zero-based samples from stage entry.

## Two causes of the gap

The first three background events have identical timing and coordinates in both versions. They create opcode-21, type-31 effects. The PS2 calls the same secondary event interpreter twice around a simulation update. The normal loop at `0x0012E64C` consumes the first record on P1 native tick 12806. The early loader pass at `0x0013C0A4` consumes the second record on tick 12807 before the effects update. The sampled effect pool has slots 0 and 1 active at relative sample 475. On the arcade, dispatcher `0x0C060F22` consumes one eligible record per layer per pass, so its first three effects appear on consecutive samples. The PS2 draw site is `0x00121464`; MAME's corresponding site is `0x0C0AD072`. Instrumenting the PS2 interpreter callers reproduced the baseline gameplay and RNG exports byte for byte.

Freezing just the second PS2 effect's RNG advance moved P1's sample-476 seed from `ADFC9C13` to the stock MAME value `F821AB02`. The PS2 still spawned the first enemy at 476. Conversely, batching MAME's opening background events reproduced the PS2 seed sequence through sample 483 on P1 and 482 on P2, while the first enemy was still 15 updates late.

The type-38 record is eligible while Arcade waits for texture readiness. The live Arcade factory is `0x0C0A3470`, selected by secondary event table entries at `0x0C163488` and `0x0C16348C`. Its call at `0x0C0A3494` checks texture readiness before pool allocation. The older Phase 12 mapping to `0x0C0A37A0` is incorrect for this event. The PS2 factory `0x00194E70` already reports the texture ready through call site `0x00194E9C`. Forcing the MAME check ready moves the first type-38 enemy forward 15 updates on each route.

| First type-38 sample | P1 recording | P2 recording |
| --- | ---: | ---: |
| PCSX2 | 476 | 475 |
| MAME, loader aligned | 493 | 492 |
| MAME, batch opening events | 491 | 490 |
| MAME, force texture ready | 478 | 477 |
| MAME, both | 476 | 475 |

The combined changes explain all 17 updates on both recordings. Seed and rank match at first spawn. With two batched passes, the second and third enemies are visible one sample apart in MAME, while on PS2 both are already present at the next sample. Both versions have three enemies one sample later. With the batching probe active for one extra update (`EXTEND_BATCH=1`), enemy count and type sum match through sample 534 on P1 and 533 on P2. The next five-enemy group appears at PS2/MAME samples 557/535 on P1 and 555/534 on P2. The seeds match on every sample from 0 through 599 on both recordings in this configuration. The earlier P1 Y position differs by one pixel at 248, and each route has a one-sample rank discrepancy at the opening queue release. These tests isolate the opening schedule and do not measure native CV1000 slowdown.

## Reproduce

The [K104 handoff](../HANDOFF_TO_CLAUDE_2026-12-03_EVEN_STAGES.md) includes the newer Phase 53 fixture and capture instructions. The caller trace described here used K99 with the earlier Phase 53 fixture and the [incremental PS2 probe](stage2-ps2-probe.patch), built with `--sync-stage 2 --rng-tick 12802` for P1. The caller capture at EE `0x01AC0000` is a 32-bit row count followed by six little-endian 32-bit words per row. They are replay-relative counter, native gameplay tick, return address, layer-0 cursor, layer-0 scroll in 16.16 fixed point, and main stage cursor. Subtract eight from the return address for the JAL site. To reproduce the PS2 freeze control, write native tick 12807 to EE `0x01A92000` before P1 reaches Stage 2. EE `0x01A92004` should count one intervention. The replay-relative counter advances between passes on the same tick.

From a Phase 53 checkout, run the [MAME probe](stage2-event-probe.lua) with the fixture's exported stage state and inputs. Use `0` or `1` for each intervention to repeat the four runs and use fresh cfg and NVRAM directories each time. The script checks the original words before writing them and restores each change after the opening. To match the second and third spawns as well, repeat the combined run with `EXTEND_BATCH=1`.

```sh
START_STAGE=2 STAGE_STATE=RUN/stage.state REPLAY=RUN/inputs.txt OUT=RUN/arc.txt \
  MATCH_STAGE_LOADER=1 MAXUPD=600 BATCH_EFFECTS=1 BYPASS_TEXTURE=1 \
  MAME ibara -rompath ROMS -nodrc -video none -sound none -nothrottle \
  -skip_gameinfo -noreadconfig -nonvram_save -cfg_directory RUN/cfg \
  -nvram_directory RUN/nvram -autoboot_delay 0 -autoboot_script /path/to/stage2-event-probe.lua

python3 research/phase53/compare_stage.py RUN/ps2.txt RUN/arc.txt
```

P1's four-condition run used MAME 0.276 with the SH-3 interpreter. P2's run used pinned MAME `50a26b443865e03d4fd4f6c0291586fc3918b541` with the project's CV1000 probe patch and the SH-3 interpreter. Both extended-batch comparisons also used the pinned interpreter. The binary edits are diagnostic. A PS2 change would need to account for the extra secondary-layer dispatch and the per-enemy texture gate while preserving the main stage script and replay compatibility.
