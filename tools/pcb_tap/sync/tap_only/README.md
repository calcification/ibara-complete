# Tap without vsync against a capture (work in progress, 2026-12-26)

The first PCB recording has a stick tap but no vsync line. These scripts work out which refresh read each change of the
tap by playing it in MAME and comparing the ship's surroundings with the capture. Recordings, words, holds and pictures
are the user's and are not in the repository.

| Script | Use |
|---|---|
| `ext.py` | capture video to 320x240 gray frames and per-frame differences (`g*.gray`, `g*.diff`) |
| `exact_tap.py` | first solver, one change at a time; the other scripts load its functions |
| `beam.py` | second solver: several input histories at once, scored round the ship only |
| `ship.py`, `shipview.py`, `spikes.py`, `view.py`, `raw.py` | inspection |
| `blink.py` | phase of the HUD's CREDIT / INSERT COIN blink, which fixes the coin's refresh |

They run in a work folder that also holds `cap.mp4`, `run.tap` and the capture's registration (`M.npy`, `lut_0.8_0.6.npy`;
the step that makes those is not included). `PCBSYNC` and `SYNC` are set as in `../README.md`. File names and the tap's
start time in the scripts are those of this one recording. Run one solver at a time: three at once ran out of 15 GB.

## State

- From the coin to about refresh 5500 (66 s) the pictures agree, except for a few objects drawn differently (4862-4938,
  5198-5226, debris from 5500). 57 refreshes lost by the board, 4628-4747, are identified from repeated pictures.
- Slowdown compared over that part: `docs/HANDOFF_PCB_SLOWDOWN_2026-12-26.md` (`own.py`: the refreshes MAME loses itself).
- Past 5500 the ship is followed further, but enemies and explosions begin to differ and the fit is less certain. Not solved.
- Not the cause of the split at 5500: the moment of the coin, the stored pass counter, or where the lost refreshes fall.
  Clearing the boot residue in either depth grid makes the match much worse, so the board has it too.

## Pitfalls

- **A loaded state can lose a refresh** that no straight run loses: the pass counter stays the same at the first step.
  `beam.py` checks and loads again. `exact_tap.py` does not, so its rejected candidates are not proof.
- The first picture after a load is stale.
- Debris over the ship spoils a whole-picture score; hence the window round the ship.
- The read point moved by some 2 ms against the tap near 5500 (`CLK` 1.25 ms before, about -1.5 ms after). Cause unknown.
