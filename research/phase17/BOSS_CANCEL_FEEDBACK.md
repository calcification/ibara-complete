# Boss bullet-cancel feedback

Noir's boss and midboss hook used to clear the flags of every dangerous
bullet. The bullet disappeared immediately. The hook now uses the
retail PS2 erase helper with selector 0. That helper follows a linked
bullet segment back to its parent before dispatching by bullet type.
The resulting type-5 record stays at the bullet's position, advances
through its erase frames, and expires. It loses the player-hit flag as
soon as the erase starts. The same parts and countdown trigger the clear.

## Arcade comparison

In Black Label, 0x0C0BC310 scans the enemy bullet pool from the last
slot down. On a live root it calls the item constructor 0x0C07CD80 with
type 7, then calls the bullet's erase handler. The routines at
0x0C0BB980 and 0x0C0BB9F0 initialize two versions of the type-5 erase
animation. The arcade erase itself gives no points. The roses it
creates can be collected for score and rank changes.

MAME 0.276, Stage 1, default game settings, invincibility for P1.
With eight dangerous bullets and no existing erase animations or
roses, a probe set the native cancel counter at 0x0C2B07FC to 16.
After one update all eight bullets were harmless type-5 records,
and there were eight type-7 items. The score was still 2,540. The next
update consumed two roses and awarded 40 points. A write tap on P1's
score confirmed two writes at 0x0C07E48E in the rose pickup handler.

The PS2 uses selector 0 at 0x00121FC0 for this visual change, which
dispatches through the retail erase table at 0x00205690 and skips
the item constructor. Porting the arcade boss-clear rose drops,
including how the clear count sets their level, remains a separate
gameplay item.

## PS2 validation

The patched build ran in PCSX2 2.8.2 with the full Black Label zip, in
Noir Stage 1. With eight live bullets on screen, PINE set the
production hook's countdown `bc_left` to 16. All eight slots became
harmless type-5 records, their animation frame indices advanced, and
the slots were released at the end of the animation. The active item
list and score (2,020) matched before and after the conversion. This
test exercised the erase path directly. H23 checks the real midboss
or boss trigger and the presentation on PS2 hardware.

The animations occupy bullet slots until they expire. Hardware replay
checks that include a boss clear should use a recording made with this
build. Replaying a file made before the change through a clear can
change bullet allocation timing.

The 41,572-byte patch rebuilt a disc whose SHA-256 matched the locally
built target `b19a7a719d78e2e7bf634d066c5fd3fb04815d0969701b375f54a310698c2707`.
The patcher, bootstrap, PNACH and relevant EE-hook checks passed.
