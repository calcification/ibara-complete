#!/usr/bin/env python3
"""Check every replay on a PS2 memory card image by playing it in PCSX2 through the game's REPLAY menu.

    WORK=/path/to/pcsx2/work python3 tools/replay_check.py CARD.ps2 PATCHED.iso [--out DIR]

CARD is an 8 MB PS2 card image (PCSX2 .ps2, or a MemCard PRO .mc2 of the same layout). For each replay save
(BISLPM-66301R<A|R|N>..., REPLAY.DAT) the tool checks the file (header, Adler-32), then cold-boots PATCHED.iso
with the card (tools/pcsx2_session: WORK as there, F4 bound to Toggle Frame Limit), opens that mode's REPLAY
menu, plays the entry and polls savestates until playback returns to the menu. It reads the player's counters
from RAM (ps2/prebuilt/kuro.json symbols rpl_stat / rpl_gate_stat) and identifies the replay that played by its
checksum:

  played     updates played / recorded
  end        the recording's end checkpoint (score, RNG seed, stage tick at the start of the last update):
             OK, or which of them differ
  stream     decode errors
  gates      unmatched loader checks, holds (draw-only passes), forced passes
  checks     format 10 checkpoints (every 512 updates) that matched, and the first update where one did not

The card image is copied, never written. Results go to OUT/report.txt (default: WORK/replay_check).
"""
import argparse
import json
import os
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tools"))
from p2s_tools import load_ee  # noqa: E402
from mc_read import Card, add_ecc  # noqa: E402

MAGIC = 0x42464249  # "IBFB"
HEAD_RAM = 0x01D00000  # rpl.c RPL_BUF
MAIN_STATE, FRONT_STATE = 0x00338B08, 0x00338F58
MODES = {"A": (0, "ARCADE"), "R": (1, "ARRANGE"), "N": (2, "NOIR")}
SESSION = ROOT / "tools" / "pcsx2_session"


def adler(data: bytes) -> int:
    a, b = 1, 0
    for x in data:
        a = (a + x) % 65521
        b = (b + a) % 65521
    return b << 16 | a


def replays(card: Card):
    out = []
    for full, size, cl, _ in card.walk():
        parts = full.split("/")
        if size is None or len(parts) != 2 or parts[1] != "REPLAY.DAT" or not parts[0].startswith("BISLPM-66301R"):
            continue
        data = card.read(cl, size)
        magic, csum, version, head, length, updates, mode = struct.unpack_from("<7I", data, 0)
        stage, score, seed, tick = struct.unpack_from("<4I", data, 28)
        ok = magic == MAGIC and head + length == len(data) and adler(data[8:]) == csum
        out.append(dict(folder=parts[0], letter=parts[0][13], sum=csum, version=version, updates=updates,
                        mode=mode, score=score, seed=seed, tick=tick, file_ok=ok, bytes=len(data)))
    return out


