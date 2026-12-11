# Enemy bullets and enemy / boss behaviour: Black Label vs arcade Ibara vs PS2 (Noir)

Static reading only. Sources: BL recompiled C (`gen/ibarablk_drc`), arcade (`gen/ibara_drc`), Arrange patch
(`gen/ibaraarr*`), the retail PS2 executable `SLPM_663.01` (extracted from the ISO and disassembled with
`mips-linux-gnu-objdump`), Phase 11/12 pairing CSVs, earlier phases' READMEs.

Confidence tags: **[read]** = I followed the code path; **[inferred]**; **[unknown]**.

**Limit on data tables.** BL's program is stored compressed in U4 (entropy about 7.5 bits/byte; no code
pattern from the drc occurs in U4 or in U2 with the spare bytes removed). So BL **data** tables (bullet graphics
0C1F7E08, design→type 0C1EADE0, enemy type table 0C1DD6DC, rank pattern tables) cannot be read statically. Code
literals can. Getting the tables needs a MAME RAM dump (`research/phase25/bl_dump_ram.lua` already writes one;
I did not run MAME). The PS2 tables can be read from the executable and are quoted where useful.

**Noir baseline.** Noir is **PS2 Arcade plus KURO word patches** (`ps2/hooks/kuro.c`, `scripts/build_ee_hooks.py`
`bl_mode` / `BL_SYM_PATCHES`). It is not the Arrange engine. Several BL rules are ported by forcing the Arrange
branch of a PS2 routine (`lw v1,$gp-28076` → `li v1,1`). So the gap that matters is "BL vs PS2 Arcade code path".

---

## 1. Enemy bullet record (BL 0C297B40, 256 × 0x54) [read: emitter 0C0BA970 and update 0C0BA0E0 writes]

