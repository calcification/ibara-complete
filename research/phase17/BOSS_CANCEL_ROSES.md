# Black Label boss-clear roses

This follow-up starts from K84 and the earlier [erase animation work](BOSS_CANCEL_FEEDBACK.md). The user's original PS2 Noir replay retest passed.

## What the arcade measures

- Bosses and midbosses start the shared clear through the counter at `0x0C2B07FC`. Each pass through `0x0C0BC310` scans bullet slots from 255 down to 0 and tests the hit flag `0x10000000`. A segment (`0x4000`) follows its parent index at `+0x4C`, validating the parent's type and generation at `+0x4E`. The pass tries to construct one rose at the resolved root's coordinates before erasing it. Segments that point to the same root share one rose because the first successful clear erases the root. A full item pool can prevent a construction.
- The shared constructor at `0x0C07CD80` receives type 7. It initializes subtype 0, the smallest rose tier. The rank adjustment on pickup reads subtype separately at `+0x08`, so changing the delay should preserve the small rose's rank effect.
- Item `+0x5C` is a delay before the score popup appears. Its countdown in `0x0C07BA40` decrements per item update and draws the popup when it reaches zero. The initial value is `1 + clear_ordinal // ((previous_bullet_count // 16) | 1)`, where `clear_ordinal` starts at one each pass and counts each hit-flagged slot encountered in scan order. `0x0C0BBD90` copies its preceding total occupied bullet-slot count into `0x0C2974C6`. That total can include records such as erase animations.
- The constructor stores the rank-derived score component at `+0x54` and the largest active player’s XTC quarter counter divided by eight at `+0x58`. On pickup, the arcade awards ten times the sum of those values and uses subtype separately for rank. Rose merges can increase the subtype after construction. The clear itself leaves the score untouched, as in the earlier eight-bullet trace.

## MAME results

Two fresh runs of the initial ten Stage 1 trials produced byte-identical CSVs. The expanded harness passed those ten and a 200-root trial that exercised slots past the original trace limit. Isolated roots produced one rose each, and an empty clear produced zero. All 291 new roses in the expanded controlled trials had subtype 0. With the segment visited before its root, a valid link made one rose at the root and consumed ordinal 1. A stale generation made no rose at the segment and the root produced one at ordinal 2.

| Prior occupied slots | Seeded roots | Roses | First to last popup delays |
| ---: | ---: | ---: | ---: |
| 0 | 1 | 1 | 2 |
| 0 | 4 | 4 | 2–5 |
| 0 | 16 | 16 | 2–17 |
| 32 | 4 | 4 | 1–2 |
| 64 | 16 | 16 | 1–4 |
| 127 | 16 | 16 | 1–3 |
| 256 | 32 | 32 | 1–2 |
| 256 | 200 | 200 | 1–12 |

The full 256-slot capture logged 1,346 successful constructions through the Stage 6 final clear. The counts describe the assisted route. Shots and kill timing change the live pool even at a fixed rank. The Stage 5 core produced 232 roses, resolving the earlier 129-drop lower bound.

| Stage | Trigger | Roses, in trigger order |
| --- | --- | --- |
| 1 | Tank midbosses, type 11 | 12, 6, 0, 0 |
| 1 | Boss core, type 5 | 24 |
| 2 | Midboss cores, types 34 and 33 | 24, 18, 15 |
| 2 | Boss parts and core, type 45 | 75, 55, 73, 86 |
| 3 | Midboss parts, type 48 | 78, 0, 0, 0 |
| 3 | Boss part and core, type 51 | 6, 27 |
| 4 | Midboss and boss, types 41 and 42 | 75, 42 |
| 5 | Type 65 cancels | 70, 232, 75 |
| 6 | Midboss, type 69 | 64 |
| 6 | Boss core and rose-form clear, type 74 | 227, 62 |

The dense Stage 5 core clear used 232 consecutive ordinals with 239 occupied slots on the previous bullet pass. The count comes from the constructor's allocations. It includes roses that merge or get picked up in later updates.

## Reproduce

Use MAME 0.276 with the verified `ibarablk` parent set, fresh config and NVRAM directories, and `-nodrc` for the instruction-address write tap. Run from the repository root.

