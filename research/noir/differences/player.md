# Black Label: player side (static reading)

Sources: BL recompiled SH-3 code (gen/ibarablk_drc, `blk_f_0CXXXXXX`), arcade (gen/ibara_drc), Arrange (gen/ibaraarr_drc plus record names in arrange_patch.c), Noir hooks (ps2/hooks/*.c, scripts/build_ee_hooks.py), and earlier notes (research/phase16, phase36-41, replay_late, research/noir).
Confidence tags: [read] = read in code; [inferred] = deduced; [unknown] = not checked.
BL P1 record is 0C29D1D8 with stride 0x2A0. Arcade P1 is 0C283794 with stride 0x280. PS2 uses stride 0x290.
Data tables in BL ROM (0C17xxxx/0C18xxxx) could not be read statically, because the program in U4 is compressed. Table *contents* are therefore not given; table addresses are.

---

## 1. Per-frame player order
BL 0C075AA0 (play state, BL only) [read]:
- Invincibility +0x288 counts down. The blink colour comes from 0C17F4F4.
- +0xC holds the frame counter mod 4.
- Each frame then runs, in order: move (0C073260), shot input (0C0734D0), weapon change, bomb/Hadou trigger (0C073600).
- Noir: the PS2 retail order is assumed to be the same [unknown]. Order matters for sync only if the hooks reorder anything; none do.

## 2. Ship speed and movement
BL 0C073260 (arcade 0C0621D0) [read]:
- Speed is set at respawn from table 0C1740D0[ship&7] into +0x18 and +0x1C.
- Diagonal speed uses cos(0x40) through 0C069B20.
- Clamps: x from 0x100000 to 0x1300000; y relative to the camera 0C3C4048.
- **New in BL:** +0x271 is a slow-down counter. While the shot is held (+0x270 == 8) it counts up to 4, otherwise it counts down to 0. Speed is multiplied by (1 − n/10), so the ship slows to 60% within 4 frames of auto-fire starting and recovers over 4 frames after release. The arcade has no such slowdown.
- Arrange: arr_move has no slowdown [inferred from the record list; not re-read].
- Noir: **done** (run 1, updates 148-600 match in x and y). The PS2 move routine 0x0013B510 has the same rule on its Arrange path (counter $gp-28064 from the held-frame counter $gp-28068, which noir_shot_input keeps; the same rounding as BL). KURO words: 0x0013B548 (take the Arrange path); the diagonals' angle 0x30 + 0x10 × Arrange flag (×0.83, ibara's) → 0x40 (×0.707, BL's 0C069B20(0x40)) at 0x0013B690/724/7B8/848 and 0x0013B6E8/77C/80C/89C. rng_arcade.c's ibara-only "Left step at full speed" stays off in Noir: BL's Left step 0C073190 moves by its argument, the slowed speed.
- Start y: BL 469 vs PS2 480 (research/noir run 0). **wrong**, high.

## 3. Shot input, fire rate, shot cap
Shot input, BL 0C0734D0 [read]:
- Sets +0x25F = 0. No shots while the select flag 0C3C86AC is set.
- Held counter +0x270 runs 0..8 and resets on release.
- A press, or held bit 0x40 while held < 8, fires when the cooldown +0x262 is 0, then sets the cooldown to 2.
- At held = 8, +0x261 counts and the ship fires every 2nd frame.
- **No rank call.** Arcade 0C0623D0 calls harder(16) per press.

Shot spawner, BL 0C073830 (arcade 0C0627D0) [read]:
- Slot cap: 10 when both players are in, **32 when held > 7, otherwise 16**.
- Pattern table 0C17F388[ship&7][shot level].
- **One random() call per shot.** The shot +0xC is random plus a base, and the angle comes from 0C17E28E[r/5].
- Held = 8 multiplies shot speed by 1.5.
- Pool 0C2A6D9C, 0x680 per side, record size 0x34.
- Arcade: same random per shot, plus harder(10n) and caps of 10/16.

Noir:
- Held fire every 2 frames (0x0013B310), done.
- No per-shot rank (0x0013ADE4, 0x0013B410), done.
- Shot cap: BL 0C073830 gives one player 32 slots once +0x270 > 7 (held 8 frames), 16 before; 10 with two players. Done (format 1017): KURO words at 0x0013AD14..0x0013AD28 pick 16 or 32 from the held-frame counter $gp-28068 [measured, run 1 update 72,677: a tapped volley with 16 shots live, which BL refused].
- RNG per shot: kept as in retail [inferred]. Sync depends on the same number of shots being spawned.

## 4. Shot levels, P items, shot damage
- Shot level +0x25B goes −1 on death in both BL respawn and arcade [read].
- Small P raises the level to a maximum of 6, and the secret is removed (Noir K06, done).
- Fragment rank (0x0012F4A8) and item rank are patched in Noir (done).
- Piercing shots stop at the first part hit (K60, 0x0012B5B4), done.
- Damage per shot comes from 0C17F388 (unread). Phase 38 boss times match within 1.6%, so damage is close [inferred].

## 5. Options (pods)

Data layout [read]:
- Pod records: 0C2974C8 + side*0x90, stride 0x30, 3 pods.
- Pod kind = 2*weapon | side, stored on the record and in +0x26C..0x26E.
- Pod count is +0x289.
- Pod formation modes +0x269..0x26B come from 0C17F51B[w*12 + pod*4] via 0C077140.

Movement and aim, BL 0C0779B0 [read]:
- Mode 3 and mode 4 set fixed target angles from 0C182816 / 0C182810.
- Mode 2 copies the stick direction.
- Otherwise the target angle comes from table 0C182834 (selected by ship bit 2 and pod index), indexed by stick direction (+0x24C & 0xF), and is written to pod +0x26.
- Turning towards the target:
  - Gap > 0x100: step of ((gap − 0x100) >> 4) | 1, which is 1/16 of the gap.
  - Gap ≤ 0x100: step of 1.
  - For pods whose mode is non-zero and not aiming, the step runs only on frames where 0C2B039C & 1 is set, so every other frame.
- Held = 8 (auto-fire): calls 0C0769D0 to pick a target. If the result is ≤ 0xBF, it calls atan2 0C068E60 from the pod to the enemy (enemy pool 0C286578, stride 0xB4) and stores the angle.
- **Noir (format 1007):** the PS2's aim path (pod mode 1, 0x00134344) keeps the target with no enemy in reach (it set 0), and an aiming pod turns only when the frame counter is even (bl_player.c noir_pod_turn_gate). Run 1 update 1638. 
- **Noir (format 1010):** BL's whole pod turn replaces the PS2's 0x00134250 (bl_player.c noir_pod_turn): BL's codes by weapon (bl_pod_formation, used only there: the PS2's own +0x26A bytes are untouched), code 2 the formation row's first entry, 3 / 4 the fixed angles, the others the row by stick (set by code & 1, the shot press freezing them); every code aims at held = 8; steps of 1 for code 0 and aiming pods (aiming on even frames only), eased (distance >> 4) | 1 otherwise. BL's formation, turn-count and fixed-angle tables have the PS2's values (read from both in RAM), so the routine reads the PS2's. Run 1 update 1762 (shot released: BL's MG pods eased back to 0, the PS2's stick formation turned to 448 / 0 / 384). This also gives the homing idle headings below without bl_homing_idle.
- These match the phase16 findings (±1 per frame, every other frame, and 1/16 of the gap).
- Homing idle (no target) is 288/224, with the centre pod opposite the stick (phase36/39).

Gaining pods: pickup 0C07D100 [read]:
- With 0 pods: creates all 3 pods of the item's weapon, sets count = 3 and +0x26F = w, and sets the formation via 0C077140.
- If the weapon is not yet in stock, it is added to the stock and the global count 0C297498 goes up.
- A weapon already owned gives score (0C07D2E0) and harder(0x80000) through 0C071C90.
- A pickup never changes the current weapon while pods exist.
- The item becomes a popup (type 8). Sound 0x5F.
- Arrange arr_item1 is the same, but with per-side stock.

Losing pods [read]: all pods are lost on death. Respawn sets kinds to 0xFF and count to 0. Arrange restores pods; BL does not.

Pod fire:
- Piercing hit (BL 0C072F50, list-B shot hit by kind): a piercing shot (+0 bit 0x800000) slows by (speed − 0x4000) / 4 and its velocity is recomputed; Ibara's 0C065C80 (PS2 0x0013BC90) leaves it. **Noir (format 1011):** bl_player.c noir_pierce_hit. Run 1 update 2573.
- Pod shot pool 0C2380D0, 0x9C0 per side = 3 × 16 slots × 0x34. Update in 0C075DC0.
- Pod dispatch is BL 0C18270C vs PS2 0x002102D0 (phase16).
- No rank calls (Noir nops the seven sites, done).

Noir:
- pod_mode_entry (0x001342D8): aims while held = 8, done.
- bl_homing_idle (0x00134368), K61, done.
- Sparks forced onto the Arrange path, done.
- bl_pod_formation[7][3] in bl_player.c: Noir's pod turn reads it (format 1010); it is not copied into the PS2's +0x26A bytes (BL_POD_FORMATION), whose meaning for the PS2's other pod code differs.
- Remaining measured gaps: homing launches −19.7% and 5-way −11.9% (phase40/41), from slot residence and spark slots. **wrong**, high.
- Target cursor 0x00338B98 must be in the replay start state (replay_late/POD_CONTACT.md).

## 6. Weapon stock and weapon change
BL weapon change [read]:
- Newly pressed bit 0x80 at +0x24E, and the global count 0C297498 must be > 1.
- Next weapon: 0C17F4FC[w*4+3], repeated until stock 0C22E028[next] != 0.
- Resets the 3 pod records (kind, +0x8, +0xC, +0x2A, +0x2B = 0) and reloads the formation from 0C17F51B.
- Sound 0x4A; +0x272 = 4.
- **The stock is one global array shared by both players.**

Noir:
- Arrange per-player stock at +0x270..0x278. Next table 0x00212FD0 = [1,4,0,5,3,6,2]. Change bit 0x40 (K04). Formation-change button off (0x001399A0). Done.
- GAP: the stock is per player, not shared. **wrong** in 2P only. Medium, since replays are 1P.

## 7. Bombs
BL trigger 0C073600 (arcade 0C062550) [read]:
- Charge +0x268 counts while bomb (+0x24C & 0x20) is held. It returns early if the charge > 15, or if bombs and fragments are both 0.
- A bomb fires on release (+0x252 bit 0x20) while the charge ≤ 15.
- A full fragment gauge (40) is spent first, otherwise one bomb.
- With 0 bombs, the fragments are spent as partial power (+0x266 = fragment count).
- Full power is 40. +0x286 = 1.
- Calls 0C07B620, a voice from 0C17E288[side], and a per-ship jump on +4 & 7.
- Arcade: same structure plus harder() calls.

Bomb stock:
- Maximum is 4 (respawn clamp) [read].
- Bombs per ship: Noir K26, done.
- Noir BL_SHIP_PATCHES skip harder() on bombing, done.

Bomb length and invincibility:
- Protection lasts while the bomb object is alive (power +0x266 decays). The exact length is in the per-ship handlers, which were not read [unknown].
- XTC wipe happens 16 frames after the power drops (xtc.c).

## 8. Hadou cannon
- Triggered when charge = 16 (bomb held 16 frames). It costs a full gauge or one bomb [read].
- BL 0C078E40 [read]:
  - Allocates 21 slots in pool 0C229004 (stride 0x50, 0x2800 per side). **If allocation fails, the charge resets and nothing fires.**
  - Creates 5 piercing records (flags 0xC0800000), +0x2C = 0x40000, +0x4A = 20. Sound 0x55.
- Update 0C078F70 [read]: sound 0x56, **random(0x5F) ×8 per call** (uses the RNG), and +0x268 resets at the end.
- No rank effect is seen in the trigger. Arcade adds harder() [read].
- Cancel items: Noir patches 0x0012AE50/70 (done).
- GAP: the RNG count in the Hadou update must match the PS2 [unknown]. The allocation-failure path should be checked. Medium.

## 9. Auto-bomb
- BL: no auto-bomb found. The death entry 0C077190 goes straight to dying [read].
- Noir auto_bomb.c is an optional extra (option bits 0/1/2):
  - Hooks the contact calls (0x0012AB7C, ...).
  - Forces a release, calls rpl_bomb_trigger, then sets bombs = 0 and fragments = 0, so it spends the whole stock.
- GAP: **not BL**. It must be off in BL/Noir replays that are compared against BL. High if it is on.

## 10. Death
Death entry 0C077190 [read]:
- If already dying, or lives == 7 (invincible flag), it sets +0x288 = 16 and returns.
- Otherwise: state |= 0x10, flags set as in arcade, voice 0x58.

Dying 0C077230 [read]:
- Runs the drops, the explosion 0C0BD6F0, voice 0x47 and sound 0x80.
- 0C079FE0 spawns 128 blast records (flags 0xCC808000).

Death drops 0C075C00 (arcade 0C0649F0) [read]:
- y is clamped to 0x1740000..0x28C0000.
- **2 RNG calls per item**: random(0x20000) + 0x58000, and (random(0x180) − 0xC0) << 8.
- Always drops item type 4.
- In 1P: one item from 0C17F56C[w*8] for each owned weapon other than the current one.
- If no weapon was dropped, also drops type 0xD.
- If lives == 0, also drops types 4 and 5.
- Arcade instead drops 4 + 0xD always, one item per option slot, and 4/5/1 in some cases.
- Arrange arr_death_drops differs too (option restore).

What is lost: all pods; the whole weapon stock in 1P; one shot level. Medals are not touched in the player code read [inferred].

Hit and graze, 0C06EF50 [read]:
- A real hit erases the bullet even while invincible (0C0BC240).

Noir (format 1017) [measured, run 1 update 5664]:
- The PS2's state-0x14 handler `0x00139050` and drop routine `0x00139260` take their Arrange path: drops at once,
  the same order and the same 2 draws per item as 0C075C00 (owned = +0x271..+0x277, current +0x270). The Arcade path
  first plays a 90-frame explosion (a raw draw each odd frame) and drops Ibara's set.
- Respawn: BL sets rank to the cap (0C06D2FC; 0C3C86AC is set in play). That is the Arrange path of `0x00138F60`
  (`0x00338EB4 = 0x00338EAC`); the Arcade path calls `0x00129DC0` instead. Noir takes the Arrange path.

GAP:
- Stock clearing and pod loss after the drops are unverified.

## 11. Respawn, lives, continue
Ship pick: Black Label has no button-combo pick. The original's 0C05AFF0 sets the ship from the buttons held at Start, at a
continue and at a join. Its counterpart here, 0C06CFF0 (from 0C06A7A0, 0C06DAB0, 0C06DF00), writes the ship word +0x04 only in
the attract demo (random type and kind); respawn 0C06D170 only reads it for the speed [read]. In MAME, with shot, bomb or both
held through every death and continue, the word never changed: 6 continues on player 1, 3 on player 2 [measured]. So
Noir has no FIGHTER TYPE option; Arcade and Arrange do (ps2/hooks/arcade_ship.c).

Respawn BL 0C06D170 (arcade 0C05B260, Arrange 0C7C03D4) [read]:
- x = 0xFFD00000. Pods cleared; shot level −1; cooldown +0x262 = 6.
- **+40 fragments on respawn**: this gives +1 bomb, or a full gauge if bombs = 4. Arcade gives +20 fragments; Arrange gives +1 bomb.
- In 1P the stock and the count 0C297498 are cleared. +0x26F = 0xFF.
- **Invincibility 240 frames** (arcade 240).
- If the select flag is set, rank = 0C237C0C.
- It also clears +0x270..+0x272 (the held-frame and slow-down counters) [measured, run 1 update 21,266: the ship moved 2.0 after a respawn where BL moved 2.5]. Done (format 1017): the PS2 spawn's store at 0x0012D55C goes through `bl_respawn_clear`, which zeroes 0x00338F4C and 0x00338F50.
- A continue (and a join) also runs 0C06D170, so it sets rank to the cap too [measured, run 1 update 27,894: 0xAC9EFF -> 0xFFFFFF]. Done (format 1017): the PS2 set-up's spawn (join_pieces, rng_arcade.c) sets rank to the cap in Noir.
- Extends were not read [unknown]. Lives are at +0x25A.
- Done (format 1009): the PS2 spawn 0x0012D520 adds 40 pieces in Noir (`addiu v1,v1,20` at 0x0012D5E0 -> 40), as BL. The same spawn starts a game, so a Noir game starts with 1 bomb and 0 pieces, as BL measured in MAME (run 1: the first bomb, about update 1500, has power 40; the PS2 had 0 bombs and 31 pieces, so its power-31 bomb ran its shots 36 frames short and split the run at update 1668). A Noir replay's start record takes BL's +0x25B..+0x25E (the same offsets on both).
- GAP: Noir's stock clear and pod loss on respawn are unverified. High.

## 12. XTC graze
BL hit/graze 0C06EF50 [read]:
- One side per call, side = (tick halfword at 0C2380B2 + 1) & 1.
- The graze box applies when held > 4 and pod count != 0, expanded by rank × held.
- On graze: effect, score +10 (or +110 at rank 0), quarters +0x280 (capped at 39996).
- When quarters & 3 == 0: timer +0x284 = 0x80 and the popup position is saved.
- Sound 0x59.
- **Enemy contact** (0C06ECD0) with the graze box plays sound 0x59 only, **with no points**.
- Arcade gives a plain +10 graze.
- The XTC timer runs inside the counter's draw 0C071110. 0C076EF0 calls it only for a player whose +0x00 has 0x40000000, so while the player is out after a death the counter keeps its value and the timer stands. 0C071110 skips the decrement while the byte 0C22E024 is set, and does nothing while the shown value is 0. Noir: done (format 1028, xtc.c). In r5 (update 6278), BL's player 2 died with 0x7D left and kept 31 XTC through its 60 frames out; the PS2 wiped it during the respawn, and a rose built after it paid 15 units fewer. [measured]
- Bullet boxes: BL reads only each box's offsets from the bullet's list and uses half size 1.0 (the PS2's Arcade path uses the list's sizes, its Arrange path 1.0 at y − 1.0).
- Player hit box: BL's box lists (0C17E12C by ship, animation and frame) hold one hit box for every ship and frame, half 1.0 × 1.0 at x + 2.0. The PS2's lists (0x00211B60) hold half 2.0 × 1.0 at x + 2.0 for ships 0–3 and x − 2.0 for ships 4–7. The graze box, 14 × 19 at the centre, is the same in both. Noir: `noir_graze` uses BL's hit box (format 1014). Run 1 update 4587: a bullet was 0.95 from the PS2's box and 4.95 from BL's. [measured]
- A non-graze box touch: 0C0BC240(side, slot, 0), then unless +0x288 is set 0C077190(side) and the pass ends (PS2 0x00121FC0 / +0x27A / 0x00139750).
- Noir: **done** (run 1, 1500 updates match). `noir_graze` (ps2/hooks/xtc.c) replaces the PS2's 0x0012A680 through a KURO `j`; the PS2's pass gave a plain +10 for any graze-box touch, unconditionally (run 1 update 751). xtc.c's own graze test is skipped in Noir.

Noir xtc.c:
- Formula and constants match.
- Side alternation is its own toggle (xtc.side), **not tied to the tick parity**.
- The retail +10 graze at 0x0012A92C (bullet) and 0x0012ABD8 (enemy contact) is unreachable in Noir: both sit in 0x0012A680, which `noir_graze_entry` replaces. BL scores grazes only through XTC, and gives nothing for enemy contact.
- GAP: XTC parity must follow game tick + 1. **wrong**, high.

---

## Gap list

| feature | BL | Noir now | gap | priority | where to implement |
|---|---|---|---|---|---|
| Retail graze score | none outside XTC; enemy contact 0 pts | both +10 adds are in 0x0012A680, replaced whole by `noir_graze_entry` | done | — | — |
| XTC side parity | (tick+1)&1 from 0C2380B2 | own toggle in xtc.c | wrong | high | xtc.c xtc_frame: derive side from game tick |
| Ship slowdown while auto-firing | +0x271 ramp 0..4, speed × (1−n/10); diagonals ×0.707 | Arrange path of 0x0013B510 via KURO | done | — | — |
| Shot slot cap | 16 tapping, 32 held, 10 in 2P | the same (0x0013AD14..0x0013AD28, held-frame counter) | done (format 1017) | — | — |
| Pod formation per weapon | 0C17F51B via 0C077140 | the pod turn reads it (format 1010) | done for turning | — | other pod code still reads the PS2's bytes |
| Pod fire volume (homing, 5-way) | reference | −19.7% / −11.9% | wrong | high | pod slot residence and spark slots (phase40/41) |
| Death: pods/stock lost, weapon drops | all pods lost; 1P stock cleared; other weapons dropped; 2 RNG per item | unverified (Arrange restores pods) | unknown | high | PS2 death-drop and respawn hooks (arr_death_drops / arr_respawn equivalents) |
| Respawn bomb gain | +40 fragments (+1 bomb, max 4) | +40 (format 1009) | done | — | — |
| Start y | 469 | 480 | wrong | high | respawn / stage-start hook |
| RNG cadence | seed every 2 updates; RNG per shot, per drop, Hadou ×8 | per update | wrong | high | RNG hook (research/noir) |
| Auto-bomb | not in BL | option, spends all stock | extra | high if on | auto_bomb.c: force off in BL replays |
| Hadou alloc-fail reset, RNG ×8 | read | unverified | unknown | medium | Hadou routine |
| Shared weapon stock (2P) | global 0C22E028 | per player | wrong | medium | weapon stock hooks |
| Held fire, no rank on shots/pods/bombs, pod aim, homing idle, piercing, shot levels, sparks | read | done | done | – | – |
| Extends / continue | not read | – | unknown | medium | – |
