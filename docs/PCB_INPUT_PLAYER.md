# PCB input player: feeding the Ibara board a recorded input sequence

A Raspberry Pi Pico presses the board's controls itself, one frame at a time, from a file made from a MAME run. The
original Ibara resets its random seed at every game start, so from the coin on the board plays the same game as MAME
did, until the first frame where the board's slowdown differs from MAME's. That frame is the measurement.

Files: `pcb_player/main.py` (Pico firmware, MicroPython), `tools/pcb_inputs.py` (MAME log to `inputs.bin`),
`tools/arcade_sync.lua` with `PADLOG=` (the MAME log).

## How it works

* Every JAMMA control input is a line the board pulls up to +5 V; a pressed switch connects it to ground. The player
  does the same through an **open-collector buffer** (74LS07): it can only pull a line to ground or let go, never
  drive voltage into the board, and it works in parallel with your own joystick and buttons.
* The Pico counts frames from the board's **video sync** (JAMMA pin P) and changes the pressed lines once per frame.
* Press **GO** while the board shows the title or attract: the first frame after it is frame 0, the coin. Start
  follows 60 frames later, then the recorded game.

## Parts

| Part | Qty | Notes |
| --- | ---: | --- |
| Raspberry Pi Pico (or Pico W / Pico H) | 1 | Pico H has the headers already soldered |
| SN74LS07N (hex buffer, open collector, DIP-14) | 2 | 9 controls need 9 of the 12 channels. Not the 74HC07: it will not accept the Pico's 3.3 V as high at 5 V |
| 100 nF ceramic capacitor | 2 | one across each 74LS07's power pins |
| 2.2 kΩ and 3.3 kΩ resistors | 1 each | sync level shifter (5 V to 3.0 V) |
| Momentary push button | 1 | GO |
| JAMMA extender (male-female) or JAMMA fingerboard with screw terminals | 1 | goes between your harness and the board, so nothing on the board or harness is cut |
| Breadboard or perfboard, hookup wire, micro-USB cable | | |

Alternative to the 74LS07: one NPN transistor (2N3904) per control, 1 kΩ from the Pico pin to the base, 10 kΩ base
to ground, emitter to ground, collector to the control line. Then set `DRIVE_LOW = False` in `main.py` (a pressed
control is a high Pico pin).

## JAMMA pins used

Standard JAMMA. The edge has numbered contacts on the parts (component) side and lettered ones on the solder side.
**Check against your board's manual or with a multimeter before connecting anything**, and never connect to +12 V
(pin 6 / F) or −5 V (pin 5 / E).

| Signal | Pin |
| --- | --- |
| GND | 1, 2, 27, 28 (parts), A, B, e, f (solder) |
| +5 V | 3, 4 (parts), C, D (solder) |
| Composite video sync | **P** (solder) |
| Coin 1 | 16 (parts) |
| 1P Start | 17 (parts) |
| 1P Up / Down / Left / Right | 18 / 19 / 20 / 21 (parts) |
| 1P Button 1 / 2 / 3 | 22 / 23 / 24 (parts) |

## Wiring

```
                         +5V (JAMMA 3)                       +5V (JAMMA 3)
                             |                                   |
                       pin14 +-----+                       pin14 +-----+
  Pico GP2 (Up)    --> 1  1A |     | 1Y 2  --> JAMMA 18   GP8 (B3)    --> 1  1A |     | 1Y 2  --> JAMMA 24
  Pico GP3 (Down)  --> 3  2A |     | 2Y 4  --> JAMMA 19   GP9 (Start) --> 3  2A |     | 2Y 4  --> JAMMA 17
  Pico GP4 (Left)  --> 5  3A | U1  | 3Y 6  --> JAMMA 20   GP10 (Coin) --> 5  3A | U2  | 3Y 6  --> JAMMA 16
  Pico GP5 (Right) --> 9  4A |74LS | 4Y 8  --> JAMMA 21         +5V  --> 9  4A |74LS | 4Y 8  (unused)
  Pico GP6 (B1)    --> 11 5A | 07  | 5Y 10 --> JAMMA 22         +5V  --> 11 5A | 07  | 5Y 10 (unused)
  Pico GP7 (B2)    --> 13 6A |     | 6Y 12 --> JAMMA 23         +5V  --> 13 6A |     | 6Y 12 (unused)
                        pin7 +-----+                          pin7 +-----+
                             |                                     |
                         GND (JAMMA 1)                         GND (JAMMA 1)
  100 nF from pin 14 to pin 7 on each chip, as close to the chip as you can.

  Sync:   JAMMA P --[2.2 kΩ]--+-- Pico GP14
                              |
                           [3.3 kΩ]
                              |
                             GND

  GO:     Pico GP15 --[button]-- GND
  Ground: Pico GND (any GND pin, e.g. pin 38) -- JAMMA GND (pin 1)
  Power:  the Pico runs from its USB cable. Do not connect JAMMA +5 V to the Pico.
```