| Off | Meaning (BL) | Same in arcade (0C27E0FC)? |
|---|---|---|
| +0x00 | flags: 0xD1000000 at spawn; 0x10000000 live; 0x4000 = chained (linked list via +0x4C) | yes |
| +0x04 | bullet graphics family ("type": 0,1,2,4,6,11,12,13,14 in logs). Either fixed per emitter or `table[design+1]` | yes |
| +0x08 | state, 0..0x1B. Spawn = 7 + rand(4) (spawn-flash phase), then the update's switch | yes |
| +0x0C | colour argument 0..6 (caller's r4; >6 → rand(7)) | yes |
| +0x14..+0x24 | sprite / animation pointers from the per-family table (BL 0C1F7E08, 8 bytes per family; arcade 0C1E6ABC) | layout yes, **contents unknown** |
| +0x28/+0x2C | x, y (16.16) | yes |
| +0x30/+0x34 | vx, vy = speed × cos/sin(angle) (0C069B20 / 0C069AF0) | yes |
| +0x3C / +0x40 | 0x0207C0C0 (draw attribute) / 0x808080 (colour modulate) | yes, same constants |
| +0x44 | angle (512 = full circle) | yes |
| +0x48 | speed | yes |
| +0x4C | next bullet in a chain | yes |
| +0x4E | copy of 0C2380C4 at spawn | yes |
| +0x50 | byte counter (state-3 case: after 3 ticks calls 0C0B9E20) | yes |
| +0x51 | **arcade only in use**: trail-particle counter (§3). BL never reads it | **BL removed** |

The pool walker 0C0BBD90 (arcade 0C0A9A40) is the same, except that BL stores the previous frame's **live-bullet
count** at 0C2974C6 [read]. Its only reader is the rose / item constructor 0C07CD80, which sets each new rose's +0x5C
from `rand(count/16 | 1)` [read]. This belongs to the item research: rose float phase depends on bullet density.

## 2. Bullet emitters (the spawn routines) [read]

Twelve emitters, all same shape: arguments r4 colour, r5 x, r6 y, r7 base angle, then speed and a pattern pointer
on the stack. The pattern is `{count, angle offset 1..count}`. Slots are found by 0C0717A0, and a sound is played per
call from table 0C1F7ED8[colour].

| BL | arcade | PS2 Arrange wrapper | BL call sites | reads design byte |
|---|---|---|---:|---|
| 0C0BA480 | 0C0A81B0 | arr_spawn_81b0 (44 sites) | 50 | no (fixed family) |
| 0C0BA610 | 0C0A8340 | arr_spawn_8340 | 3 | yes |
| 0C0BA7F0 | 0C0A8510 | arr_spawn_8510 | 19 | no |
| 0C0BA970 | 0C0A8690 | arr_spawn_8690 | 37 | yes (the type-14 emitter; PS2 0x00123950) |
| 0C0BAB50 | 0C0A8850 | arr_spawn_8850 | 3 | no |
| 0C0BAD60 | 0C0A8A50 | arr_spawn_8a50 | 21 | no |
| 0C0BAF60 | 0C0A8C30 | arr_spawn_8c30 | via table | yes |
| 0C0BB1A0 | 0C0A8E70 | arr_spawn_8e70 | 18 | no |
| 0C0BB3A0 | 0C0A9060 | arr_spawn_9060 | 3 | yes |
| 0C0BB5F0 | 0C0A92B0 | arr_spawn_92b0 | 2 | no |
| 0C0BB7B0 | 0C0A9460 | arr_spawn_9460 | 5 | no |

**BL changes, common to all eleven listed emitters:**
1. **Cancel gate.** On entry: if the boss-cancel counter 0C2B07FC ≠ 0 → return 0 and spawn nothing. The arcade has
   no gate. [read] Noir: done (format 1012). The PS2's twelve emitters (0x001221A0 .. 0x001245D0) jump at their own
   refusal gate to `noir_fire_gate_N` (bl_enemy.c), which also refuses while `bc_left` > 0. Run 1 update 2615: a
   stage-1 type-11 tank's death; BL fired nothing, the PS2 fired one bullet. [measured]
   Timing: BL's part handler finds its HP 0 on its next update and sets the counter there, so the cancel-all runs a
   frame after the kill. Noir arms `bc_left` a frame after it sees the kill (`bc_arm`, format 1013), and the
   emitters also refuse in that frame. Run 1 update 2636: the cancel's roses had run a frame ahead. [measured]
2. **Boss-intro gate.** After the slot reservation: if 0C234BEC ≠ 0 → return 1 ("fired") and spawn nothing. The
   arcade has no such flag. [read] See §6.
3. Everything else is identical: the same screen-bounds test (|x − 0xA8| ≤ 0x98, |y − camera − 0x78| ≤ 0x70), the
   same rand(4)+7 state, the same colour rule, the same 0x808080 and 0x0207C0C0.

**Arrange differs from both** [read arrange drc 0C7C1088 / 0C7C1710]. Its wrappers (a) refuse spawns while its own
flag 0C7C4298 is set, and (b) **slow bullets per stage record**: for example record 1 speed − speed/4 − speed/16, with
other ratios for records 2–7. BL does **not** slow bullets: phases 14 and 15 measured BL speeds equal to PS2 Arcade per
500-frame bin. Noir is on the Arcade path, so it is not slowed. **Do not** take Arrange's emitter wrappers.

## 3. Bullet update: BL removed the bullet trail particles [read] (biggest bullet gap)

BL 0C0BA0E0 / arcade 0C0A7D70 / PS2 0x00124D80. State switch on +8. In the flying case all three move the bullet and
free it outside x ∈ [0xFF60 0000 + …] / |y − camera − 0x78| > 0xA8.

* **Arcade:** after the move, +0x51 counts up to a period taken from a table indexed by speed's integer part (arcade
  0C1E6B78; PS2 0x002055F0). At the period the counter resets and an **effect particle** is spawned (arcade 0C0ACA40,
  PS2 call at 0x001250D0 onward). It sits behind the bullet: angle + 0x100 + rand(63) − 32, speed/4, attribute
  0x800080. That is one **rand() call per particle**.
* **BL:** that whole block (about 63 instructions) is deleted. Bullets leave no trail particles and make **no
  rand() draws** while flying.
