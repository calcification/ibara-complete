# Auto Bomb investigation

The proposed CONFIG option gives each mode an optional automatic bomb
on a hit that would cost a life. An activation consumes the hit
player's entire bomb and fragment stock. The other player's stock
is separate.

## Native paths

The bullet collision pass calls the player-hit routine from
0x0012A8E4. Enemy contact calls the same routine from 0x0012AB7C.
Both calls pass the player side in a0 and follow the existing
invulnerability check. The probe hooks these two sites, which are
shared by Arcade, Arrange, and Noir.

The normal bomb input routine starts at 0x0013AFC0. It can fire a
partial bomb when there are fragments and no full bomb. A full bomb
sets the power field to 40. The probe invokes that routine on a
normal release, regardless of how long the player's bomb button was
held. After launching the bomb, the probe clears the whole stock
and grants 20 game updates of protection during the bomb's startup. Empty stock, a full
projectile pool, the opening, load waits, and attract mode fall
through to the existing hit handler.

The probe uses the original mode's bomb routines, so the chosen ship
and mode determine the attack. Arcade's existing rank cost and
Arrange and Noir's existing bomb rules apply.

## CONFIG and replay integration

- Default to OFF and store an independent value for each mode.
- Place AUTO BOMB before EXIT. The shared Arcade/Noir label table has
  space through row 11 at 0x002A924C. With RANK GAUGE enabled, Arcade
  can use row 10 for AUTO BOMB and 11 for EXIT. Noir can use rows 9 and
  10 because its menu omits SLOWDOWN. Arrange has its own injected
  label and help tables, with its current EXIT at row 7.
- Store the chosen mode's setting in new replays, apply it before
  gameplay, and restore the live value when playback ends. Older
  recordings should play with the feature off.

## Reproducing the prototype

The source-only builder uses the user's clean Japanese disc and the
MIPS cross toolchain. Include the full zip to exercise Noir with its
regular launch screen.

    python3 research/phase48/build_probe.py 'Ibara (Japan).iso' probe.iso \
      --symbols probe.json --bl-rom ibarablk.zip

The probe defaults to off. In PCSX2 set `auto_bomb_probe_on` from the
symbol map to 1 via PINE. At an exposed hit in Stage 1, inspect the
hit player's lives (record offset +0x25A), full bombs (+0x25D), and
fragments (+0x25E). The six log words at `auto_bomb_probe_log` are
rescue count, last rescued side, pre-hit bombs and fragments,
the power byte after the native call, and fall-through hit count. Keep the diagnostic ISO and
the symbol map local.

## PCSX2 results

PCSX2 2.8.2 ran the probe through the normal menu in each mode. The
test placed a live enemy bullet at the player's position and enabled
the option for that collision. All three activations spawned the
native type-9 bomb flash, cleared both inventory counters, and kept
the player's life. The core game logic continued.

| Mode | Full bombs and fragments before | Inventory afterward | Lives before and after |
| --- | --- | --- | --- |
| Arcade | 2 bombs, 17 fragments | 0, 0 | 2 → 2 |
| Arrange | 0 bombs, 19 fragments | 0, 0 | 1 → 1 |
| Noir | 3 bombs, 27 fragments | 0, 0 | 2 → 2 |

With protection expired, a second Noir collision at zero stock
reached the native hit handler. These tests covered bullet hits.
Enemy contact goes through the second hook site and remains a
separate runtime check. The CONFIG row and replay setting are still
implementation work.

## K71 integration

ARCADE, ARRANGE, and NOIR each have an AUTO BOMB row in CONFIG. All
three start OFF on a card without settings. Changes save through the
existing replay memory-card API to `BISLPM-66301KURO/AUTOBOMB.DAT`.
The option stays active for the session if the card is absent or a
write fails.

With the option ON, either a bullet hit or an enemy collision can
launch the player's native bomb and clear that player's full bombs
and fragments. Fragments alone can launch a partial bomb. An empty
stock still takes the hit. Format 6 replays carry the recording's
Auto Bomb setting. Formats 2–5 play with it off. Playback leaves the
live CONFIG value and its card file alone.

PCSX2 2.8.2 verified the three CONFIG rows, persistence across a
reboot, and memory-card consistency. The retail save was unchanged
byte for byte. A controlled Noir Stage 1 enemy collision preserved
both lives and drained 2 bombs and 17 fragments. A Noir Stage 1
recording contained one bullet rescue and one enemy-contact rescue.
Playback with the live option OFF reproduced both rescues and
matched all 1,251 updates in the replay trace, including pool hashes
and end state. A format 5 two-player Noir replay with a late join
matched all 1,240 updates with the live option ON and zero rescues.
See H28 for the original-hardware check.
