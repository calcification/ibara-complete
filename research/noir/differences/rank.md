# RANK in Black Label (BL) vs arcade Ibara, PS2 Arrange and Noir

Static reading only, of the recompiled BL program (`gen/ibarablk_drc`), arcade Ibara (`gen/ibara_drc`), Arrange
(`gen/ibaraarr_drc/recomp_33.c`, arrange_patch.c), and Noir (`ps2/hooks`, `scripts/build_ee_hooks.py`).
Confidence tags: [read] = I followed the code path; [inferred]; [unknown].

Conventions. BL stored rank is the 32-bit word `0C297A3C`, 0 = hardest and `0xFFFFFF` = easiest. Arcade keeps it at
`0C27DFF8` and PS2 at `0x00338EB4`. "Harder" means the stored value goes down. The BL RANK bar fill measures how
hard the game is: an empty bar is stored `0xFFFFFF` and a full bar is stored 0. In this file, "hardness"
h = (0xFFFFFF - rank) >> 16, which runs from 0 to 255.

---------------------------------------------------------------------------------------------------------------

## 1. The two helpers (and the clamp difference that matters)

| | BL | arcade Ibara | PS2 Arrange (arr_rank_up 0C7C006C) | PS2 Arcade path (Noir) `0x00129DF0` |
|---|---|---|---|---|
| harder(d) | `0C071C90`: if rank > d then rank -= d, **else rank = 0** [read] | `0C060350`: if rank > d then rank -= d, else **no write** [read] | if rank > d then rank -= d; else rank = 0 only in Arrange (flag `0C21CA15` = 0); Arcade side: no write [read] | Arcade path: no write when d >= rank (phase07, HANDOFF_TO_CLAUDE_ARCADE_RANK.md) |
| easier(d) | `0C071CC0`: rank += d, capped at `[0C237C0C]` [read] | `0C060D60`: same, cap `0C21F5E4` [read] | arcade helper | `0x00129DC0`, cap `$gp-0x6E44` |

* The store PCs inside these helpers are `0C071C9E`/`0C071CB6` and `0C071CD0`/`0C071CD4`. That is why phase13 listed
  "0C071CA0 / 0C071CD4" as the writers. The functions start at `0C071C90` / `0C071CC0`.
* **BL floors rank at 0.** Any harder step that is at least the current rank sends rank to exactly 0. Arcade and the
  PS2 Arcade path drop the step instead, so they can only reach 0 by an exact subtraction. Rank 0 matters in BL:
  XTC pays +110 per graze, the RANK bar flashes white, and rose "rank units" become 300 (§6). Noir runs the
  PS2 Arcade path (KURO is not Arrange), so a big step near the hard end is **lost**. In BL it would hit 0.
  **GAP (high).**
* Noir's PS2 helpers also do nothing while `0x00338F40` (the loading/stage-start guard) is set. BL has no such guard
  [read BL helpers; PS2 per phase13]. Small gap.
* There is only **one easier caller in BL**: the rose pickup (`0C07E440`). Every other rank event makes the game
  harder. [read: `0C071CC0` has one call site]

## 2. Initial value, cap, death, continue, stage start

* **Game start.** `0C06D6E0` (called from `0C06A3C0` game start, `0C06AAD0`, `0C06BD80`, and the main loop
  `0C06C630`) sets cap `0C237C0C` = `0xFFFFFF` and rank = `0xFFFFFF` [read]. The difficulty setting plays no part.
  * Arcade `0C05B740`: initial rank and cap from table `0C161AE0[difficulty]` (`0xF80000`..`0xC00000`, default
    `0xD00000`), plus a per-frame time-creep step from `0C161B20` (stored at `0C393068`) [read]. The time creep is
    harder(step) every frame at `0C05A97A` [read]. Arcade `0C0615D0` multiplies rank, cap and creep step by 3/5
    (that makes the game harder) [read; where it is called from: unknown].
  * Arrange: `arr_rank_init 0C7C00F0` replaces the arcade init (table driven) [read entry only].
  * **Noir (format 1007):** KURO runs the PS2 initializer's Arrange branch (rank = cap = 0xFFFFFF, no creep step), and a replay made from a BL run carries cap 0xFFFFFF in its header (run 1 update 1574, where a rose pushed rank past Arcade's 0xE00000 cap). Earlier note:
  * **Noir:** I found no hook that sets rank or cap to `0xFFFFFF` at game start. KURO appears to keep the PS2 Arcade
    initializer (difficulty table, default `0xD00000` with the same easier cap). Its time creep is removed
    (`0x0012E488`). [unknown, verify in PCSX2: read `0x00338EB4` and the cap at the first Stage 1 update] -> likely
    **GAP (high)**. With the wrong start value the run starts about 19 % "harder", and roses can never ease past
    `0xD00000`.