def sh(cmd, env, timeout=120):
    subprocess.run(cmd, env=env, timeout=timeout, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def key(env, name, hold=0.15, wait=1.0):
    sh([str(SESSION / "ctl.sh"), "key", name, str(hold)], env)
    time.sleep(wait)


def snapshot(env, work: Path, dest: Path):
    states = work / "ext/pcsx2/build/bin/sstates"
    for f in states.glob("*.p2s"):
        f.unlink()
    key(env, "F1", 0.15, 0)
    for _ in range(40):
        time.sleep(1)
        found = list(states.glob("*.p2s"))
        if found and found[0].stat().st_size > 0:
            time.sleep(2)
            shutil.copy(found[0], dest)
            return load_ee(dest)
    return None


POLL = 30


def play(env, work: Path, iso: Path, card_path: Path, letter: str, index: int, out: Path, syms: dict, limit: int,
         keep: bool = False):
    shutil.copy(card_path, work / "ext/pcsx2/build/bin/memcards/Mcd001.ps2")
    sh([str(SESSION / "session.sh"), str(iso)], env, 180)
    time.sleep(24)
    for _ in range(3):
        key(env, "x", wait=2)
    sh([str(SESSION / "tomenu.sh")], env, 180)
    row = MODES[letter][0]
    for _ in range(row):
        key(env, "Down")
    key(env, "x", wait=3)
    for _ in range(3):
        key(env, "Down")
    key(env, "x", wait=3)  # REPLAY: the list
    for _ in range(index):
        key(env, "Down", wait=0.6)
    key(env, "x", wait=12)  # play
    key(env, "F4", wait=1)  # frame limiter off
    stat, gate, last, still = syms["rpl_stat"], syms["rpl_gate_stat"], -1, 0
    start = time.time()
    result = None
    while time.time() - start < limit:
        time.sleep(POLL)
        ram = snapshot(env, work, out / f"{letter}{index}.p2s")
        if ram is None:
            continue
        if keep:  # every poll's state, for a trace ring (research/phase55)
            shutil.copy(out / f"{letter}{index}.p2s", out / f"{letter}{index}_{int(time.time() - start):05d}.p2s")
        w = lambda a: struct.unpack_from("<I", ram, a)[0]
        played = w(stat)
        result = dict(sum=w(HEAD_RAM + 4), recorded=w(HEAD_RAM + 20), played=played, end=w(stat + 4),
                      stream=w(stat + 8), gates=struct.unpack_from("<5I", ram, gate),
                      check_first=w(stat + 16), check_bits=w(stat + 20), checks=w(stat + 24),
                      main=w(MAIN_STATE), front=w(FRONT_STATE))
        if played and w(MAIN_STATE) == 9:
            break
        still = still + 1 if played == last else 0
        last = played
        if still >= 6:
            break
    sh(["pkill", "-9", "-f", "pcsx2-qt"], env)
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("card", type=Path)
    ap.add_argument("iso", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--syms", type=Path, default=ROOT / "ps2/prebuilt/kuro.json")
    ap.add_argument("--limit", type=int, default=3600, help="seconds per replay (default 3600)")
    ap.add_argument("--keep", action="store_true", help="keep every polled savestate (OUT/<letter><index>_<seconds>.p2s)")
    ap.add_argument("--poll", type=int, default=30, help="seconds between savestates (default 30)")
    ap.add_argument("--list", action="store_true", help="only check the files")
    args = ap.parse_args()
    global POLL
    POLL = args.poll
    work = Path(os.environ.get("WORK", ""))
    found = replays(Card(args.card.read_bytes()))
    print(f"{len(found)} replays on the card")
    for r in found:
        print(f"  {r['folder']}  format {r['version']}  {r['updates']} updates  score {r['score']}  "
              f"file {'OK' if r['file_ok'] else 'BAD'}")
    if args.list or not found:
        return 0
    if not (work / "ext/pcsx2/build/bin").is_dir():
        print("set WORK to the PCSX2 work directory (tools/pcsx2_session/README.md)", file=sys.stderr)
        return 2
    syms = {k: int(v, 16) for k, v in json.loads(args.syms.read_text())["syms"].items()}
    out = args.out or work / "replay_check"
    out.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, WORK=str(work))
    raw = args.card.read_bytes()
    if len(raw) == 8 * 1024 * 1024:  # no ECC (MemCard PRO .mc2): PCSX2 needs the raw layout
        args.card = out / "card_with_ecc.ps2"
        args.card.write_bytes(add_ecc(raw))
    by_sum = {r["sum"]: r for r in found}
    lines = []
    for letter in "ARN":
        mine = [r for r in found if r["letter"] == letter]
        for index in range(len(mine)):
            res = play(env, work, args.iso, args.card, letter, index, out, syms, args.limit, args.keep)
            if res is None:
                lines.append(f"{MODES[letter][1]:8} entry {index}: no savestate")
                continue
            rec = by_sum.get(res["sum"])
            name = rec["folder"] if rec else f"unknown sum {res['sum']:08x}"
            end = "OK" if res["end"] == 0 else ",".join(n for b, n in ((1, "score"), (2, "seed"), (4, "tick"))
                                                         if res["end"] & b)
            done = res["played"] == res["recorded"]
            g = res["gates"]
            diverged = ""
            if res["check_first"]:
                what = ",".join(n for b, n in ((1, "score"), (2, "seed"), (4, "tick")) if res["check_bits"] & b)
                diverged = f"  FIRST DIVERGENCE at update {res['check_first'] - 1} ({what})"
            lines.append(f"{MODES[letter][1]:8} entry {index}: {name}  played {res['played']}/{res['recorded']}"
                         f"{'' if done else ' (incomplete)'}  end {end if done else '-'}  stream {res['stream']}"
                         f"  gates unmatched {g[3]} holds {g[0]} forced {g[1]}  checks {res['checks']}{diverged}")
            print(lines[-1], flush=True)
    (out / "report.txt").write_text("\n".join(lines) + "\n")
    bad = [l for l in lines if "end OK" not in l or "unmatched 0" not in l or "stream 0" not in l]
    print(f"\n{len(lines) - len(bad)} of {len(lines)} replays played to a matching end")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