```sh
out="$(mktemp -d)"
mkdir -p "$out/cfg" "$out/nvram"
OUT="$out/cancels.log" ROSES_OUT="$out/roses.csv" END=90000 \
  mame ibarablk -rompath /path/to/roms -cfg_directory "$out/cfg" \
  -nvram_directory "$out/nvram" -noreadconfig -nonvram_save \
  -video none -sound none -nothrottle -nodrc -autoboot_delay 0 \
  -autoboot_script tools/stage_compare/bl_boss_roses.lua
```

The assisted route keeps P1 invincible with shot held and fixes starting rank for each update. The rose CSV logs successful constructions at the constructor's allocation write, before a player can collect the item. Its saved SH-3 return address filters out bomb roses and unrelated item spawns. The trigger log retains the existing frame labels and part IDs. Run again with fresh directories and set `TRIALS_OUT="$out/trials.csv"` to test scripted counts and previous occupancies in Stage 1. The controlled cases clear the local pools between trials and seed isolated copies of a live normal bullet at fixed positions.

## PS2 probe

The native PS2 erase helper at `0x00121FC0` takes selector 1 to resolve a linked bullet and construct a type-7 item before erasing. The probe uses that path and leaves the original erase animation in place. It tracks arcade rank units, XTC units, and the popup countdown per item. The retail merge operation selects the survivor and raises its level. The probe sums the two arcade score components into that survivor and preserves its countdown, matching the stores in arcade `0x0C07D400`.

Build against a clean Japanese ISO with the cross toolchain on PATH. The generated disc and symbols are local test artifacts.

```sh
python3 research/phase17/build_boss_rose_probe.py "Ibara (Japan).iso" rose-probe.iso --symbols rose-probe.json
```

In PCSX2, enter Noir and pause on a live Stage 1 wave. Use the JSON symbol addresses with PINE. Set `bc_left` to 1 for a single clear, or let a real boss trigger the existing cancel. At `boss_rose_probe`, the eight 32-bit words are the P1 pickup request, spawn count, popup count, pickup count, last popup value, last pickup award, merge request, and tracked merge count. Write a one-based live slot to the pickup or merge request and step forward one game update. The requests enter the native item dispatch and merge functions. Check the native popup pool at `0x005006F0` (256 slots × 24 bytes, value at +20). The P1 XTC quarter counter is at the `xtc` symbol +8, and the lifetime is at +12 (16-bit).

PCSX2 2.8.2 verified ten live roots creating ten small roses and no immediate score. With stored rank `0xD00000` and 20 displayed XTC, all ten native popup records contained 48 and appeared on updates 2 through 11 after the clear. A single rose awarded 580 and eased stored rank by `0x80000`. Two identical roses merged through the retail collision helper into a level-1 rose, awarded 1,160, and eased stored rank by `0xC0000` after resetting rank below the native cap. Both pickups went through the native type dispatcher.

A second PCSX2 run entered Stage 1 using the native Noir Practice BOSS option. Setting the live core’s HP from 168 to zero activated the normal boss-clear hook. It cleared the wave of 40 live roots into 40 roses on the next update.

The offline suite gave the same results as clean `cf4eb12` with the local compiler. Of 69 tests, 66 passed, two prebuilt-compiler identity checks skipped, and the existing XTC PNACH snapshot test failed.

## Release work

The probe is opt-in at build time. Before release, verify on-screen popup rendering, mixed merges between boss and ordinary roses, and normal damage and pickup paths through each boss kill. The probe lets mixed merges fall back to the current PS2 scoring path. Decide how the new drops are recorded for replay compatibility before enabling them in a release, since the drops change score and rank after boss clears.

## Mainline (K86)

The probe's rules are now production code in `ps2/hooks/bl_boss_roses.c`, without the PINE request fields. The probe
source and its builder stay on `codex/noir-boss-roses` (`ccb3bb0`). `bl_enemy.c` clears with selector 1 whenever
roses are on, which is always outside replay playback; replays recorded before format 11 play with the old
roseless clear (`rpl_boss_roses`, research/phase47/LOADER_GATES.md). The four patches are static and pass through for
every item a boss clear did not make.

PCSX2 2.8.2, Noir from Stage 1 with shot held (`LIVES_TEST` with `LIVES_TEST_STAGE1`): the run's boss and midboss
clears made 54 roses through the Stage 1 boss and the player collected 16 of them (`bl_roses_stat`).
