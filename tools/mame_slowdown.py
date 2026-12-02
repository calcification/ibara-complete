#!/usr/bin/env python3
"""Play every Noir replay on a PS2 memory card in MAME's Black Label (ibarablk) and report where the arcade slows down.

    python3 tools/mame_slowdown.py CARD.(ps2|mc2) --mame PATH/TO/mame --rompath ROMS OUT_DIR [--invincible]

For each replay: tools/replay_inputs.py writes its inputs, tools/mame_replay.lua plays them in MAME one recorded
update per Black Label game update (never per frame, so slowdown cannot shift them), and this script summarises the
CSV: refreshes, held refreshes (refreshes without a game update: slowdown), and the slowest stretches. Files per
replay in OUT_DIR: <folder>.txt (inputs), .csv (update, refresh, held), .csv.events (sequence, deaths, checkpoints),
.summary.txt.

Use MAME built from master at the commit pinned in docs/MAME_REFERENCE.md: it has the CV1000 CPU, cache and blitter
timing that measured closest to a real board; 0.289 and earlier releases lack it. The arcade game drifts from the
PS2 run where a random choice differs; --invincible keeps the arcade player alive so the same inputs keep driving the
fight (deaths are still logged). Only Noir replays are played: Arcade and Arrange have no Black Label counterpart.
"""
import argparse
import csv
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mc_read import Card, add_ecc  # noqa: E402
import replay_inputs  # noqa: E402

WINDOW = 60  # updates per slowdown window (one second of gameplay)


def summarise(rows, events):
    updates = len(rows)
    refreshes = rows[-1][1] + 1 if rows else 0
    held = sum(h for _u, _r, h in rows)
    windows = []
    for start in range(0, updates, WINDOW):
        chunk = rows[start:start + WINDOW]
        windows.append((sum(h for _u, _r, h in chunk), start, start + len(chunk) - 1))
    windows.sort(reverse=True)
    lines = [f"updates {updates}, refreshes {refreshes}, held refreshes {held} "
             f"({100 * held / max(refreshes, 1):.1f}% of refreshes)",
             f"slowest {WINDOW}-update windows (held refreshes, updates):"]
    lines += [f"  {h:4d}  {a}-{b}" for h, a, b in windows[:10] if h]
    lines += ["events:"] + [f"  {e}" for e in events]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("card", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--mame", required=True, help="MAME executable (master build, docs/MAME_REFERENCE.md)")
    ap.add_argument("--rompath", required=True, help="folder holding ibarablk.zip")
    ap.add_argument("--invincible", action="store_true", help="keep the arcade players invincible while feeding")
    ap.add_argument("--timeout", type=int, default=3600, help="seconds per replay")
    args = ap.parse_args()
    raw = args.card.read_bytes()
    if len(raw) == 8 * 1024 * 1024:
        raw = add_ecc(raw)
    args.out.mkdir(parents=True, exist_ok=True)
    replay_inputs.export(Card(raw), args.out)
    inputs = sorted(args.out.glob("BISLPM-66301RN*.txt"))
    inputs = [p for p in inputs if not p.name.endswith((".summary.txt",))]
    if not inputs:
        print("no Noir replays on the card")
        return 1
    for txt in inputs:
        csv_path = args.out / (txt.stem + ".csv")
        env = dict(os.environ, REPLAY=str(txt), OUT=str(csv_path), INVINCIBLE="1" if args.invincible else "0")
        with tempfile.TemporaryDirectory() as tmp:  # fresh configuration and NVRAM each run
            cmd = [args.mame, "ibarablk", "-rompath", args.rompath, "-nothrottle", "-video", "none", "-sound", "none",
                   "-skip_gameinfo", "-noreadconfig", "-cfg_directory", f"{tmp}/cfg", "-nvram_directory",
                   f"{tmp}/nvram", "-nonvram_save", "-autoboot_delay", "0",
                   "-autoboot_script", str(ROOT / "tools" / "mame_replay.lua")]
            print(f"{txt.stem}: playing in MAME ...", flush=True)
            subprocess.run(cmd, env=env, timeout=args.timeout, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not csv_path.exists():
            print(f"{txt.stem}: MAME wrote no results")
            continue
        with csv_path.open() as f:
            rows = [(int(r["update"]), int(r["refresh"]), int(r["held"])) for r in csv.DictReader(f)]
        events_path = Path(str(csv_path) + ".events")
        events = events_path.read_text().splitlines() if events_path.exists() else []
        summary = summarise(rows, events)
        (args.out / (txt.stem + ".summary.txt")).write_text(summary)
        print(f"{txt.stem}:\n{summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