* **PS2:** the block is at 0x00124FC4. At 0x00124E3C the PS2 tests the Arrange flag. In Arrange with BULLET DESIGN
  (`$gp-27972`) == 1 ("COLOR") it jumps to the exit 0x00125214 and skips the trail, as BL does. In Arcade (Noir) the
  test `0x00124E40 beqz v1,0x00124FC4` (word 0x10600060) always runs the trail.
* `ps2/hooks/rng_arcade.c` (`rng_arcade_bullet_residue`) treats +0x51 as an arcade-Ibara residue, Arcade only. Noir
  never disables the trail.
* **Effect on Noir:** extra particles (visual) and **extra RNG draws per bullet on screen**. This changes every later
  rand() (enemy aim jitter, boss attack choices, rose kinds) and breaks replay sync. Phase-56/noir run 0 found the seed
  diverging from update 2 ("PS2 draws once an update, BL once every two"). The trail draws add to that once bullets
  exist (first bullet differences at update 500).
* **Fix (proposed, not tested):** KURO word `0x00124E40: 0x10600060 → 0x100000F4` (`b 0x00125214`; the delay slot
  0x00124E44 is already a nop). This skips the trail in Noir only.

## 4. Bullet graphics and colours

* **Per call site, not per rank.** The colour index (0..6, or random when > 6) is an argument from the enemy code. No
  emitter or caller I read derives colour from rank. [read for the emitters; inferred for callers]
* **Family by "design byte".** Four emitters (0C0BA610, 0C0BA970, 0C0BAF60, 0C0BB3A0) set +4 from
  `table[design + 1]`. The byte is BL 0C297490 / arcade 0C27DC50 / PS2 0x00338E94, set to **3** at every game start
  in BL and arcade (0C06A3C0 / 0C0588C0), or from the demo record. PS2 table 0x00201474 = {14, 10, 10, 14, 0}, indexed
  directly, so design 3 gives family 14. The logic is the same in BL. **The BL table contents are unknown**
  (compressed ROM data).
* **Where BL's new colours come from: data, not code.** The per-family sprite table (BL 0C1F7E08 vs arcade 0C1E6ABC)
  and the bullet textures are data. No colour constant in the emitters changed. [read]
* **PS2 has an alternative bullet art set.** PS2 Arrange "BULLET DESIGN" (`$gp-27972`):
  * 0 = the arcade textures, resources 106–111 and 115–126 (list 0x001F1D70);
  * 1 = "COLOR", resources 920–937 (list 0x001F1DA0);
  * 2 = "COLORLESS", resources 938–943 (list 0x001F1DC8).

  The stage loader at 0x00117078 loads the list for the current design. Arcade always loads list 0. The draw path at
  0x0013A45C swaps resource ids 106–111 by design. Design 1 is also the only setting that drops the trail (§3).
  **Hypothesis [inferred]:** PS2 "COLOR" is the port's version of BL's bullet look. Confirm by eye against a BL
  screenshot before porting. If it matches, Noir can force `$gp-27972 = 1` and take the two Arrange design branches
  (0x00117098 and 0x0013A454 test the Arrange flag first).

## 5. Bullet speeds, counts, density and rank scaling

* **Speeds.** These are emitter arguments from each enemy. They are not rank-scaled in the emitters, and BL kept them.
  Measured equal per bin in stages 1–2 (phases 14 and 15) and stage 6 (2.75 px/frame rose shot, phase 30). [measured
  + read]
* **Fire rate.** The shared fire timer BL 0C0BC1B0 uses rank − stage × ((k<<18)+0x40000). **Ported (K12)**,
  `bl_enemy.c bl_fire_timer`.