* **Death / respawn.** `0C0772D0` decrements lives and calls `0C06D170` (respawn). That routine lowers the shot level
  by 1, adds 40 to the fragment counter (+1 bomb at 40, maximum 4 bombs), and so on. It writes rank (rank = cap)
  while `0C3C86AC` is non-zero, and that flag is set in play: **death resets rank to the cap** [measured, run 1
  update 5724: 0 -> 0xFFFFFF]. The same routine runs when a player joins (`0C06CFF0`) [read caller; that `0C06CFF0` is the
  join/continue: inferred]. So a **continue resets rank to the cap** too [inferred].
* **Stage start / clear.** BL has no write tied to the stage [read: every writer is listed here]. The stage acts
  only through the "effective rank" readers (§5).
* **No time creep and no per-shot rank** in BL. phase24 confirmed this in MAME, and nothing in the writer list does
  it [read]. Noir: done (`0x0012E488`, `0x0013ADE4`, `0x0013B410` nops; pod shots `0x001330A4`.. nops).

## 3. Every writer of `0C297A3C` in BL

Direct literal accesses (19 sites) are the two helpers plus the following.

| Site | Routine | What |
|---|---|---|
| `0C06D2FC` | `0C06D170` respawn/player start | rank = cap while the select-screen flag is set [read] |
| `0C06D6F0` | `0C06D6E0` init | rank = cap = `0xFFFFFF` [read] |
| `0C071EBE` | `0C071CF0` | read only (scheduler, §5) |
| all others | | readers (§5 to §7) |

Helper calls: harder `0C071C90` from 31 call sites, easier `0C071CC0` from 1. In the table, "−" means harder
(stored value goes down) and "+" means easier.

### 3a. Pickups (dispatcher `0C07E160`, handler table built on the stack: type -> handler) [read]

| Type | Handler | Item | BL rank | Arcade (`0C06Dxxx`) | Noir |
|---|---|---|---|---|---|
| 0 | `0C07CEC0` | small P | −0x8000 **only when picked up at shot level 6** (max), after the bonus score `0C07D2E0` | −0x1000 on every pickup (`0C06B850`) | done (K43) |
| 1 | `0C07D100` | option/pod | −0x80000 only at the maximum | −0x10000 every pickup | done |
| 2 | `0C07E5C0` | bomb fragment | −0x40000 every pickup (then fragment counter +1; at 40 the counter resets and bombs +1 up to 4) | −0x2000 (`0C06D4CE`) | done (K07, `0x0012F4A8`) |
| 3 | `0C07D010` | medal | −(item word `+0xA`) << 17 = −level × 0x20000. 19 levels (0..18, chain byte `0C3C53E0`), so up to −0x240000 per medal | variable (`0C06BA88`) | done (K09) |
| 4 | `0C07E250` | big P | −0x80000 only at shot level > 5 | −0x10000 every pickup | done |
| **5** | **`0C07E4C0`** | **full bomb** (bombs `+0x25D` +1, maximum 4) | **−0x400000 on every pickup, unconditional, before the stock test** | −0x20000 (`0C06D3CE`) | **not covered** (phase24 table skips type 5; PS2 handler `0x0012F570` keeps the Arcade amount) -> **GAP** |
| 6 | `0C07E350` | 1UP (lives `+0x25A`) | −0x400000 only at lives > 4 (at max) | −0x10000 every pickup | done |
| 7 | `0C07E440` | rose | **+table[level] << 11**, table `0C189C8C` = 0x100/0x180/0x300/0x600, so **+0x80000 / +0xC0000 / +0x180000 / +0x300000** | arcade uses the table as a *harder* amount (`0C066362`) | done (K43: `0x0012F6F4/8`, `sll 11`) |

