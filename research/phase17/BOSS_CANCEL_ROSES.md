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

The assisted run logged 954 constructions through the Stage 6 midboss. The counts below describe that route. Shots and kill timing change the live pool even at a fixed rank. This first trace covered slots 0–128. The Stage 5 core reached that boundary, so its 129 is a lower bound. The current harness covers the 256 slots validated in the arcade allocator at `0x0C07C010`. Run the full-pool capture through the final Stage 6 boss next.

| Stage | Trigger | Roses, in trigger order |
| --- | --- | --- |
| 1 | Tank midbosses, type 11 | 12, 6, 0, 0 |
| 1 | Boss core, type 5 | 24 |
| 2 | Midboss cores, types 34 and 33 | 24, 18, 15 |
| 2 | Boss parts and core, type 45 | 75, 55, 73, 86 |
| 3 | Midboss parts, type 48 | 78, 0, 0, 0 |
| 3 | Boss part and core, type 51 | 6, 27 |
| 4 | Midboss and boss, types 41 and 42 | 75, 42 |
| 5 | Type 65 cancels | 70, ≥129, 75 |
| 6 | Midboss, type 69 | 64 |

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

## PS2 probe and follow-up

The current PS2 boss-clear path passes selector 0 to the native erase helper at `0x00121FC0`. A local K84 test changed only that argument to 1, which resolves the same linked bullet and calls the type-7 item constructor `0x001306D0` before erasing. In PCSX2 2.8.2, arming `bc_left` for one frame against ten live Stage 1 roots produced ten subtype-0 roses and ten harmless type-5 erase records. The score stayed at 2,020 through the clear. This test uses a native bullet wave and a forced clear, with actual boss-trigger parity still open.

A follow-up that repositioned one rose over P1 produced no pickup in the observed window. The PS2’s 0x58-byte item record has a different layout. The Noir pickup handler takes the Black Label rank branch but retains Arcade scoring. Establish the correct per-item score and popup delay before changing the production clear. Include repeated clears, linked bullets, and a full pool in the PCSX2 validation. Pair actual boss kills across both emulators to compare successful drops against the eligible roots. Check replay compatibility with Claude before shipping, since new pickups change a run’s score and rank after boss clears.