* **Counts per volley rank-scaled with the same stage bias** (BL computes `max(0, rank − stage × ((k<<18)+0x40000))`,
  with k = 0C234C04 = 3, so 0x100000 per stage byte). Only five BL routines read rank directly [read]:

  | BL routine | what | arcade / PS2 | Noir |
  |---|---|---|---|
  | 0C0BC1B0 | fire timer | raw rank | **ported K12** |
  | 0C0A2900 (stage-6 rose core) | rose burst size `biased >> 20` | raw rank, PS2 0x00178DE8 / EB4 / 9058 | **ported K58** (`bl_rose_burst_1..3`) |
  | 0C09CB10 (type 42, stage-4 boss) at 0C09D1F6 | `(biased >> 16) × table0C1CB7C8[i] >> 8 + base`: a timing/angle term of an attack | arcade 0C08C0D0 raw rank; PS2 type 42 handler 0x001A44B0 | **GAP** |
  | 0C0B5BF0 (type 65, stage-5 boss) at 0C0B6148 | `pattern = table0C1E9548[(biased >> 16) & 0xF]` passed to emitter 0C0BB1A0 (colour 1). The **bullet count / pattern** follows biased rank | arcade 0C0972D0 raw rank; PS2 0x0016E470 | **GAP** |
  | 0C0B2E90 (arcade 0C0910D0) | byte counter = 12 − ((rank >> stage) >> 21). Arcade: 12 − (rank >> 21). BL divides rank by 2^stage first, so it is much harder in later stages | PS2: the counterpart of arcade 0C0910D0 (not located) | **GAP** |

  The two BL tables (0C1CB7C8, 0C1E9548) are data. If the PS2 tables equal the arcade's, as most do, only the rank
  term must change.

## 6. Boss intro: no enemy fire, and stages 1 and 6 wipe remaining enemies [read]

* **Spawner.** BL 0C0A7330 (arcade 0C09E5D0) is called from the stage-script command handler 0C072750. It spawns the
  six-part boss-intro object of type `0x37 + table0C1DBA64[stage record]` = **55..60 for stages 1..6** (shared handler
  BL 0C0A6A70 / arcade 0C09DD10 / PS2 0x00164D60).
* **BL additions.** After spawning, BL sets **0C234BEC = 1** (all emitters spawn nothing, §2). If the index is 0
  (stage 1) or 5 (stage 6) it also calls **0C0A9020** (BL-only). That routine walks all 192 enemies and calls the
  damage routine with 0xFF damage on every live part except types 5, 0x2A, 0x2D, 0x33, 0x41, 0x4A (the bosses) and
  0x37..0x3C (the intro objects). **This kills leftover popcorn when the boss arrives**, through the normal kill path,
  so with score and drops [inferred].
* **Clear.** The intro handler 0C0A6A70 clears 0C234BEC when its timer passes 0x807 (an addition to arcade 0C09DD10's
  code at that point). The main loop also clears it at game start.
* **Damage bypass.** While the flag is set, the damage routine (below) skips its "part is beyond x 0x120"
  invulnerability, so the wipe also reaches enemies not yet on screen.
* **Noir (format 1018):** `bl_intro_flag` (`ps2/hooks/bl_enemy.c`). `bl_intro_wipe` sets it at the PS2 spawner's
  exit (0x00164B68), before the stage 1/6 wipe. The PS2 handler's free branch (0x001651E0 → 0x001655F4, timer low half
  < 0x808, as BL's 0x807 test) clears it through `bl_intro_end`, and `bl_enemy_reset` clears it at game start. Each
  of the 11 PS2 emitters (0x0012226C..0x001243EC) jumps at its Arrange-flag load, after the bounds test, allocation
  and colour draws, to `bl_intro_no_fire_*`, which leaves by the emitter's allocation-failure exit (v0 = 1) while the
  flag is set. The damage routine's x > 0x120 test (0x00127A04) passes while it is set (`bl_intro_damage`).
* The **18 vs 6 type-55/56 objects** measured in phases 14 and 15 predate the intro wipe and the enemy fixes: run 1's
  enemy count and type columns now match BL on every update, so that count no longer differs.

## 7. Damage routine (bombs / Hadou / scripted kills): BL 0C0A8E90, arcade 0C0A0730 [read]

* **Arcade:** no damage while the part's hit-flash byte +0x84 ≠ 0. So this path hits a part at most once per
  6-frame flash.
* **BL:** sets the flash only when it is 0, and adds a **per-flash damage cap**: +0x3E remembers the damage already
  applied in this flash. A new hit adds only `damage − already applied` and does nothing if that is ≤ 0. With equal
  hits the result is the same; with mixed strengths a stronger hit inside the window tops up.
