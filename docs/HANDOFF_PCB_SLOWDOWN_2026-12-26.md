# PCB slowdown, session 1 (tap without vsync): first 66 seconds (2026-12-26)

The first recording has the stick but no vsync. Its inputs were placed by comparing MAME with the capture
(`tools/pcb_tap/sync/tap_only/`). The game is followed from the coin to refresh 5490, 66 s; past that it is **not solved**.
The PS2 trace disc plays those inputs with the same seed, score, ship, enemies, bullets and rank as the arcade program
over all 3,447 updates. (`compare.txt` shows a first difference in the item pool at update 817, not looked into.)

## Lost refreshes, ticks 326-3767

| | Lost | At the board's places | Elsewhere |
|---|---|---|---|
| Board | 57 | | |
| MAME `-drc` | 50 | 50 | 0 |
| PS2, SLOWDOWN ARCADE | 49 | 46 | 3 (ticks 1187, 1190, 1194) |

- All the board's lost refreshes are in the first big Stage 1 explosion, ticks 2962-3025 (refreshes 4627-4746): half
  speed for some 1.8 s. MAME and the PS2 start on the same update.
- The board stays slow a little longer: MAME and the PS2 miss most of the tail, ticks 3008-3025. The PS2's cost for its
  11 missed updates is 15.11-16.56 ms, just under where it holds.
- The three extra PS2 holds have costs of 16.73-17.18 ms.
- Session 2 went the other way (board 9, MAME 5, PS2 28), so one moved deadline does not fit both. **Nothing was retuned.**

## Limits

- The board's lost refreshes come from repeated pictures in the capture, and are confirmed by the pictures agreeing after
  the explosion with exactly those 57 forced.
- Some objects are drawn differently from the board at 4862-4938 and 5198-5226, after the slowdown. The cause is unknown; no
  other reading of the inputs from 4752 on removes the first.
- `tap_only/own.py` gives the same 50 for MAME with the inputs given pass by pass.