The 74LS07 outputs connect to the same lines as your joystick and buttons (on the extender or fingerboard), so you
can still play by hand. Pin numbers on the chip: pin 1 is next to the notch, counting down one side and back up the
other.

## Bring-up, one step at a time

Do every wiring change with the cabinet off.

1. **Flash MicroPython.** Hold BOOTSEL on the Pico, plug in USB, and copy the Raspberry Pi Pico MicroPython `.uf2`
   (micropython.org, "Raspberry Pi Pico") onto the drive that appears. Install Thonny (thonny.org); it shows the
   Pico's serial output.
2. **Sync only.** Wire only GND and the sync divider (no 74LS07 outputs to the board yet). Set `MODE = "sync"` in
   `main.py`, save it to the Pico from Thonny, power the cabinet. Thonny should print about 59.9–60.0 Hz every
   second. "no sync" means the sync wire, the divider, or a board that puts separate H/V sync elsewhere: try
   `SYNC = "vsync"` with a vertical-sync signal, and tell me what you see.
3. **Check the buffers off the board.** Power the 74LS07s from the extender's +5 V and GND but leave their outputs
   unconnected. With `MODE = "coin"`, a multimeter on U2 pin 6 reads about 5 V through a 10 kΩ resistor to +5 V and
   drops to 0 V for a moment when you press GO.
4. **Coin only.** Connect just U2 pin 6 to JAMMA 16. `MODE = "coin"`, press GO on the title screen: one credit.
5. **Everything.** Connect the other outputs. Before a long run, put the board's settings back to the factory
   defaults in its test menu: MAME's runs start from fresh NVRAM, and a different difficulty, life count or extend
   setting is a different game.

## Making an input file

From a PS2 Arcade replay (or any input list), run the original Ibara in MAME with nothing written into the game, and
log the controls per frame:

```sh
python3 tools/replay_inputs.py CARD_OR_REPLAY.DAT out/          # out/<name>.txt
REPLAY=out/<name>.txt OUT=arcade.txt PADLOG=padlog.txt INJECT=0 \
  cv1k ibara -rompath ROMS -nothrottle -video none -sound none -skip_gameinfo -noreadconfig \
  -cfg_directory FRESH_CFG -nvram_directory FRESH_NVRAM -nonvram_save -autoboot_delay 0 \
  -autoboot_script tools/arcade_sync.lua
python3 tools/pcb_inputs.py padlog.txt inputs.bin                  # refuses a run that wrote into the game
```

Copy `inputs.bin` next to `main.py` on the Pico, set `MODE = "play"`, and press GO on the board's title screen.
Keep `arcade.txt`: it is the MAME side of the comparison (the refresh column says on which frame each game update
ran).

## What to record

Capture the board's video at 60 fps from the moment you press GO (a capture card is best; a phone at 60 fps works
for a first look). Watch for the first moment the board and MAME disagree: a shot, an enemy or the player in another
place. Send me the capture and the `inputs.bin` you used; the frame where they part is the first point where the
board's slowdown (or its input timing) differs from MAME's.

## Known limits

* MAME's input timing within a frame is a model. If the board reads its controls at a different point in the frame,
  the first difference may come from input timing rather than slowdown; a run that only holds shot and moves slowly
  separates the two.
* Player 2 is not wired yet (the file format has room for it).
* Black Label (`ibarablk`) needs the same tools pointed at `mame_replay.lua`; not done yet.