Arcade's bomb-use rank calls (`0C062550`: 0x1000 / 0x4000 / 0x10000) do not exist in BL [read: no BL call in bomb
code]. Noir: done.

### 3b. Enemy / boss code (BL-only unless noted) [read]

| Call site(s) | Routine | Condition | Amount |
|---|---|---|---|
| `0C0BBFF0` | `0C0BBF10` | enemy grid / proximity test (also in arcade `0C0A9BB0`) | −0x1000 |
| `0C0BC090` | `0C0BC020` | an enemy within a radius of a live player (also arcade `0C0A9CC0`) | −0x1000 |
| `0C0AE838` | `0C0AE800` (= arcade `0C0A6630`, identical) | rose enemy (type 79) subtype-0 path | −0x800 |
| `0C0ACAE0` | `0C0ACA90`, enemy type 43's death (arcade `0C0A44E0` and the PS2's `0x0019A5D0` have no call) | a part destroyed: popup, explosion, sound 0x71, slot freed | −0x40000 |
| `0C0991B6`, `0C0993D6`, `0C09F020`, `0C09F240`, `0C09F2A8`, `0C0B02F0`, `0C0B0710`, `0C0B4C30`, `0C0B4DE0`, `0C0B5000`, `0C093468` | boss part handlers in `0C098E60`, `0C09EFC0`, `0C09F1C0`, `0C09F250`, `0C0AFF20`, `0C0B4940`, `0C093370` | a boss **part** destroyed (score call `0C07CD80`) **while the boss-gauge state `0C175064` = 3** (gauge live; state machine `0C0709B0`), except `0C093468` (`0C093370`), which has no gauge test [measured, run 1 update 21,505: gauge state 0, rank 0xFFFFFF -> 0xE98EFF] | **−0x100000 each** |
| `0C090BE8`, `0C093406`, `0C096B96`, `0C098FB6`, `0C09B876`, `0C09EE56`, `0C0A2586`, `0C0B0066`, `0C0B4A56` | same family (`0C090B20`, `0C093370`, `0C096AD0`, `0C098E60`, `0C09B7A0`, `0C09ED80`, `0C0A2440`, `0C0AFF20`, `0C0B4940`) | the boss enemy's slot is freed (killed) and its word `+0x40` ≤ 49 999 (first three) or ≤ 99 999 (the rest). Most also require gauge state 3 | **−(0x40000 + 16 × [+0x40])**, at most about −0x1C6A00 |

`+0x40` is copied at spawn from the type record (`+4`) by `0C0A9AE0` [read]. Its meaning (kill score or a time
budget) is [unknown]. Noir (format 1017) [measured, run 1 update 6002]: the PS2's Arrange code has both rules, with the same limits and the
same gauge test: its gauge state `0x00338B5C` is stepped by `0x00128960` exactly as BL's `0C0709B0` (1 at the boss
portrait, 2 growing 1 px a frame to 222, 3 shown, 4 when the boss HP word `0x00338B60` is gone). Noir runs that machine
(its sprites stay Arrange's) and the Arrange tests in front of the 14 part-kill calls and the 10 epilogues (KURO
`li 1` for each `lw $gp-28076`). BL's 11 part-kill sites are 14 on the PS2 because its compiler duplicated shared tails. The compiler also copied eight of those loads into the delay slots of `b gate + 4` branches (0x00168D10, 0x0016DB4C, 0x00173374, 0x00179358, 0x0017D3FC, 0x0018578C, 0x001A389C, 0x001A86D8); Noir patches them too (run 1 update 67,770: stage-6 part type 0x4A subtype 0x11, epilogue 0x8E200).

### 3c. "The last boss's hadou sends rank from 0 to full"

Only one BL routine makes the game easier: roses, at most +0x300000 each. BL's Hadou makes **no** roses (phase32,
MAME). So the reported jump must be the hard direction: the bar fills, stored rank → 0. BL can do that in one
burst for three reasons:

