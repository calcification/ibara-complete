# Research tools (lockstep debugging)

Small tools used to find PS2/arcade differences (research/phase49, phase53). None contain ROM data; the ones that read
a ROM or savestate do so at run time, and their output stays outside the repository.

| Tool | Use |
| --- | --- |
| `arc_disasm.py ibara.zip dis OUT` | SH-3 disassembly of the arcade program (one line per 16-bit word) |
| `arc_disasm.py ibara.zip lit A B` | the 32-bit literals between two arcade addresses |
| `ps2_disasm.py STATE.p2s ADDR N` / `find WORD` | EE disassembly from a PCSX2 state, or every word equal to WORD |
| `card_relabel.py IN OUT NAME FORMAT` | relabel a replay on a card to another format (play it under newer rules) |
| `mame_rng_registers.lua` | every arcade RNG draw in one tick, with registers and stack (`REG_TICK`, `DUMP_OUT`) |
| `mame_enemies.lua` | player records and chosen enemy slots per tick (`SLOTS`, `A_FIRST`, `A_LAST`, `DUMP_OUT`) |
| `mame_items.lua`, `mame_shot_list_b.lua` | items, list-B shots and camera per tick |
| `mame_scene_ticks.lua` | scene changes with frame and tick |

The `mame_*.lua` scripts end with `dofile("research/phase53/arcade_gate_match.lua")`, so they take all of its options
(`START_STAGE`, `STAGE_STATE`, `REPLAY`, `GATE_MATCH`, ...) and run from the repository root as the autoboot script.
The arcade gameplay tick (`0x0C21F880`) is the stage update + 1. The PS2's tick for stage update u is u + the tick at
stage entry (8457 for M1 Stage 2).

## Method that found every split so far

1. `compare_stage.py` gives the first differing update and field.
2. If the seed differs: log the arcade's draws in that tick (`mame_rng_registers.lua`) and the PS2's (trace disc
   `--rng-tick T`), align by value, find the extra or missing draw and its caller.
3. Disassemble both callers (`arc_disasm.py`, `ps2_disasm.py`) and dump the objects involved per tick on both sides
   (`mame_enemies.lua`; the trace disc's per-tick dumps listed in `ps2/hooks/rng_arcade.c` under `RNG_ARCADE_TRACE`).
4. Walk back to the first tick where the objects differ. The cause so far has been either a port rule (fix it in
   RNG ARCADE behind a new replay format) or state the stage fixture did not carry (fix the fixture).
