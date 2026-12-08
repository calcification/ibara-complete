# Ibara (arcade, 2005) vs Ibara Kuro Black Label (arcade, 2006, `ibarablk`): differences found on the web

Research date: 2026-12-08. Network note: in this session WebFetch could not resolve shmups.system11.org, shmups.wiki,
en.wikipedia.org, cave.co.jp or world-of-arcades.net, so those pages were read only through search-engine summaries
(less reliable, flagged "via search summary"). GitHub was reachable.

## Key source (highest value)

**INH "THE LUNATIC - Ibara" Insanity DVD booklet (2006), English translation** in the ibara360 repo:
https://github.com/PaulAtreides67/ibara360/blob/main/tools/book/ibarabook_en.txt
(ibara360 `tools/book/ibarabook_en.txt`)
- Lines 379-640: "IBARA: GAME SYSTEM" (original). Lines 705-1005: "IBARA KURO BLACK LABEL: GAME SYSTEM" and
  "VIDEO COMMENTARY" (BL), written as a list of changes from Ibara. This is a 2006 strategy publication; treat as
  **stated by source**. Below, "[BOOK]" = this source. Translation by a third party (fan/AI), so wording may differ
  slightly from the Japanese.
- Other ibara360 files: README.md and PATCH_NOTES.md (https://github.com/PaulAtreides67/ibara360), and
  https://github.com/PaulAtreides67/ibara-mame-gadgets (src/gadgets.lua: RAM maps for ibara / ibarablk, BGM ids).
  "[I360]".

Confidence tags: **S** = stated by source; **S-weak** = stated only by a forum/review summary; **I** = inferred by me;
**?** = unknown / not found.

---

## 1. Controls

| | Ibara | Black Label | Src |
|---|---|---|---|
| Buttons | 1 stick + 2 buttons: A = shot (hold for full auto shot + options), B = bomb / hold for Hadou Gun | 1 stick + **4 buttons**: A = shot (hold = "super-rapid fire", **slows ship**, options **auto-search enemies**), B = bomb / Hadou input, **C = full-auto shot**, **D = switch equipped option among stocked options** | S [BOOK l.709-717] |
| A-hold in Ibara | locks options' direction (all options face up with stick neutral etc.) | A-hold makes options home/search; options direction no longer the Ibara mechanics | S [BOOK l.485, 717] |
| Full-auto button | none (mash rate learned: auto-fire rate while holding A rises to match your mashing; resets on death) | C button full auto (JP Wikipedia: full-auto button added in BL, not present in PS2 Arrange) | S [BOOK l.436]; S-weak (ja.wikipedia via search) |
| Hitbox display | - | Holding A shows the ship's hitbox (HG101) | S-weak (hardcoregaming101.net/ibara via search) |

## 2. Ships and types

- **Same two ships, same performance**: "The 1P ship from Ibara, Silister Similis, and the 2P ship, Dio Spirossi,
  perform exactly as they did in Ibara." New **fighter select screen** at game start: either ship on either side, type
  chosen on that screen with no button-hold commands. Ships are now coloured by side: **red on 1P, blue on 2P**. S [BOOK l.719-723]
  - Contradiction: some forum summaries say Dio Spirossi is "exclusive to Black Label"; this is false per BOOK (it is
    Ibara's 2P ship). JP Wikipedia (via search) says the ship hitbox was made **smaller only in BL**; BOOK does not say
    so (BOOK says *enemy bullet* hitboxes are smaller, see 6). Treat player-hitbox change as **?**.
- Types (same in both games, from BOOK's Ibara section l.421-430): typeA (Start): normal speed; typeB (A+Start):
  slower; typeC (B+Start): faster; typeD (A+B+Start): faster. Shot/bomb variants: B: 1P straighter shot, straighter bomb;
  2P shot narrows, bomb fires opposite to stick. C: 1P fewer streams with piercing centre, homing bomb; 2P narrower shot,
  all-direction bomb. D: 1P straighter still; 2P wide 3-way; bomb = huge lingering blast in front. In BL these are
  picked on the select screen. S. No extra/"expert" type found in either game. ?
- In BL the Dio Spirossi pulls in items from a **wider range** than Silister Similis (when not shooting). S [BOOK l.904]
- Ibara: 1P options lean with the stick up to 90 deg; 2P lean opposite up to ~140 deg; options could be "fixed in
  place" per type. BL: **options no longer differ between ships**; Gatling leans with the stick, Napalm leans opposite.
  S [BOOK l.411, 740]

## 3. Shot

- Ibara: shot level max 6; small shot items needed per level: 1,2,3,4,5; large item = +1 level; **Special Power-Up**
  requires 5 small shot items in a row. S [BOOK l.432-449]
- BL: **no special condition for the Special Power-Up**: keep collecting shot items and it powers up all the way to
  it. S [BOOK l.728]
- BL: while not shooting, ship **magnetises items** within a range (Dio Spirossi wider). Absent in Ibara and in PS2
  Arrange. S [BOOK l.728; ja.wikipedia via search]. BL released items bounce off screen edges instead of flying off. S [BOOK l.885]
- BL ground items also follow the magnet. S [I360 PATCH_NOTES 1.06 fix line]

## 4. Options

- Ibara: each option item = 1 option (left/right/rear by touch side), max 3, can be mixed kinds; 7 kinds (Machine gun,
  5-way, Gatling, Homing, Rocket, Burner, Napalm); Rocket/Burner/Napalm are "special hit" (enemies worth less);
  4 **Special Formations** (Wide, Search, Rolling, Back) triggered by 5-in-a-row item conditions. S [BOOK l.485-529]
- BL: **one option item gives all 3 options** (of that kind). A different kind goes into **stock**; D button switches
  between stocked kinds (weapon bar at bottom of screen). **Special Formations removed.** Once **every kind** is
  collected, every small air enemy destroyed drops an item (item order effectively always cycling at full speed), and
  enemies that drop a small bomb item when bombed always drop one however destroyed. Earliest full set: Homing from the
  stage 3 boss. Stage 6 stone statues destroyed by a normal bomb hit drop the missing options one by one. S [BOOK l.736-740, 935, 1000]
- On death (BL): all stocked options are released as items and the equipped option disappears. S [BOOK l.883]

## 5. Bombs / Hadou Gun / invincibility

- Ibara: start with 20 small bomb stock; small item +1 small; 40 small = 1 large; large item +1 large; max **4 large
  and 40 small**. Bomb uses 1 large if available, else a weaker bomb scaled by small stock. Death: +20 small stock.
  S [BOOK l.465-470, 626]
- BL: on respawn the refill is **1 large stock instead of 20 small**. S [BOOK l.883]. (Max stock change: ? not stated.)
- Hadou Gun, Ibara: hold B (uses 1 large), aim grid, release fires; bursts only on high-durability enemies; rear
  shockwave = normal bomb hit and turns bullets into roses. S [BOOK l.477-483]
- Hadou Gun, BL: rear shockwave **still cancels bullets but no longer makes roses**; bullets cancelled by the **tip**
  of the shot become **medals**. Now **bursts on low-durability enemies too**. S [BOOK l.730-734]
- "Invincibility effect" (aura flash; bomb-strength hit, cancels bullets into roses; NOT real invincibility): Ibara
  triggers on bomb, starting Hadou aim, and ship changes (option pickup/change, shot power-up, large stock formed,
  special formation). S [BOOK l.451-463]. BL: still exists on bomb and starting Hadou aim (used for XTC tricks). S [BOOK l.925]
- Bomb invincibility length (frames): ? not found. Auto-bomb: no evidence in either arcade game. ?
- Trick (both): starting Hadou aim spends the large stock but holding the aim without firing lets you hold one more
  large stock than normal. S [BOOK l.672, 994]

## 6. Enemy bullets, visuals

- BL **enemy bullet hitboxes are much smaller** than Ibara's (Ibara's were almost the size of the graphics). Large
  needle bullet = 3 hitboxes; stage 4/5 boss white stick missiles = 4 hitboxes; paired-looking needles (stage 1 opening
  small enemies, bosses' rotating turrets) = 1 hitbox; **breakable bullets** can't be grazed or converted. S [BOOK l.939-954]
- BL uses its **own bullet art** (different from Ibara's purple+blue normal / purple+red Harder palette). S [I360
  PATCH_NOTES 1.05: "Black Label uses its own bullet art"]. Forum: "new (more visible) bullet patterns". S-weak (cave-stg guide via search). Exact colours: ?
- HUD: **rank gauge at top centre** (colour runs green at low rank to **flashing red at max**), **boss life bars**,
  **weapon (option stock) bar at bottom**. S-weak (cave-stg guide / arcadefever / nicole.express via search); rank gauge S [BOOK l.881]
- Grazing field drawn around the ship in the rank gauge's colour; XTC number shown above the ship. S [BOOK l.866, 864]
- Some enemy layouts changed (e.g. first half of stage 5); "overall increase in firepower, ours and the enemies',
  particularly the Guardians (bosses)". S-weak (cave-stg guide; arcadefever.blogspot.com 2006 via search)
- Final boss's second form (summons a small enemy) also performs a direct barrage in BL. S-weak (system11 t=12945 via search)

## 7. Game modes / loops

- Ibara: Normal; **Harder** (Up+Start; whole game at higher rank, some bullets red, some different music);
  **Extended** (Down+Start; 2 loops, 2nd loop higher rank). S [BOOK l.383-392]
- BL: Harder and Extended modes **dropped**; single loop. S-weak (cavedb.com review via search). No BL second loop found.
- True last boss: Ibara's stage 6 boss is Dr. Teresa Rose (machine "Ambridge Rose"); BOOK refers to her as "the true
  boss" and BGM "Mother Teresa" is listed as "True Last Boss" on soundtrack listings. Conditions for a separate true
  boss: **not found for either game** ?.

## 8. Rank

- Ibara, what rank changes: enemy/part durability up, time between enemy shots shorter, stage 4 boss burner angle,
  stage 6 boss Rose Bud count, small-air-enemy wave interval shorter, item fall speed faster, stage 5 boss rocket speed.
  Raised by: time, pressing A, firing, bombing, firing Hadou, picking up items, point-blanking, killing stage 6 Rose Buds.
  Lowered only by: **losing a life** (fewer lives left = bigger drop). Rank hidden. S [BOOK l.598-622]
- BL: **visible rank gauge** at top of screen. Rank moves "much more actively"; **high-value medals make it shoot up**;
  can be lowered by **collecting roses** as well as dying. S [BOOK l.879-881]
- BL numbers (forum): a 100-pt medal adds almost no rank, a **10,000-pt medal ~10-15% of the bar**; destroying
  **boss parts** raises rank a lot; **dying resets rank to 0**; picking up small bomb items raises it a little
  (BOOK l.962). Hadou hits on bosses usually max it. Rank can go from min to max "in seconds". S-weak (system11 ST thread
  t=16111 / cave-stg guide / en.wikipedia via search); small bomb item S [BOOK]
- BL rank affects number of enemy bullets (higher rank = more bullets) and the graze range. S [BOOK l.918]; S-weak (arcadefever)
- BL rank peaks (gauge MAX) come about every 1-2 minutes. S-weak (ja.wikipedia via search)
- Reports of rank dropping to zero after a boss phase (stage 2 boss) exist but conflict. ?

## 9. Scoring

### Ibara (base, for comparison) [BOOK l.531-640]
- Enemy base score: separate shot vs bomb values (bomb usually higher). Hit points: 10 pts per shot hit; continuous
  attacks 10 pts every 2 frames. Graze: 10 pts every 2 frames per bullet grazed.
- Medals: 19 levels: 100,200,...,1000, 2000,...,10000. Miss one -> back to 100 (chain survives while a medal is on
  screen; level only rises if all collected before next appears).
- Air enemy item order: (small shot, medal, small shot, medal, machine gun) x4, small shot, medal, small shot, medal,
  large shot, repeat. Small air enemies drop 1 item per 5 kills, every kill if "normal bomb hit".
- Roses: Opal 100, Garnet 200, Sapphire 400, Ruby 800; two of the same kind merge into the next kind.
- Item at MAX: small shot 100, large shot 1000, small bomb 500, large bomb 5000, option 10000.
- Extends: **1,000,000 then every 1,000,000** (factory); 1UP item from stage 4 mid-boss (Kronenbourg) by destroying
  both wing-tip turret bases then the body.

### Black Label
- **Baradise system** (名称 「薔薇DIEす」, new name in BL): a bullet-cancel (bomb, or destroying certain enemies/
  breakable objects, or boss/mid-boss form change) turns every bullet into one Opal Rose. **Opal Rose base = 10 pts**
  (vs 100 in Ibara). Points per rose = **(rank gauge multiplier 1-300 + floor(XTC/2) 0-4999) x rose points**; only the
  rank multiplier is shown on screen. Roses are **auto-collected**; merging still occurs but values add so total is
  unchanged (merged rose value doubles). S [BOOK l.742-753, 912-914]
- Max multiplier x300 only at max (flashing red) rank. S-weak (cave-stg guide)
- Bullet-cancelling enemies: every mid-boss and boss (incl. form changes), stage 1 large buildings, stage 2 medium tanks. S [BOOK l.868-877]
- **XTC ("eXtreme Terror Count")**: while you have options and hold A, grazing raises the XTC (max **9999**). It decays
  if you don't graze for **~3.5 s**; wiped by bombing or starting Hadou aim (but the invincibility effect of that
  action happens before the wipe, so its cancels still get XTC); firing Hadou, collecting roses or dying do not wipe it.
  Graze range grows with rank (small range even at rank 0). S [BOOK l.862-866, 923-929]
- Graze points in BL scale with the number of bullets inside the graze range; XTC does **not** affect graze points;
  raising XTC by 1000 at max rank ~ 450,000 pts. S [BOOK l.918-920]
- Both maxed: one big cancel can be worth ~13,000,000. S [BOOK l.910]
- Medals: count for less than in Ibara but still matter; value ladder in BL: ? (not restated; INFER same 100-10000 ladder).
  Hadou tip turns bullets into medals. Limit on number of items/bullets on screen. S [BOOK l.933-937, 976]
- Extends: **every 10,000,000** (Ibara: every 1,000,000). S [BOOK l.887-889]
- Score scale: BL top runs ~200,000,000 (2006); Ibara ~30,000,000. S [BOOK l.1808, 1443]
- Stage-end / boss-kill bonus differences: ? (none described).

## 10. Death

- Ibara: drop 1 large shot item + all options as items, shot -1 level, +20 small bombs; death blast ("death bomber")
  damages enemies; at 0 lives extra items released before continue screen. S [BOOK l.624-630]
- BL: all stocked options released, equipped option lost, respawn with 1 large bomb; items bounce off screen edges;
  rank resets/drops; XTC survives. S [BOOK l.883-885, 927]

## 11. Audio

- BL's **only new piece of music is the fighter (weapon) select theme** ("Weapon Select"); the rest are Ibara's tracks.
  S [BOOK l.1149]
- But some stages use different Ibara tracks: e.g. **stage 1 uses a song that was only in Ibara's Harder/Extended
  modes** (likely "Bonds of Steel", the Stage 1 Round 2 / staff roll song - I). Forum: "Some of the background music
  tracks are different." S-weak (cavedb.com review; arcadefever via search). Consistent with [I360] gadgets.lua, where
  the BL BGM name table excludes ids 15/16 ("Show Time", Ibara stage 1) (I). Full per-stage BL mapping: ? (could be read
  from ibarablk RAM 0x0C3C4018 BGM id).
- Ibara track names (ids from [I360]): Show Time (st1), Like a Rolling Stone (st2), Endress Train (st3), Sky High (st4),
  Robot No28 (st5), Rose Garden (st6), Guardian Angel (boss), Rose of Zeal (last boss), Mother Teresa (true last boss),
  Bonds of Steel (st1 round 2 / staff roll), Air Pollution (st4 round 2), The Family's Work (st5 round 2).
- Voice samples differences: ? not found.

## 12. Misc

- BL release 2006-02-10 (master ver. 2006/02/06), limited distribution; location test Akihabara 2006-02-03. S
- PS2 Ibara Arrange mode = "prototype BL", but lacks BL's full-auto button and item magnet; forum warns IKBL is
  fundamentally different from Arrange. S-weak (ja.wikipedia; system11 t=7661)
- [I360] RAM maps (ibarablk): rank 0x0C297A3C, score 0x0C29D468, medal 0x0C3C53E0, bgm 0x0C3C4018, player 0x0C29D1D8,
  XTC offsets in player record 0x270/0x277/0x280/0x284/0x289. Ibara: rank 0x0C27DFF8, score 0x0C283A04. Useful to
  verify any of the above against MAME.

## Unknowns (not found)
Bomb invincibility frames; max bomb stock in BL; exact BL medal ladder and medal-rank increments; BL bullet colour
values; per-stage BL BGM mapping; voice differences; name entry/continue UI differences; stage-clear bonuses;
true-last-boss condition.