1. **Clamp to 0** (§1). Once the hard steps add up to more than the current rank, rank is exactly 0.
2. **Hadou cancels give medals, not roses.** phase32/Noir `0x0012AE50/70`: Hadou projectiles (types 1/2) take the
   Arrange-like cancel branch, where a subtype-1 bullet becomes a medal. Each medal costs level × 0x20000, and the
   chain level rises with every one collected, up to 18 (−0x240000). In the last boss's type-14 rose barrage
   (`0C0A2900`, hundreds of bullets per burst, phase30) one Hadou cancels enough bullets for dozens of medals.
   That is easily more than the full `0xFFFFFF` range. [inferred: I did not locate BL's own cancel-to-medal code;
   the items come through the spawners `0C07CC00` / `0C07DE60` / `0C07DF30`, and the medal level comes from
   `0C3C53E0` in `0C07CC00`, read]
3. **Part kills during the live gauge** (−0x100000 each) and the boss-kill formula. A Hadou that breaks several
   stage-6 cores or rings at once adds 6 % or more per part. [read amounts; which stage-6 parts use them: unknown]

This is consistent with "one hadou = 0 to full". Noir differs on point 1: KURO has no clamp, so a large medal step
near the hard end is dropped and rank sticks just above 0. On point 3, Noir has no part-kill calls. Points 2 and 3
need a **MAME check**: `research/phase24/bl_rank_bomb.lua` with `MODE=hadou` in the stage-6 boss (type 74) at a
fixed rank, logging writer PR. The expected writers are `0C07D010` (medal) with many repeats and the boss-part
sites above.

## 4. Derived values ("effective rank")

BL adds a **stage/difficulty bias** in six readers:

eff = max(0, rank − stage × ((d << 18) + 0x40000))

where stage is `0C3C4170` (2..7 = Stages 1..6) and d is the settings byte `0C234C04` (3 by default, so the bias is
stage × 0x100000). Stage 1 therefore uses rank − 0x200000 and Stage 6 uses rank − 0x700000. At the game-start rank
`0xFFFFFF`, Stage 6 already plays as stored `0x8FFFFF`. [read]

| BL reader | arcade counterpart (raw rank) | use | Noir |
|---|---|---|---|
| `0C0BC1B0` | `0C0A9E40` / PS2 `0x00122120` | enemy fire timer (§5a) | **done** (`bl_fire_timer`, K12) |
| `0C0A2900` ×3 (`0C0A2A94`, `0C0A300C`, `0C0A31D8`) | `0C099FC0`, `0C09A290`, `0C09A520` | stage-6 rose burst size (§5c) | **done** (`bl_rose_burst_1..3`, K58) |
| `0C09CB10` (`0C09D1F6`) | `0C08C0D0` (`0C08C7B4`) | 7-shot spread: per-bullet parameter = table[i].a × (eff >> 16) / 256 + table[i].b (table `0C1CB7C8`) | **missing** -> GAP |
| `0C0B5BF0` (`0C0B614C`) | `0C0972D0` (`0C097822`) | pattern choice: table `0C1E9548`[(eff >> 16) & 0xF] (arcade table `0C1CC970`, raw rank) | **missing** -> GAP |

Another stage-dependent reader: `0C0B2E90` (arcade `0C0910D0`) stores 12 − (rank >> (stage + 21)). The arcade
stores 12 − (rank >> 21), a range of 4..12. In BL the value is 12 from Stage 2 on and 11 or 12 in Stage 1, which
means it is pinned at what is the arcade's **hardest** setting [read]. Noir: retail formula -> **GAP**.

The stored rank itself is never stage-adjusted. The bar, XTC and roses use the raw value.

## 5. Every reader: how rank changes difficulty

### 5a. Enemy fire rate (all ordinary shooters) — `0C0BC1B0` [read]
For a part with flag `0x100` set, the counter at `+0x9B` (u8) increments every frame. The part fires (the counter
resets to 0) when counter ≥ base + factor × (eff >> 16) / 256, with base and factor taken from the caller. At
eff = 0 the interval is just `base`. At the easiest value it is base + factor. Arcade is the same formula with raw
rank, so BL is uniformly harder by the stage bias. **Noir done.**

