# Phase 43 — Input lag: PS2 vs MAME vs PCB (Claude, 27 November 2026, in progress)

## Method

A/B from one savestate: run A with no new input, run B with a direction held from frame 1 on. The game is
deterministic, so the screens match until the input shows; the first differing displayed frame gives the lag.
"Lag N" below: the input is held from frame 1 and frame N + 1 is the first changed frame.

## MAME (Black Label, ibarablk)

`mame_lag_ab.lua`, stage-6 checkpoint, shot held, P1 Right: frames 1–3 identical, frame 4 differs, so **3 frames**
in MAME's CV1000 model. The real board can differ (MAME's video timing is a model): the PCB tap kit can measure it
the same way (the Pico presses the input, the capture finds the changed frame).

## PS2 (PCSX2, Noir)

`pcsx2_lag_instrumentation.diff` (local PCSX2 build, research only): `LAG_AT` / `LAG_BIT` press a pad bit from a
given EE vsync after launch, at the emulated pad response (so the game's whole pad path through the IOP is
measured); `LAG_HASH` logs, per presented frame, a hash of both display circuits' framebuffers (software renderer)
tagged with the EE vsync number of that frame (passed through the MTGS vsync packet). `pcsx2_lag_ab.sh` boots
PCSX2 straight from a savestate (Noir stage 1, current patched ISO).

* Two runs without input: identical on every frame (one display circuit has a one-byte difference on some frames,
  ignored).
* The game ignores the pad for ~380 vsyncs after a savestate load (presses at 200 and 210 both first showed at
  379): measure after that.
* Right pressed from EE vsync 500: first changed presented frame 503. From 510: 513. **3 frames**, as in MAME.

PCSX2's pad and display timing are themselves models; the host's presentation (and the user's display chain) adds
to both systems equally and is not counted here.

## So far

| System | Input to first changed frame |
|---|---:|
| MAME (Black Label) | 3 |
| PS2 (PCSX2, Noir) | 3 |
| PCB | to measure (tap kit) |

The PS2 port does not add internal frames compared with MAME's model. Reducing below 3 would make it faster than
MAME's arcade model; whether that matches the real board waits for the PCB measurement.

## Camera measurement: real PS2 vs PCB (14 December 2026)

Two 240 fps phone videos (iPhone slow motion), same CRT, no scaler, monitor rotated. The user taps the Shot button
from above with the thumb; the camera sees the pad and the screen.

* **Press**: the camera frame where the thumb covers half of the tapped button's visible colour (a pixel count of
  that button's colour, which collapses over 2–3 frames). This is slightly before the switch closes.
* **Reaction**: the first camera frame showing the shot's muzzle flash or new shots at the ship. The CRT beam
  crosses the (rotated) picture once every 4 camera frames, so the ship's spot is redrawn once per 4 camera frames;
  each reading is exact to about one game frame (4 camera frames).
* One camera frame = 1/240 s = 4.17 ms; one game frame = 4 camera frames.

| Video | Pad | Taps used | Press → shot on screen (camera frames) | Mean |
|---|---|---|---|---|
| PS2 console (IMG_7422) | Saturn-style pad | 5 | 22, 20, 18, 18, 19–23 | ≈ 20 = 83 ms ≈ 4.9 game frames |
| PCB (IMG_7426) | Neo Geo-style pad | 8 | 14, 15, 14, 14, 11, 13, 11, 13 | ≈ 13 = 55 ms ≈ 3.3 game frames |

Taps left out: PS2 885 (no shot appeared), PS2 1523/1572 (slow-motion ramp at the end of the clip), PCB 2490 and
2904 (flash hidden by an explosion and score text), PCB taps before frame 2000 (thumb hovering, not tapping).

**The real PS2 is about 7 camera frames ≈ 28 ms ≈ 1.5–2 game frames slower than the PCB.** The PCB's 3.3 fits the
3 internal frames MAME measures plus the half-frame average wait for the next input read and the ship's position in
the scan. PCSX2 measures the PS2 port at the same 3 internal frames (pad bit pressed at the emulated pad), so the
extra time is outside what PCSX2 models: the pad or adapter, the real SIO/libpad timing, or the console's video
output. Not yet separated; the pads also differ between the two videos.