* **BL also bypasses** the x > 0x120 "not yet on screen" immunity while 0C234BEC is set (§6).
* The callers are mostly bomb, Hadou and script kills. Normal shots use 0C06E3FA (phase 37).
* **Noir:** retail PS2 counterpart (arcade semantics). Low priority except during bombs and Hadou.

## 8. Rank on enemy death ("kill rank") [read code; trigger unknown]

BL appended an epilogue to **62 enemy routines** (21 with limit 49,999, 41 with limit 99,999). The arcade has none
(0x40000 / 0xC34F / 0x1869F appear only in BL):

    if (part's flags word == 0 after the handler) and score(+0x40) <= LIMIT [and, 99,999 form only, 0C175064 == 3]:
        rank_harder(score * 16 + 0x40000)           ; 0C071C90, floor 0

* **What 0C175064 is.** It is the **boss life-gauge state**. BL-only 0C0709B0, called from the main loop every frame,
  draws the gauge (states 1..4). 0C3CC310 = current boss HP, 0C3CA700 = max HP. The stage-6 boss 0C0A3800 sets state 1
  on arrival. So the 99,999 form applies to boss parts while the gauge is up.
* **The 49,999 form** is in normal enemy kill / death handlers: 0C090B20..0C0910A0 (14), 0C091A00 (type 41),
  0C093500 (type 48), 0C096AD0, 0C097280 (type 69), 0C098E60 (type 85).
* **Not seen in MAME.** Phases 13 and 24 saw **no** such writes in stage-1 play, with shot held or released. So
  "flags == 0 when the handler returns" must be rare: probably a part freed directly by its own handler, rather than
  one turned into an explosion [inferred].
* Before porting, tap writes to 0C297A3C with PR inside these routines in a full BL run, stages 2–6 and boss fights.
  If it fires, it is a large rank event: about +0x40C80 per 200-point part, 1/64 of the whole range.
* **It fires**: run 1 update 6002 (stage-1 boss part type 5: 0x100000, then the epilogue 0xB5300). **Noir:** done
  (format 1017, the PS2's Arrange path; rank.md §3b).

## 9. Revenge (suicide) bullets on death [read: negative]

None of the BL death / kill handlers I read call an emitter: 0C090B20..0C0910A0, the 0C0A8E90 kill path, and the
death-table dispatch 0C1DD81C[type]. They spawn items (0C07CD80), effects, rank and score. BL adds **no revenge
bullets** over the arcade. [read for those routines; inferred for all]

## 10. Bullet cancel paths [read]

| Path | BL | Arcade | PS2 / Noir |
|---|---|---|---|
| Boss / mid-boss death | about 25 death paths set 0C2B07FC = 16. The main loop runs **0C0BC310** (BL-only) each frame while it is non-zero: every live bullet chain, from slot 255 down, becomes **one rose (item 7) per bullet** (0C07CD80, value 0x10000, 0x14) plus its family's erase handler (0C1F7F64[type]). 0C239484 counts chains. Emitters spawn nothing meanwhile (§2) | none | **K68** `bl_boss_cancel_frame` (21 trigger parts) erases for 16 frames. Roses: `bl_boss_roses.c` (replay format 11 "boss-clear roses"). One stage-5 write with no kill outstanding |
| Shot / bomb / Hadou hits a bullet | 0C0BC240(bullet, mode): 0 = erase, 1 = rose + erase, 2 = medal (item 3) + erase. Callers 0C06EAC0 (collision pass: types 1 / 2 by their set, types 0 / 9 / 10 mode 0, others mode 1) and 0C06EF50 | 0C0A9EA0: always a rose | ported (phase 32: 0x0012AE50; format 1017: type 0, the death blast and bomb explosions, erases plainly again, run 1 update 5664) |
| Boss intro | nothing cancelled, nothing fired (§6) | — | GAP |
| Arrange's own cancel window 0C7C4298 | — | — | not used by Noir (correct) |

## 11. The changed enemy routines, classified

Phase 11 tags 301 BL routines as touching enemy parts: 212 paired, 89 BL-only (13,936 instructions). I scanned all
350 table-dispatched routines (never called directly; index × 0xB4 into the pool), and compared the constants of
every paired one with the arcade, ignoring jump-table offsets and the 0x280 → 0x2A0 player stride:

| Class | Count | What it is |
|---|---:|---|
| Relocation only | 106 | Same code; addresses, jump-table offsets and the player stride moved. **Nothing to port** |
| "BL-only" case bodies | most of the 89 | The recompiler split jump-table cases of restructured handlers into separate functions: the stage-1 boss 0C0995B0 (79 instructions) with 0C099740..0C09BC40 (about 45 pieces; the arcade compiled it as one 2,695-instruction routine 0C088C40), and 0C090BA0..0C0910A0. Phase 14 measured the stage-1 boss as equal to the arcade apart from random spiral picks. **Not new behaviour** by itself |
| Kill-rank epilogue | 62 | §8 |
| Stage-biased rank | 4 | §5 |
| Boss intro flag / wipe | 3 | 0C0A7330, 0C0A6A70, 0C0A9020 (§6) |
| Emitters / bullet update / cancel | 15 | §2, §3, §10 |
| Real constant changes | about 40 | listed below (constants only [read]; meaning mostly [unknown]) |
| BL rewrite | 2 | 0C0A3800 (stage-6 boss type 74, 4,315 instructions, unpaired) and 0C0A2900 (rose core loops, 858) |

**Routines with real constant changes** (BL ← arcade: + added / − removed):
* 0C0B1BA0 ← 0C08FE30: a timer 60 → **50**.
* 0C0A7F30 ← 0C09A260: 60 → **30**.
* 0C07E8F0 ← 0C09AC00: 0x53 → 0x0B.
* 0C0B96E0 ← 0C09ED90: 6 → 0x4B.
* 0C0999B0 ← 0C09AE10: +8999.
* 0C0B9590 ← 0C09DAE0: +3600 frames, 0x800000 removed.
* 0C0ACA90 ← 0C0A44E0: +0x40000.
* 0C0AE9E0 ← 0C0A6810: +0x180, −0xBF.
* 0C081DE0 ← 0C070E70: speeds 0x40000/0x120000/0x180000 → 0x10000/0x90000/0xC0000.
* 0C085720 ← 0C074760: speeds 0x28000/0x40000/0x80000 → 0x20000/0x30000/0x90000/0xC0000/0x120000/0x140000.
* 0C084FA0 ← 0C073FE0: 0x30000/0x80000/0xA0000 → 0x28000.
* 0C083D20 ← 0C072D60: 1,797 instructions; 0x5A/0x64/0x9A–0x9D fields removed, /5 added.
* 0C0B3FE0 ← 0C0921C0: 0x30000/10 → 0x20000/0x14/0x100.
* 0C0B1080 ← 0C08F3E0: +2 × 0x38000, +9.
* 0C08CCD0, 0C08CD20, 0C08CD50, 0C08CDB0: small 3 → 5 / 2 → 5 changes.
* 0C091A00 (type 41): lost /5 and 0x4000000.
* 0C093500 (type 48): 0x300000 → 0x100000.
* 0C094D40 (type 44): 2,345 instructions, about 60 constants fewer.

The routines in the 0C06Dxxx–0C07Dxxx range with 0x54 → 0x60 are **item** code (stride 0x60), not enemies.

## 12. Per stage

Types per stage come from the phase 14/15/25 logs. Handler mapping: PS2 type table **0x00205BF0** (read from the
executable) + Phase 12 / 14 / 25 pairs.

| Stage | Enemy content in BL vs PS2 Arcade | Ported in Noir | Open (code or measurement) |
|---|---|---|---|
| **1** | Types 54, 76 (BL 0C0A7D60), 13, 39, 9/12, 18/19, 11 (BL 0C0899E0: +1 / +0x10 only), 15, 10 (0C0889D0, identical), 14, 75; boss type 5 (0C0995B0 + split cases); intro type 55. Same placement, HP (K11), fire timer (K12), boss skeleton (random spiral). Music = Arrange track (K54) | K11, K12, K68 cancel, boss-clear roses, music | **Bullet trails** (§3, every stage). **Intro no-fire + leftover wipe** (§6; stage 1 is one of the two wipe stages). 18 vs 6 type-55 objects. Boss-part kill rank (99,999 form in the stage-1 boss case bodies 0C09B7A0..0C09BC40) [trigger unknown]. Bullet colours (§4) |
| 2 | Types 38, 37, 76, 6, 40, 34, 47, 36, 8, 33…; boss type 45 (PS2 0x0019DEF0) | type-45 / type-8 base HP (phase 15 part tables) | Phase 15: PS2 boss fight ~1,000 frames longer, and 458 vs 27 type-11 bullets at 7,500–8,000. Not re-measured after K11 / K12 in the docs I read. 18 vs 6 post-boss type-56 |
| 3 | 11 types equal; boss type 51 → BL 0C0A0090 (relocation + kill rank) | — (measured equal, phase 25) | kill rank (§8) |
| 4 | Mid-boss 41 → BL 0C091A00 (kill rank, constants changed); boss 42 → 0C09CB10; type 58 = intro object | — (measured equal; attacks random) | **stage-biased rank term in type 42** (§5); type-41 constant changes |
| 5 | Six extra type-52 waves (script); boss 65 → 0C0B5BF0 | **K44** script waves | **stage-biased rank picks the boss's pattern table entry** (§5); kill rank |
| 6 | Boss 74: BL rewrite 0C0A3800 + rose core 0C0A2900; roses type 79 (0C0A8340, operands only; linked-part flag 0xD300C100 vs 0xD3004100); end controller 78; extra `FF0C 004A` preload | **K58** type-14 shot per rose + biased burst size; stage-6 intro wipe still missing (§6) | First core lasts ~55 % longer in BL (phase 37; 0x20 parts absorb the core's HP in BL). 0C0B2E90 rank >> stage (§5) is in the cluster that reads the boss gauge [inferred stage 6]. Large unpaired code → needs a dedicated pass |
| unknown stage | Types 44 (0C094D40), 48 (0C093500), 69 (0C097280), 35 (0C07FD60), 49 (0C08C680), 32 (0C08C210), 70 (0C08AAB0), 85 (0C098E60) | — | listed in §11 |

**"True last boss" / "last boss Hadou".** Nothing in the code points to an extra boss record. Phase 25: both games run
boss → green form → rose form → cutscene → staff roll, and the stage list and after-stage-6 table are the same. The
stage-6 boss **is** BL-rewritten (0C0A3800, 4,315 instructions; it calls emitters 81b0 / 8510 / 8690 / 8a50 / 8e70,
the fire timer, the HP init and the gauge). Any new final attack (a "Hadou" beam) would be inside it. I did not decode
it [unknown]. Recommend a MAME bullet-type / emitter-PC log of the green and rose forms against the PS2.

---

## Gap list

| Feature | BL | Noir now | Gap | Priority | Where to implement |
|---|---|---|---|---|---|
| Bullet trail particles | none (block deleted in 0C0BA0E0) | PS2 Arcade spawns a particle + rand(63) per period per bullet (0x00124FC4) | **missing BL rule; extra RNG draws** | **high (replay sync)** | KURO word 0x00124E40 0x10600060 → 0x100000F4 |
| Boss-intro no-fire flag 0C234BEC | emitters silent from intro spawn until the intro timer passes 0x807 | fires through the intro | missing | high | flag at the PS2 counterpart of arcade 0C09E5D0 / 0x00164D60; gate in the emitters (PS2 0x00123950 and siblings) |
| Intro wipe, stages 1 and 6 (0C0A9020) | leftover non-boss parts killed at intro | killed (`bl_intro_wipe`, the PS2 spawner 0x001649C0's exit) | done (format 1017, run 1 update 66,569) | — | — |
| Stage-6 roses (type 79) flags (0C0A8194) | 0xD3004100 | 0xD300C100: the 0x8000 bit lets a bomb shell stick to a rose (0C07B3F0) and blow up there | done (format 1017, `ori` at 0x00163274; run 1 update 70,584) | — | — |
| Emitter gate while boss cancel 0C2B07FC > 0 | nothing spawned | spawned then erased within 16 frames (K68) | done (format 1012, `noir_fire_gate_*`) | — | early return in the emitters while `bc_left` > 0 |
| Emitters in the frame a part's kill arms the cancel | the part's handler sets 0C2B07FC in the (ascending) enemy pass, so enemies in lower slots still fire | refused only from the arming part's slot on (`noir_enemy_call` at 0x0012855C notes the enemy updating; `bc_arm_at`) | done (format 1017, run 1 update 72,633) | — | — |
| Stage-6 core type 74 subtype 2 at HP 0 (0C0A3800 case 0C0A3A80) | sets the cancel counter to 16 every update while alive | HOLD in `bc_trig`, as subtype 0 | done (format 1017, run 1 update 72,659) | — | — |
| Stage-biased rank, stage-4 boss 42 | `max(0, rank − stage·0x100000)` | biased (`bl_s4_rank` at the rank load 0x001A667C) | done (format 1018) | — | — |
| Stage-biased rank, stage-5 boss 65 pattern | table[(biased>>16)&15] | biased (`bl_s5_rank` at 0x001718EC); differs from raw only while rank < stage·0x100000 | done (format 1018) | — | — |
| 0C0B2E90 counter `12 − ((rank>>stage)>>21)` | stage-divided rank | `bl_s2_burst` (0x001A2C70) | done | — | — |
| Kill-rank epilogues (62 routines) | rank harder by score·16 + 0x40000 under conditions | none | missing, trigger unverified | high if it fires | verify in MAME first; then a hook in the PS2 death dispatch |
| Damage routine flash cap / intro bypass | per-flash cap, bypass while intro | intro bypass done (format 1018, `bl_intro_damage`); flash cap: arcade rule | small | low–medium | PS2 0x001278B0 |
| Bullet graphics / colours | BL data (unreadable statically) | arcade bullet art (list 0x001F1D70) | likely different | medium (visual) | test PS2 BULLET DESIGN = COLOR (`$gp-27972` = 1, branches 0x00117098 / 0x0013A454); else dump BL 0C1F7E08 / textures |
| Fire timer stage bias | yes | done K12 | done | — | `bl_enemy.c` |
| Enemy HP stage formula | yes | done K11 | done | — | build patch 0x00126C4C |
| Stage-5 extra waves | yes | done K44 | done | — | `bl_scripts_build` |
| Stage-6 rose type-14 shot + burst | yes | done K58 | done | — | `bl_rose_create` / `bl_rose_burst_*` |
| Stage-6 boss (0C0A3800 rewrite), first core duration | BL code | PS2 type-74 code | open (~55 % longer core) | high | needs a decode of 0C0A3800 vs PS2 0x00173790 |
| Stage-2 boss length / type-11 burst | — | — | open measurement (phase 15) | medium | re-run `run_stage.py --stage 2` on current Noir |
| Type 55/56 intro-object count (18 vs 6) | — | — | stale (run 1 enemy counts match throughout) | — | — |
| Revenge bullets | none | none | none | — | — |
| Arrange bullet slow-down / spawn kill | not in BL | not used (Arcade path) | correct | — | do **not** enable `arr_spawn_*` behaviour |
| Live-bullet count → rose +0x5C | BL (0C2974C6 → 0C07CD80) | — | item research | medium | items |

## Shot damage while an enemy flashes (run 1, updates 410–648)
- BL 0C0A8E90 lets a flashing enemy (+0x84 ≠ 0) take a hit, capped per flash by +0x3E: +0x3E is reset only by a hit that finds +0x84 = 0 (after the off-screen y > 0x120 test), a hit with damage ≤ +0x3E does nothing, and a larger one replaces it (hp + old − new). Ibara 0C0A0730 ignores every hit while the enemy flashes.
- BL's enemy set-up 0C0A8A30 does not clear +0x3E, so a slot's new enemy keeps the last one's (a stale 1 made run 1's slot 0 ignore a hit at update 410).
- Noir: done. The PS2 hit routine's Arrange path is BL's rule (0x0012796C / 0x00127AEC / 0x00127A3C `li v0,1`), and the set-up's clear at 0x00128134 is a nop.