### 5b. Spawn scheduler — `0C071CF0` (identical to arcade `0C060D90`) [read]
Sixteen timed generators at `0C297A40` (stride 0x10; `+0xA` = period P, `+0xC` = counter). A generator fires its
handler (`0C1756B0`[n]) when counter > P/3 + (2P/3) × (rank >> 16) / 256. At rank 0 it fires every P/3 frames, three
times as often as at the easiest rank. It uses **raw** rank. Same in arcade and PS2 (no gap expected).
[inferred: the PS2 keeps it]

### 5c. Bullet counts — `0C0A2900` [read]
Burst size = 3 + (16 − (eff >> 20)) / 2, a range of 3..11 roses or bullets per ring. Arcade is the same with raw
rank. Noir: done.

### 5d. Bullet spread / aim — `0C09CB10` (above). Bullet **speed**: no other BL rank reader exists, so BL bullet
speeds do not depend on rank except through these patterns. [read: complete list of 19 literal sites]

### 5e. Enemy HP — **rank no longer used**
`0C0A9AE0`: HP = base + base × stage / 16 (signed) [read]. Arcade `0C0A1530`: HP = base + base × ((0x1000000 − rank)
>> 16) >> 7, so up to 3× at rank 0 [read]. Noir: done (`0x00126C4C/54`, K11).

### 5f. Items and score that read rank
* `0C07CD80` (score popup / rose maker): stores "rank units" = (0x1000000 − rank) >> 16, at least 1. When that
  exceeds 255 (rank < 0x10000) it stores **300** instead. This is the rose's `+0x54` component; the rose pays
  (units + XTC) × 10 [read; phase09 found the same on PS2]. Noir: `bl_boss_roses.c` uses it.
* Arcade item routines `0C06CB10` / `0C06CD90` / `0C06CE70` read rank. Their BL counterparts (`0C07DCE0`,
  `0C07DE60`, `0C07DF30`) do not [read: they are absent from the literal list]. Arrange redirects those reads
  (`arr_tv_src`). Effect on Noir: [unknown].

### 5g. XTC (all raw rank) [read]
* `0C06EF50`: graze box extension e = (((0x1000000 − rank) >> 3) × held) >> 3 >> 16. Score +10 per graze, or **+110
  when rank == 0**. Noir: done (xtc.c).
* `0C071110`: rank glow drawn when 2h ≥ 255 (h = (0xFFFFFF − rank) >> 16), with ring alpha from h. Noir: done (K50).

### 5h. Debug — `0C06D8CC` prints rank (test/debug display) [inferred]. Not needed.

## 6. RANK bar (BL-only `0C0703C0`) [read]
* Hidden while `0C3C86AC` (select screen) is set.
* Fill length = ((0xFFFFFF − rank) >> 8) × 70 >> 16 px (0..69). Tint uses L = h: R = max(0, 2L − 255),
  G = 2L or 510 − 2L, B = max(0, 255 − 2L).
* At **rank == 0** the colour toggles to white every other frame (frame counter `0C2B039C` & 2).
* Noir: done (`bl_rankbar.c`, K28), with the same formula and flash. Because Noir lacks the clamp (§1), the flash and
  the +110 XTC rule rarely fire in Noir.

## 7. Arcade / Arrange / Noir summary per rule

