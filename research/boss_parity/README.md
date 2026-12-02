# Boss timing and boss-clear rose audit

The comparison uses MAME 0.276 with the original `ibara` set for Arcade Mode and `ibarablk` for Noir. The PCSX2 2.8.2
rank and popup runs booted the Noir-capable disc built from Claude's `5042054` checkout. Stage 5 used the opt-in
`BL_DAMAGE_AUDIT` and `BL_DAMAGE_AUDIT_MATCH_PODS` payload. All emulator instructions and injected data below are
diagnostics.

## Stage 6 rose form

The approximately 10% gap is the [Phase 33](../phase33/README.md) comparison of 3,663 PS2 updates with 4,053
MAME frames. The runs held the same shot level but used different pods. The PS2 used kind-10 piercing pods and
let their shots continue through another target after a hit. Black Label's shot loop stops after a damage call.
[Phase 37](../phase37/README.md#matched-pods-bl_force_pod_weapon6-weapon-6-three-pods-of-kind-12-as-the-bl-run)
measured both changes. With the K60 piercing correction and weapon 6 plus three kind-12 pods on both sides,
Noir averaged **4,171** over four seeds against Black Label's **4,053** over 17, or **2.9% longer**. All four
Noir results were inside Black Label's 3,272–4,716 range. The unmodified rose attack with the matched pods averaged
3,403 in the same PS2 trials. Keep the existing barrage and burst-size changes and the piercing correction.
This is a re-evaluation of the existing controlled runs. Repeat on the current production build if a newer
parity claim is required.

## Stage 5 damage cadence

The [Phase 38](../phase38/README.md) gap reproduces. Both sides start with **412 HP**, use weapon 6 and three
kind-12 pods, hold shot with a fixed player position, and use stored rank `0x800000` and shot level 2. MAME resumes a
natural Stage 5 checkpoint. PCSX2 enters Stage 5 at TOP in Arcade Practice with the Black Label gameplay payload,
equips the verified loadout and seeds at update 2,000. The fixture observed zero loadout mismatches in 12,060
updates. Seeds choose repeats independently within each game.

| Endpoint relative to the first 412-HP sample | Black Label seed 1 | Noir seed 1 |
| --- | ---: | ---: |
| First HP loss | 527 | 556 |
| Reaches 206 HP | 1,758 | 1,788 |
| First loss after the 206-HP plateau | 2,266 | 2,280 |
| Reaches zero HP | 3,572 | 3,508 |

The arcade run took 3,572 gameplay updates and 3,572 refreshes, with no holds inside this window. The seed 2 and
8 retraces also had no holds and reached zero in 3,565 and 3,571 respectively. PS2 HP was sampled every four
game updates, which can shift a landmark by up to three updates.

Both games lost **one HP per observed hit**. Before the 206-HP plateau both lost about one HP every six updates.
Noir first loses HP later and is still 14 updates behind at 205 HP. From 205 to zero, Noir takes 1,228 updates
while Black Label takes 1,306 (seed 1), 1,299 (seed 2) and 1,305 (seed 8). The gap comes from the hit cadence after
the form change.

A repeat with positions put P1 at the same `(66, 480)` in both engines. Through most of the second form, the core
stayed at `(235.125, 512)` in Black Label and `(235.375, 512)` in Noir. The Black Label interpreter reproduced
the seed-1 HP trace. Its contact and HP-write taps accounted for all 412 one-HP hits. After HP 205, the
native six-update damage interval leaves 76 extra updates waiting for contact. On every one of those 76 updates
the two shot collision paths registered **zero contacts with the core**. Other type-65 parts took contacts on
10 of those updates (subtypes 10 and 19). The measured difference is in getting shots to the core, upstream of
the damage calculation. The reason for the different contact rates between engines is still open.

To reproduce the arcade trace, create the natural checkpoints via [Phase 34](../phase34/README.md) and resume
`stage-5.sta` with `STAGE=6 BOSSTYPE=65 SEED=1 TRACE_LOADOUT=1 TRACE_CLOCK=1` using that phase's `bl_boss.lua`.
`TRACE_CLOCK=1` samples every refresh and adds the Black Label gameplay clock at `0x0C2380B0` and positions alongside
the existing columns. Use a MAME stop time later than the restored checkpoint if setting one from the command line.
To reproduce the contact trace, run with `-nodrc`, set `CONTACT_OUT` to an existing directory, and set
`CONTACT_START=7500` to arm the taps before the first hit. In `core-writes.txt`, each core HP decrement
records the refresh index. For each consecutive decrement after reaching 205 HP, check `contacts.txt` for a
`C` record for type 65 subtype 0 from six updates after the first decrement up to the next decrement.

## Arcade Stage 6 midboss rank

The [handoff's dispatch table base](https://github.com/calcification/ibara-complete/blob/5042054/research/phase50/README.md)
is off by ten entries. The damage routine at `0x00127A98–0x00127AB4` loads the enemy type from `+4` and calls
`*(0x00205D30 + 4 * type)` after reducing HP to zero.

| Type | Death table entry | Handler | Rank behavior |
| --- | --- | --- | --- |
| 69, Stage 6 midboss | `0x00205E44` | `0x00185740` | `0x00185A8C` is behind the Arrange flag at `0x00185A58–0x00185A60` |
| 79, rose enemy | `0x00205E6C` | `0x00162FB0` | Its subtype-0 path calls `harder(0x800)` at `0x00162FD8` |

On PS2 Arcade NORMAL with RANK ARCADE active, the test changed the next playlist entry after the opening to Garden
and aligned the stage byte to 7. Type 69 appeared at tick 6,744 with 149 HP. The fixture set the main part to one
HP and held shot. At tick 6,788 the native type-69 death path ran, with Arrange zero and the type-79 rank call
counter still zero. In base MAME the Stage 6 fixture likewise spawned type 69 at tick 5,820 and no `0x800` event was
observed through its assisted exit. The PS2 reaches the midboss but its rank call is Arrange-only. Whether Arcade
can trigger the separate type-79 rank call is a different question.

## Noir boss-clear roses

### Popup

On the production disc three live roots became three boss-clear roses and produced three native popup records
with value 48. The digits were absent from the screen. The renderer at `0x001D3D60` is called by `0x0012E740`
only through the Arrange gate at `0x0012E370` and the group-20 check at `0x0012E388`. Opening the first gate in
RAM for the test produced three visible yellow **×48** popups. A release fix can enable that draw for Noir's
group 20 while preserving the rest of the Arrange gate. A global `li v0,1` at the gate was only the diagnostic.

### Mixed merges

Black Label does **not** fall back to another scoring path. In the controlled arcade test, a normal tapped bomb
made a level-0 rose with rank component 128. The native boss clear, armed for one update at a different stored
rank, made a level-0 rose with rank component 112. Co-locating the two records made one level-1 rose with rank
component **240** in both slot orders. In the nonzero-XTC repeat, the ordinary and boss components were 0 and 22
respectively. The survivor kept all **22** units in both slot orders. SH-3 code at
`0x0C07D532–0x0C07D552` clears the absorbed record and sums both the rank component at `+0x54` and XTC at
`+0x58`. The survivor retains its own popup countdown at `+0x5C`.

Match that rule in Noir using the stored components of **both** roses. Do not recompute from the current rank or
throw away the boss-clear metadata on a mixed merge. Production currently does the latter in `bl_roses_merge`.
Track the two components at ordinary rose creation so a future merge can use them. Preserve subtype-based rank
relief, and check the replay version before shipping a scoring change.

Run the controlled mixed-merge fixture from the repository root with a fresh MAME profile.

```sh
OUT=cancel.log END=1400 mame ibarablk -rompath ROMS -nodrc -nothrottle \
  -video none -sound none -nonvram_save -skip_gameinfo -autoboot_delay 0 \
  -autoboot_script research/boss_parity/bl_mixed_roses.lua -seconds_to_run 90
```

### Two players

Both controllers joined at the Noir ship-select screen and both ships were active in Stage 1. The fixture set
the stored rank to `0xD00000` and the players' XTC quarter counters to 80 (20 displayed) and 176 (44 displayed).
It armed a one-update boss clear, then placed one resulting rose at each ship in separate pickups. The expected
award is `(48 + 22) × 10 = 700` to the collector. Wrapping the native dispatched call at table entry
`0x0020BF7C` isolated the score changes from other scoring during the same update.

| Collector | P1 score delta within pickup | P2 score delta within pickup |
| --- | ---: | ---: |
| P2 | 0 | 700 |
| P1 | 700 | 0 |

The lower-XTC player gets the same award on pickup, since the rose uses the larger active player's XTC at spawn
time. The test covers two-player boss-clear pickups in PCSX2 and uses controlled rose coordinates.
