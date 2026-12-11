# Black Label: scoring and items

Sources: BL DRC (`blk_f_0C...`), with RAM image rebuilt from U4. U4 is word-swapped and LZSS-packed after 0x51000; the decoder is at 0C002AC4, and the image was checked against table 0C189C8C. Also arcade Ibara DRC (`f_0C...`, plain word-swapped U4), PS2 Arrange (`arrange_patch.c`, block mapped at 0C7C0000) and Noir (`ps2/hooks/*.c`, `scripts/build_ee_hooks.py`).
Tags: [read] = seen directly in code or table; [inferred] = deduced; [unknown] = not settled.
Coordinates are 16.16 fixed point. Item field +0x28 is the falling axis.

## 1. Item pool and per-type routines
- BL item pool: 0C3BC7CC, 320 entries of 0x60 bytes. Arcade: 0C38C064, stride 0x54. PS2: 0x00453A40, 256 entries of 0x58. [read]
- Item fields:
  - +4 type, +8 level/subtype, +0xC animation frame
  - +0x28/+0x2C position, +0x30/+0x34 velocity, +0x40 terminal velocity
  - +0x44 age, +0x4E homing state, +0x4F counter
  - roses also use +0x54 (rank part), +0x58 (XTC part) and +0x5C (popup delay)
- Per-type update table 0C189B94 [read]:
  - types 0–2 and 4–6: 0C07D760
  - type 3 (medal): 0C07D7C0
  - type 7 (rose): 0C07BA40 (BL-only)
  - type 8: 0C07C790
  - types 11/12 (score popups): 0C07C480
- Shared motion routine for types 0–6: 0C07C160 (BL-only; it contains the magnet).

## 2. Score table and medal ladder
- BL table 0C189B20 (stride 16, value at +4) is byte-identical to arcade 0C177790. [read]
- Values by type:

| type | item | value |
|---|---|---|
| 0 | power-up P | 100 |
| 1 | weapon / option, duplicate | 10000 |
| 2 | fragment | 500 |
| 4 | — | 1000 |
| 5 | — | 5000 |
| 6 | — | 10000 |

- **Medal (type 3), 19 levels:** 100, 200, …, 900, 1000, 2000, …, 9000, 10000.
- **Rose (type 7):** the table holds 100/200/400/800. Arcade uses these; BL does not (see §6).
- Award routine 0C07D2E0 (arcade 0C06C2B0) [read]:
  - Adds the score to player +0x290.
  - Turns the item into a type 11/12 score popup for 60 frames.
  - Plays a sound from 0C189C78: 0x63 for 100..900, 0x64 for 1000..9000, 0x65 for 10000.
- Noir: uses the PS2 arcade table. **Done.**

## 3. Medal pickup, missed medals, the "full medal" moan
- **Pickup 0C07D010** [read]:
  - Rank: BL calls harder(level<<17). Arcade uses table 0C177868 through 0C060350. The rank side is covered under KURO rank branches.
  - Awards the score.
  - If level ≤ 17 and no other medal is on screen, next medal (0C3C53E0) = max(next, level+1).
  - When next reaches 18 (the 10,000 medal), plays voice 0C189BF4[side]: 0xAF for P1, 0xB5 for P2. Call: 0C0C2110. Arcade is the same (0C177864 / 0C0AFC10).
- **Removal 0C07C910 (arcade 0C06B480)** — the moan [read]:
  - Applies when a medal leaves without being collected and it was the last medal on screen.
  - If next medal == 18 (the full medal was missed), play a voice from table 0C189BCC: 0xAE for P1 or 0xB4 for P2.
    - BL chooses by which player is active. With both or neither active it chooses randomly (0C0C2360 & 1).
    - Arcade always chooses randomly between the two (table 0C17783C).
  - Then next medal = 0: the ladder resets to 100.
  - In every case a per-side, per-type missed counter (0C3C847C) is incremented.
- Noir: the reset and voice come from the PS2 arcade port, so the voice is random. **Gap: small.** BL picks the voice by player; the random choice also draws RNG [inferred]. Priority medium. If the PS2 RNG is shared with gameplay, this becomes a replay-sync item [inferred].
- Medal update 0C07D7C0: when other medals are present, advances the animation every 4 frames, then runs the shared motion routine. That routine includes the magnet. [read]