| Rule | arcade Ibara | PS2 Arrange | BL | Noir now |
|---|---|---|---|---|
| start rank / cap | difficulty table (0xD00000 default) | arr_rank_init | **0xFFFFFF / 0xFFFFFF** | Arcade init? [unknown] |
| time creep | yes | no | no | no (done) |
| per shot / pod shot | yes | no | no | no (done) |
| bomb use | yes | no | no | no (done) |
| harder clamp to 0 | no | yes | **yes** | **yes** (format 1015) |
| death / continue | — | — | no change | death: rank = cap (format 1017, the PS2's Arrange respawn path); continue [unknown] |
| enemy HP from rank | yes | stage | stage | stage (done) |
| fire timer | raw rank | raw | **eff (stage bias)** | eff (done) |
| rose burst | raw | raw | eff | eff (done) |
| spread `0C09CB10`, choice `0C0B5BF0`, `0C0B2E90` | raw | raw | eff / stage shift | raw (gap) |
| item amounts 0/1/4/6 | every pickup, small | at max | at max | done |
| fragment | 0x2000 | 0x40000 | 0x40000 | done |
| full bomb (type 5) | 0x20000 | ? | **0x400000 always** | Arcade amount (gap) |
| rose | harder table | easier table << 10 | **easier table(0x100,0x180,0x300,0x600) << 11** | done |
| boss part (gauge live) | — | Arrange-only calls exist | **0x100000** | missing |
| boss kill | — | Arrange-only | **0x40000 + 16 × [+0x40]** | missing |
| part death `0C0ACA90` (type 43) | — | none | 0x40000 | done (format 1017, `bl_part_death_rank`; run 1 update 40,264) |
| proximity 0x1000 / rose-enemy 0x800 | yes | yes | yes | PS2 has them (kept) [inferred] |

## Gap list

| feature | BL | Noir now | gap | priority | where to implement |
|---|---|---|---|---|---|
| Harder clamp to 0 | `0C071C90`: d ≥ rank → rank = 0 | done (format 1015): KURO `li v1,1` at 0x00129E0C takes Arrange's store-0 path (run 1 update 5100) | done | **high** (replay sync; hadou/medal bursts; rank-0 XTC +110, bar flash, 300 rose units) | KURO patch of the underflow branch in `0x00129DF0` to take Arrange's store-0 path (as `arr_rank_up`) |
| Start rank / cap | rank = cap = `0xFFFFFF` at game start (`0C06D6E0`), difficulty not used | probably PS2 Arcade init (`0xD00000` at default) [unknown] | likely wrong | **high** | game_start.c / kuro.c: at KURO game start write `0x00338EB4` and the cap (`$gp-0x6E44`) = `0xFFFFFF`; zero the creep step |
| Full-bomb item (type 5) | −0x400000 every pickup (`0C07E4C0`) | PS2 type-5 handler `0x0012F570`, Arcade amount | wrong amount | high | KURO word table: the amount literal / branch in `0x0012F570` |
| Boss part kill while gauge state 3 | −0x100000 per part (11 sites) | none (PS2 calls are Arrange-only or absent) | missing | high | per-boss death handlers (PS2 death table `0x00205D30`), or a frame hook like `bl_boss_cancel_frame` keyed by (stage, type, subtype) |
| Boss kill | −(0x40000 + 16 × [+0x40]) when [+0x40] ≤ 49 999 / 99 999 | none | missing | high | same; needs `+0x40` values per boss (spawn record `+4`) |
| Part death `0C0ACA90` | −0x40000 | none [inferred] | missing | medium-high | identify part type, hook its PS2 death path |
| Effective rank in `0C09CB10` spread | eff = rank − stage × 0x100000 | raw rank | wrong | medium-high (pattern shape, replay) | wrap the PS2 counterpart of arcade `0C08C0D0`'s rank read like `bl_rose_burst_*` |
| Effective rank in `0C0B5BF0` choice | table[(eff >> 16) & 0xF] | raw | wrong | medium-high (pattern choice, replay) | PS2 counterpart of arcade `0C0972D0` |
| `0C0B2E90` stage-shifted value | 12 − (rank >> (stage + 21)), about 12 | 12 − (rank >> 21) | wrong | medium | PS2 counterpart of arcade `0C0910D0` |
| Loading guard on rank helpers | none | helpers ignore events while `0x00338F40` is set | small | low-medium | already switchable (rank_arcade.c words); enable for KURO |
| Last-boss Hadou to rank 0 | medals from Hadou cancels + part kills + clamp | medals (done, phase32) but no clamp, no part kills | partial | high (user-visible) | follows from the clamp + boss-part rows; verify with a MAME `MODE=hadou` stage-6 tap |
| Rank bar, XTC rank rules, fire timer, rose burst, roses, medals, fragments, items 0/1/4/6, no creep, no per-shot | as BL | done | — | — | — |
