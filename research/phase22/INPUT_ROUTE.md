# Original Ibara Stage 1 input route

This route transfers observed P1 button states from original Arcade Ibara in MAME into retail PS2 Arcade Normal. It starts on the refresh after the first live hostile shot with a controllable player. It contains 300 refreshes of movement and shot, including a six-refresh bomb hold and release. The input index counts video refreshes. Keep ROMs, recordings, savestates and BIOS files local.

## Record and replay in MAME

Check out the [replay toolkit](https://github.com/calcification/ibara-complete/tree/4fab55caf788a52b9f17fe84a8a3ae4049637f72/tools/replay) alongside this checkout. Set `REPLAY_TOOL` to its `replay.py` and `ROM_DIR` to the ROM directory containing your verified parent set `ibara.zip` (U4 CRC `d5fb6657`). Run from this repository's root with one fixed MAME version. The earlier-dodge route starts moving at frame 8. Set `PLAN=research/phase22/stage1_input_route.json` to reproduce the original frame-30 dodge instead. Both use the stock game settings.

```sh
OUT="$(mktemp -d)"
PLAN="${PLAN:-research/phase22/stage1_evade_route.json}"
python3 "$REPLAY_TOOL" mame-plan "$PLAN" "$OUT/route.plan"
for pass in record play-1 play-2; do
    mkdir -p "$OUT/$pass/cfg" "$OUT/$pass/nvram"
    if [ "$pass" = record ]; then
        method=-record
        playback=0
    else
        method=-playback
        playback=1
    fi
    IBARA_PLAN="$OUT/route.plan" IBARA_TRACE="$OUT/$pass/trace.csv" \
    IBARA_DEADLINE="$OUT/$pass/deadline.csv" IBARA_PLAYBACK="$playback" \
      mame ibara -noreadconfig -drc -noplugins -rompath "$ROM_DIR" \
        -cfg_directory "$OUT/$pass/cfg" -nvram_directory "$OUT/$pass/nvram" \
        -nonvram_save -video none -sound none -nothrottle -frameskip 0 \
        -skip_gameinfo -seconds_to_run 90 -input_directory "$OUT" "$method" route.inp \
        -autoboot_delay 0 -autoboot_script research/phase22/cv1000_input_route.lua
done
cmp "$OUT/record/trace.csv" "$OUT/play-1/trace.csv"
cmp "$OUT/record/trace.csv" "$OUT/play-2/trace.csv"
python3 research/phase22/route_to_plan.py "$OUT/play-1/trace.csv" "$OUT/mame-observed.json"
```

Playback reads the native input ports and never drives them from Lua. The deadline file includes the anchor at index zero and the state after each of the 300 sampled refreshes. Summarize it with `python3 research/phase22/summarize_cv1000_deadline.py "$OUT/record/deadline.csv"`. The MAME input file option is `-input_directory`.

## Play the observed route in PCSX2

1. Build the `--capture-route` profile with the MIPS cross toolchain. Enable it alone on a cold boot of the exact retail Japanese ISO in PCSX2 2.8.2. Enable PINE and Input Recording Tools. Disable MTVU.
2. Start Arcade Normal. Pause the emulator at the first live hostile shot while P1 is controllable. Arm the observer while paused with `python3 research/phase22/workload_capture.py arm`, then save the checkpoint.
3. Generate a movie from the observed MAME JSON. Keep the generated movie and its savestate sidecar together.

```sh
python3 "$REPLAY_TOOL" pcsx2-movie "$OUT/mame-observed.json" "$OUT/route.p2m2" \
  --state /path/to/checkpoint.p2s --title Ibara --tail 12
```

4. Use **Tools → Input Recording → Play**, choose the movie, and resume once if paused. After the movie ends and pauses again, export with `python3 research/phase22/workload_capture.py export "$OUT/ps2-1.csv" --route`. Repeat from the same movie and sidecar, export `ps2-2.csv`, and compare.
5. Verify the button sequence and compare game state. Use the default PS2 button mapping. The verifier finds the input offset, checks advancing-frame cadence, then compares post-update state. It uses `raw_pad_buttons` because gameplay can clear `held_buttons` while the ship is unavailable.

```sh
cmp "$OUT/ps2-1.csv" "$OUT/ps2-2.csv"
python3 research/phase22/verify_input_route.py "$OUT/play-1/trace.csv" "$OUT/ps2-1.csv"
```

Build command for step 1:

```sh
python3 research/phase22/build_slowdown.py /path/to/retail.iso \
  --capture-route --output /path/to/pcsx2/cheats
```

The recorder preserves retail timing and records advancing Stage 1 samples through respawn, including raw pad input, player flags, score and object counts. It is a research profile for the baseline. For a run with real holds, an arcade PCB trace or an instrumented cadence trace must also label those held refreshes.

## Measured results

MAME 0.276 recorded each route once and played its native INP twice with byte-identical input and gameplay CSVs. PCSX2 2.8.2 played each movie twice with byte-identical 312-row captures. Both routes matched all 300 observed button states at PS2 row offset one. The PS2 samples game state before processing the recorded input, so the state comparison uses the following row. Reported frames are zero-based.

| Stage 1 route | First position difference | First score difference | Final score, MAME / PS2 | Held refreshes, MAME / PS2 |
| --- | --- | --- | --- | --- |
| Frame-30 dodge | 30 | 24 | 8,150 / 4,340 | 0 / 0 |
| Frame-8 dodge | All 300 positions matched | 12 | 6,860 / 9,230 | 0 / 0 |

In the first route the PS2 ship becomes unhittable just before the first move. In the earlier-dodge route the bullet counts first differ at frame 47 despite identical movement. Both emulators registered the bomb button in both routes, but neither had full bomb stock at the scripted press. A charged-bomb and bullet-cancellation comparison needs a separate route.

The dense Stage 6 fixture gave 600 updates in 600 refreshes in two identical MAME 0.276 runs (`IBARA_SIDE=1 IBARA_CPU_ONLY=1 IBARA_RANK=0 IBARA_POST_RELEASE=600`). The existing MAME 0.289 run of that fixture gave 600 updates in 800 refreshes. Pin the MAME build in comparisons. Use the Stage 1 route to validate input transfer and the Stage 6 fixture to validate the presence of holds before scoring a slowdown model.

## Physical PCB follow-up

Use the [PCB tap procedure](../../tools/pcb_tap/README.md) to capture input and video from power-on on original Ibara. Match the settings and boot-to-start timing in MAME, then align the Stage 1 window on the first live hostile shot. Start with the quiet Stage 1 route to check input and capture alignment. Follow with a dense route captured on the PCB and score the held refreshes against that run in each emulator. The hardware tap and slowdown accuracy against the PCB still need validation.