## 4. Item movement and magnet (BL-only)
Shared motion routine 0C07C160 [read]. The arcade routine is 0C06AE80; Arrange's is 0C7C391C.

- **Spawn 0C07CD80:**
  - Flags 0xD0000004.
  - Terminal velocity **+0x40 = −3.0, fixed**.
  - Arcade terminal velocity = −9.0 + (rank_inv>>5), so it depends on rank. Arrange's tv_src gives −3.0. [read]
- **Gravity:** velocity −0x1000 per frame down to the terminal velocity. [read]
- **Bounds:**
  - Removed when +0x28 is outside about −12..768.
  - **Bounces** (velocity +0x34 negated) when +0x2C goes outside 372..652.
  - Arcade removes items at the sides (340/684). Arrange bounces like BL. [read]; axis naming [inferred]
- **Items held by an enemy** (flag 0x4000): follow the enemy; when released they get velocity +2.0. [read]
- **Magnet:**
  - Applies only while +0x4E == 0. A player qualifies if alive (flag 0x10000000) and not shooting (shot-held counter +0x270 == 0).
  - Distance is approximated as max + min/2 (0C06A380). The item is captured when distance < (0x60 − (speed>>12)) << 17, where speed is player +0x18 from 0C1740D0.
  - Speeds by ship (straight): 2.75 / 2.5 / 3.0 / 3.5 → radius about 104 / 112 / 96 / 80 px.
  - Speeds by ship (spread): 2.25 / 2.125 / 2.375 / 2.5 → radius about 120 / 124 / 116 / 112 px.
  - Once captured: +0x4E = 1 or 2 (P1 or P2), and the item homes at **5.0 px/frame with 1/4 easing**.
  - If the player dies, the lock is released.
  - Neither arcade nor Arrange has a magnet. [read]
