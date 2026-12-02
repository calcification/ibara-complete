# Handoff to Claude · Noir boss roses and boss parity

Please prepare the next test build on the Claude integration branch. This handoff is based on `5042054` and contains the analysis and opt-in MAME fixtures. The two release changes for this build are the Noir score popup and mixed rose scoring. The [audit](../research/boss_parity/README.md) has addresses, measurements, and reproduction commands.

## 1. Draw the Noir boss-clear rose popup

The current hooks create native popup records with the right value. In PCSX2 three boss-clear roses each queued 48, but the digits were invisible. Temporarily opening the Arrange flag check at `0x0012E370` showed three yellow **×48** popups. That check encloses the group-20 dispatch at `0x0012E388`, which calls the popup renderer `0x001D3D60` via `0x0012E740`.

Enable the popup draw for Noir's group 20 only. The diagnostic forced the Arrange gate open in RAM; preserve the other branches behind that gate in the release. Verify a normal Noir boss kill on screen and check the Arcade and Arrange paths.

## 2. Match mixed rose merges and keep old replays playable

The fallback is in `ps2/hooks/bl_boss_roses.c`, in `bl_roses_merge`. The port currently clears the boss metadata if the other rose is ordinary. Black Label's merge adds the two stored rank components and the two stored XTC components, raises the native rose level, and keeps the survivor's popup countdown. Preserve each rose's values at its own spawn. The native pickup uses the merged level for rank relief and awards ten times the sum of the two score components.

The [mixed-merge fixture](../research/boss_parity/bl_mixed_roses.lua) passed in both slot orders. A normal bomb rose with rank/XTC components **128/0** merged with a boss-clear rose with **112/22**, yielding a level-1 rose with **240/22**. Verify the expected **2,620** points at pickup and the level-1 rank relief. Include ordinary + ordinary and boss + boss cases as controls. Check which ordinary spawn paths can create type 7 before wiring the metadata, especially a normal bomb.

Gate changes to scoring by the recording's gameplay version. The line at `5042054` uses replay format 12. Preserve the existing pre-format-11 behavior and the old mixed fallback for formats 11 and 12. If the integration branch advances before this lands, use the first version that actually records the new behavior. Verify an old Noir replay that encounters a mixed merge and a new recording of the same case. Check both scores and the end state in `tools/replay_check.py`.

In the controlled two-player PCSX2 run, both ships joined at select. The boss rose used the larger player's XTC at spawn. The native pickup awarded **700 to P2 and 0 to P1**, then **700 to P1 and 0 to P2** on a separate rose. Repeat with a mixed rose and both collector sides.

## Timing findings for later

- **Stage 5.** The discrepancy is in second-form shot contacts. With 412 starting HP and one HP per hit, the seed-1 Black Label run took 3,572 updates and Noir took 3,508. The MAME run had zero held refreshes in that window. After 205 HP, the trace found 76 extra updates with the cooldown available and zero core contacts. Other boss parts took contacts on 10 of those updates. The next measurement is the matching PCSX2 contact trace, including which parts intercept the shot.
- **Stage 6 rose form.** The old 10% result used different pods. The historical matched-pod tests with the piercing correction average 4,171 Noir updates against 4,053 for Black Label. All four Noir runs fall inside the observed arcade range. Keep the current tuning for the rose build.
- **Arcade Stage 6 midboss.** Confirmed the PS2 Arcade path reaches type 69's death handler. Its rank call is Arrange-only. The damage dispatch base is `0x00205D30`; the `harder(0x800)` call at `0x00162FD8` belongs to the separate type-79 rose enemy.

## Build sign-off

Regenerate the release hooks and distribution patches with the pinned toolchain. Compare a direct build and a patched clean ISO using the same ROM input, and publish the test patcher on GitHub for the hardware pass. The most useful hardware checks are a normal Noir boss kill for popup visibility, one mixed rose pickup, and old/new Noir replay playback. The findings above are from PCSX2 and MAME.