- Noir: **done** (run 1 matches in score to update 750). The magnet is `noir_item_magnet` (ps2/hooks/bl_player.c), entered by a KURO `j` at the PS2 motion routine 0x00132050 (BL's two callers 0C07D784 / 0C07D824 are its two, 0x00132374 / 0x001323F4); the side bounce is the routine's Arrange path (0x001320E0); the −3.0 terminal velocity is the spawners' Arrange path (0x001302CC / 0x00130460 / 0x001307B8). Helpers: atan2 0x00136CB0 (BL 0C068E60), sine table 0x00210430 (BL 0C0C4468). The magnet reads the PS2's held-frame counter $gp-28068, one for both sides.

## 5. Pickup dispatcher and streaks
- Dispatcher 0C07E160 is identical to arcade 0C06D0B0. [read] Handlers by type:

| type | handler | note |
|---|---|---|
| 0 | 0C07CEC0 | power-up |
| 1 | 0C07D100 | weapon (BL-only content) |
| 2 | 0C07E5C0 | harder 0x40000 |
| 3 | 0C07D010 | medal |
| 4 | 0C07E250 | — |
| 5 | 0C07E4C0 | harder 0x400000 |
| 6 | 0C07E350 | — |
| 7 | 0C07E440 | rose |

- **Streaks:** byte table 0C22E2AC[mode*8+type]. Mode byte: 0C22E015 (arcade 0C21CA15).
  - Picking up type t clears the other counters and adds 1 to t. Types 6 and 7 are special-cased.
  - In BL only the dispatcher (writer) and init touch the table; **nothing reads it**.
  - In arcade, type 0 (full-power secret) and type 1 (option handler 0C06BB60) read it. [read]
  - Result: BL has no streak-based secrets. Noir runs the PS2 arcade handlers, where the type-0 secret still reads the streak. **Gap:** decide whether to disable it. [inferred] Priority high only if the secret fires in normal play.
- **Weapon pickup 0C07D100 (BL; arcade 0C06BB60 is the option/streak handler)** [read]:
  - Table 0C189C5C gives (popup subtype, voice): 6/0xBE, 8/0xB8, 4/0xB9, 9/0xBA, 7/0xBC, 3/0xBB, 5/0xB7.
  - If the pod count (+0x289) is 0, builds 3 pods (record 0C2974C8 + side·0x90) and calls 0C077140.
  - New weapon (slot 0C22E028 empty), or no current weapon (+0x26F == −1): mark it owned, increment count 0C297498, change the item into a type-8 name popup, play sound 0x5F and the weapon's name voice.
  - Already owned: 10,000 points and harder 0x80000.
  - Noir: the bl_player weapon system covers this. KURO 0x0012EE70 sends option pickups through Arrange's stock path. Owned or duplicate handling: [unknown] from this pass.
- **Power-up 0C07CEC0** [read]:
  - Level +0x25B ≤ 5: fragments +0x25C++. On reaching 0C189BEC[level] (1..6) the level goes up, with a "POWER UP" popup, sound 0x5E and voice 0x9C; otherwise sound 0x5D.
  - At level 6: 100 points and harder 0x8000.
  - Same as arcade. **Done.**

## 6. Roses: spawning from cancels, values and behaviour
- **Sources** [read]:
  - Boss clear 0C0BC310: every live bullet (flag 0x10000000, slots 255..0) becomes a rose through 0C07CD80 with velocity (1.0, 0) and age byte 0x14; then the bullet's erase handler 0C1F7F64[type] runs.
  - Bullet conversion 0C0BC240(bullet, mode): mode 1 = rose, 2 = medal, 0 = nothing.
  - Bomb and shot-cancel pass: 0C06EAC0.
- **Per-rose values set at spawn (0C07CD80, kind 7)** [read]:
  - +0x5C (popup delay) = 1 + (ordinal mod ((last frame's bullet count R16(0C2974C6) >> 4) | 1)).
    - The ordinal counter 0C239484 is reset by the cancel pass 0C06EAC0, by boss clear and at 0C0BF2C0; boss clear increments it per bullet.
  - +0x54 (rank part) = (0x1000000 − rank) >> 16, minimum 1; values above 255 become 300.
  - +0x58 (XTC part) = (largest active player XTC quarters at +0x280) >> 3.
- **Pickup 0C07E440 (BL)** [read]:
  - Rank: easier(table[level] << 11).
  - **score += 10 × (+0x54 + +0x58)**.
  - Sound 0x63, item cleared, no score popup.
  - Arcade 0C06D370: rank from table 0C1778FC, then the normal 100/200/400/800 popup award.
  - Arrange arr_item7 0C7C35F4: score += (30 + 10·level) × the stored multiplier at 0C7C441C[item], with a popup.
- **Merge 0C07D400:** overlapping roses of the same level merge while level ≤ 2. The result is level+1, and +0x54/+0x58 are summed. PS2 0x0012EA10 also sums +0x54. [read]
- **Update 0C07BA40 (BL)** [read]:
  - Frozen while +0x5C counts down. When it reaches 0, spawns the number popup (§7) showing +0x54.
  - Gravity −0x800 per frame down to −3.0.
  - After +0x4E counts to 0x20 (32 frames), locks onto the nearest active player (state 0x21/0x22) and **homes at 7.0 px/frame with 1/4 easing**. No shooting condition and no radius.
  - If the target dies: velocity zeroed, state 0x23 (search again).
  - Removed when +0x28 < −16. Animation every 4 frames, mod 16.
  - After the stage script ends (0C238020 ≠ 0, set by script opcode 0C072530; the main loop then calls 0C06BD80), roses fall with a 0.75 sine wobble instead.
  - Arrange 0C7C3A20 is similar: homes at 5.0, gravity −0xC00, after 0x20 frames.
- **Noir (bl_boss_roses.c, bl_player.c noir_rose_move), format 1006:** every rose is BL's. Its spawn records the rank and XTC parts and the popup delay 1 + clear ordinal / ((previous bullet count >> 4) | 1). It stays frozen until the delay runs out (no motion, no item tail), then shows its popup. It scores 10 × (rank part + XTC part) with the level's rank relief. Its spawn from a shot-down enemy launches at 1.0 (the three PS2 rose calls' Arrange-flag loads become `li v0,1`). The bullet erase helper's type-3 item (PS2 0x001220A0) launches at 1.0 too (format 1015; run 1 update 5071: BL 1.0, the PS2 0). Motion (BL 0C07BA40, mode byte clear): +0x30 −0x800 a frame while above −3.0, added to +0x28 twice; at counter 0x20 it picks the nearest live player and eases (1/4, |1) toward 7.0 at it; if the player dies it stops and re-targets (0x23). Run 1 update 1566 matches; a merge keeps the survivor's speed (the PS2's set 2.0; format 1007). **Done.** Not done: the 0.75 sine wobble after the script ends (0C238020 ≠ 0).
- **Gaps:**
  - All roses should use the BL score and popup path. High.
  - 7 px/frame homing after 32 frames, gravity −0x800 and terminal velocity −3.0. High.
  - Wobble after the script ends. Medium or high: it moves roses.

## 7. The big "multiplier" numbers
- These are not a score multiplier. They are the rose number popups. [read]
- Pool: 0C3CA708, 256 × 0x1C bytes; count at 0C3CA704; cleared at stage init 0C06C630.
- **Spawner 0C0715D0(x, y, value)** [read], called when a rose's delay expires. Entry layout:
  - +0 state 1, +4 x, +8 y
  - +0xC = 47 frames, +0x10 = 79 (zoom)
  - +0x14 value = the rose's rank part (+0x54), not the score added
  - +0x18 frame counter
- **Updater and drawer 0C06C1E0 (BL-only)** [read]:
  - State 1 lasts 47 frames; state 2 fades for 31 frames (alpha 0x808 × remaining); then the entry is freed. Total about 78 frames.
  - Drifts +0x2000 x and +0x4000 y per frame.
  - Frozen while 0C22E024, 0C29D194 or 0C3C8474 is set.
  - Digit art changes by value: ≤ 99, 100–199, ≥ 200. The value 300 (the rank cap) uses a special set at 0C173E8C. Zoom uses the sine table 0C0C4468.
- Why the numbers are large after bombs and boss kills: many roses spawn at once, and their staggered delays (§6) make the popups ripple. A low rank shows about 255, and the 300 art means the cap. [inferred from the formula]
- Noir: the popup exists (0x001D41C0) but only for boss roses. Timing, art tiers and the 300 art: [unknown] from this pass. **Gap:** extend it to all roses. Medium (visual only).

## 8. XTC score
- Graze routine 0C06EF50 [read]:
  - Score +10 per graze; at rank 0, +110 instead.
  - Quarters at +0x280, capped at 0x9C3C = 39996.
  - Timer +0x284 = 0x80; flag +0x274 |= 0x8000; sound 0x59.
  - XTC feeds roses through +0x58 = quarters >> 3.
- Noir xtc.c / xtc_hud.c: +10/+110 per graze and the cap. **Done.** Noir uses XTC in rose value only for boss roses (see §6).

## 9. Stage-end and boss bonuses
- No separate stage-clear or boss-kill score bonus routine was found in BL. [read: none in the stage-end / boss clear paths read; kill scoring 0C06ECD0/0C06E810/0C06E540 not analysed]
- The boss "bonus" is the rose shower from 0C0BC310, scored per §6.
- Noir: matches for boss roses. **Gap:** none beyond §6. Kill scores: [unknown].

## 10. Extends
- Routine 0C0739E0 [read]:
  - When score ≥ the next threshold (+0x294), the threshold increases by the step 0C2B181C.
  - If lives (+0x25A) ≤ 4: lives +1, sound 0x62, voice 0x9B.
- First threshold comes from setting index 0C234BA8 through table 0C172BCC:
  - 0 = never (0xFFFFFFFF)
  - 1–9 = 10M..90M, every (flag table 0C172C18 = 1)
  - 10–18 = 10M..90M, once (step 1e9)
- Default setting: [unknown]. Same structure as arcade [read].
- Noir: two sources of Arcade's 1,000,000 had to go. A converted replay's start state (tools/mame_to_replay.py)
  came from a PS2 template recording, whose set-up had read Arcade's EXTEND (1M); playback writes it over the player
  at the game's start (rpl.c), so run 1's PS2 had an extend at 1M and two lives at its second death (update
  16498), where BL had none and its death drop (0C075C00) added items 4 and 5 again. The converter now takes BL's
  own lives and next extend (+0x294, 10,000,000 at run 1's start) [read]. For live play, Arcade's extend loader
  0x0013E290 answers 10M first and 10M every in Noir (KURO table, build_ee_hooks.py). BL's default is 10M every
  or 10M once: run 1 never reaches it.

## 11. Score cap
- BL clamps both players' scores to 999,999,999 every frame (0C06CA50, called from 0C06C630). The high-score check uses the same limit (0C06591C). [read]
- Arcade: the high-score check limit is 99,999,999 (0C053F1C); no per-frame clamp was found.
- Noir: the KURO frame branch 0x0012E488 (Arrange's) caps at 999,999,999. **Done.**

## 12. Item drop cycle and enemy drops
- **Cycle selector 0C07CC00 (arcade 0C06B730)** [read]:
  - Kind 0 takes the next entry of the per-mode index 0C28F608 into table 0C189BD0: [0,3,0,3,13] × 4, then [0,3,0,3,4], −1 to restart. Same as arcade.
  - Kind 3 uses the next medal level. Kinds 8–14 become type 1 with subtype kind − 8.
  - **Kind 1:** BL picks the **first weapon not owned**, in order 0C186870 [5,6,2,0,1,4,3]. Once all 7 are owned it picks randomly. Arcade always picks random(7).
  - BL also clears +0x4E.
- **Enemy drop 0C07DCE0 (arcade 0C06CB10)** [read]:
  - Only enemies inside the screen window qualify.
  - An enemy drops if flag 0x4000000 is set, or on every 5th kill (counter 0C297A38 passes 4).
  - **BL extra:** once 7 weapons are owned (0C297498 > 6), every qualifying kill drops.
  - Drops spawn through 0C07CD80 with velocity (2.0, 0).
- Noir: the bl_player weapon list may cover the ordered weapon choice [unknown]. No patch for the every-kill drop rule was seen [inferred]. **Gap:** high, because it changes drops, RNG and score.

## Gap list

| feature | BL | Noir now | gap | priority | where to implement |
|---|---|---|---|---|---|
| Rose score for non-boss roses (bomb, shot cancel, drop) | 10×(rank part + XTC part), no score popup (0C07E440) | Arcade 100/200/400/800 with popup | done (1006) | — | bl_boss_roses.c |
| Rose popup delay and number popup for all roses | delay 1+ord mod((n>>4)\|1); popup of rank part, 47+31 frames | all roses in Noir | done (1006) | — | bl_boss_roses.c |
| Rose motion | frozen until popup; gravity −0x800 to −3.0; after 32 frames homes on nearest player at 7 px/f, 1/4 easing; wobble after script ends | BL motion except the after-script wobble | done (1006) | medium (wobble) | bl_player.c noir_rose_move |
| Item magnet (types 0–6) | not shooting, radius (0x60−speed>>12)<<17 (about 80–124 px), 5 px/f | noir_item_magnet | done | — | — |
| Item side bounce | velocity negated at 372/652 | Arrange path of 0x00132050 | done | — | — |
| Item terminal velocity | −3.0 fixed | Arrange path of the spawners | done | — | — |
| Weapon drop choice | first unowned in [5,6,2,0,1,4,3], then random | the PS2's Arrange rule (0x001306D0, table 0x00213660), gate dropped at 0x00130904 | done (format 1018) | — | — |
| Drop on every kill once 7 weapons owned | yes (0C07DCE0) | the PS2's Arrange rule (0x00130AD0, +0x278 ≥ 7), gate dropped at 0x00130B3C | done (format 1018) | — | — |
| Streak secrets | streaks written, never read | arcade type-0 secret may still read them | possible extra | high only if reachable | KURO: skip the streak check in the type-0 handler |
| Full-medal miss voice | 0xAE/0xB4 chosen by player; random only for 0 or 2 players | random | small | medium (high if the RNG is shared) | PS2 item-removal hook |
| Medal ladder, values, award sounds | same as arcade | arcade | done | — | — |
| XTC graze score and cap | +10/+110, cap 39996 | xtc.c | done | — | — |
| Score cap 999,999,999 | per-frame clamp | KURO 0x0012E488 | done | — | — |
| Extends | table 0C172BCC, max lives 5 | 0x0013E290 answers 10M; start state from BL | done (run 1: 10M first) | low | — |
| Stage-end / boss bonus | none apart from the rose shower | — | none | — | — |
| Kill scoring | not analysed | — | [unknown] | — | follow-up |
