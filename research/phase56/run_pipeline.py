#!/usr/bin/env python3
"""One command from a recorded arcade run to the PS2-vs-arcade comparison (research/phase56).

    python3 research/phase56/run_pipeline.py WORK --run RUN.txt --inp RUN.inp \\
        --mame MAME --ibara-rom DIR_OR_ZIP --bl-rom IBARABLK.zip --iso "Ibara (Japan).iso" --template N1.card \\
        [--frames0 N] [--stage arcade,card,disc,ps2,compare] [--pools-dump "n0 n1, n2 n3"]

RUN.txt is tools/mame_record.lua's log, RUN.inp the same run's MAME input file. RUN.inp's header names the set it
was recorded on (ibarao: an ARCADE '05 replay, ibara: ARCADE '06); the log must come from the same set. Each stage
writes into WORK and is skipped when its outputs are already there (delete them to redo a stage):

  arcade   four MAME playbacks of RUN.inp, in parallel (only those whose output is missing): tools/mame_rows.lua
           with ROWS_AT_END=1 (arc_rows.txt, arc_pools.txt, sampled as the PS2's rows; with --pools-dump also
           arc_pools.txt.dump), research/phase56/mame_gates.lua (gates.txt, under -debug), mame_textures.lua
           (textures.txt) and tools/mame_players.lua (players.txt: who is in play at each frame). A fresh NVRAM is
           made once (nv0, 60 seconds of boot) unless --nvram or --empty-nvram (the playback must start from the
           NVRAM the recording started from); --nodrc for a run recorded with -nodrc.
  card     tools/mame_to_replay.py: run.card (the template card with REPLAY.DAT and icon.sys replaced).
  disc     research/phase55/build_trace_disc.py with RPL_TEST_FREE_RANK, RPL_XTRACE_LOADER, RPL_XTRACE_POOLS
           (the ring rows and the pool fingerprints): trace.iso, trace.json. Never a release image.
  ps2      tools/replay_check.py (PCSX2 from --pcsx2-work or $WORK; one at a time) and research/phase55/run_export.py: play/, x/run/ps2.txt and
           x/run/pools.txt.
  compare  tools/arcade_sync.py and tools/pool_state.py diff: compare.txt, printed.

Black Label runs (tools/mame_record_bl.lua, research/noir) are found from the log's '# set ibarablk' line: the
arcade stage plays the run on ibarablk (--bl-rom) and writes the rows and pools only (no loader gate or texture log
for Black Label yet), the card stage makes a Noir replay (--template: a card with a player 1 Noir replay), and the PS2
stages read the NOIR replay.

Either side or both players (mame_to_replay.py, from players.txt). MAME's recompiler (DRC) timing is not
repeatable: a run recorded with it may leave its own playback (research/phase56/STATUS.md, "Run 3"); check with
tools/mame_playlog.lua first. A 15-minute PS2 replay and a 10-to-40-minute MAME pass are normal.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PY = sys.executable
sys.path.insert(0, str(ROOT / "tools"))
from mame_to_replay import inp_set  # noqa: E402


def run(cmd, log=None, env=None, cwd=None):
    print("+", " ".join(str(c) for c in cmd), flush=True)
    with open(log, "w") if log else open(os.devnull, "w") as out:
        return subprocess.run([str(c) for c in cmd], stdout=out if log else None, stderr=subprocess.STDOUT if log else None,
                              env={**os.environ, **(env or {})}, cwd=cwd)


def is_noir(a) -> bool:
    """A Black Label run: tools/mame_record_bl.lua's log (a Noir replay)."""
    return any(l.startswith("# set ibarablk") for l in a.run.read_text().splitlines()[:8])


def system(a) -> str:
    """The MAME set to play the run on: the one its log names (ibarao: the 2005 program, an ARCADE '05 replay)."""
    if a.noir:
        return "ibarablk"
    return "ibarao" if any(l.startswith("# set ibarao") for l in a.run.read_text().splitlines()[:8]) else "ibara"


def mame_base(a, nv):
    rom = a.bl_rom if a.noir else a.ibara_rom
    rompath = rom if rom.is_dir() else rom.parent
    return [a.mame, system(a), "-rompath", rompath, "-nvram_directory", nv, "-cfg_directory", a.work / "cfg",
            "-input_directory", a.inp.parent, "-playback", a.inp.name, "-exit_after_playback", "-noreadconfig",
            "-noplugins", "-video", "none", "-sound", "none", "-nothrottle", "-skip_gameinfo", "-autoboot_delay", "0",
            "-snapshot_directory", a.work / "snap"] + (["-nodrc"] if a.nodrc else [])


def stage_arcade(a):
    w = a.work
    outs = [w / "arc_rows.txt", w / "gates.txt"] + ([] if a.noir else [w / "textures.txt", w / "players.txt"])
    done = {p.name for p in outs if p.exists() and p.stat().st_size}
    if len(done) == len(outs):
        print("arcade: done already")
        return
    (w / "cfg").mkdir(exist_ok=True)
    nv0 = a.nvram or w / ("nv_empty" if a.empty_nvram else "nv0")
    if a.empty_nvram:
        nv0.mkdir(exist_ok=True)
    elif not a.nvram and not nv0.exists():
        nv0.mkdir()
        rom = a.bl_rom if a.noir else a.ibara_rom
        rompath = rom if rom.is_dir() else rom.parent
        run([a.mame, system(a), "-rompath", rompath, "-nvram_directory", nv0, "-cfg_directory", w / "cfg", "-noreadconfig",
             "-noplugins", "-video", "none", "-sound", "none", "-nothrottle", "-skip_gameinfo", "-seconds_to_run", "60",
             "-snapshot_directory", w / "snap"], log=w / "nv0.log", cwd=w)  # -seconds_to_run saves a snapshot
    jobs = []
    for name, script, env, extra in (x for x in (
            ("rows", ROOT / "tools/mame_rows.lua",
             {"ROWS": str(w / "arc_rows.txt"), "POOLS": str(w / "arc_pools.txt"), "ROWS_AT_END": "1",
              **({"POOLS_DUMP": a.pools_dump} if a.pools_dump else {})}, []),
            ("gates", ROOT / "research/phase56/mame_gates.lua", {"GATES": str(w / "gates.txt")},
             ["-debug", "-debugger", "none"]),
            ("textures", ROOT / "research/phase56/mame_textures.lua", {"QOUT": str(w / "textures.txt")}, []),
            ("players", ROOT / "tools/mame_players.lua", {"IBARA_PLAYERS": str(w / "players.txt")}, []))
            if not (a.noir and x[0] in ("textures", "players"))
            and {"rows": "arc_rows.txt"}.get(x[0], f"{x[0]}.txt") not in done):  # only the passes still missing
        nv = w / f"nv_{name}"  # each playback starts from its own copy: MAME writes the NVRAM back at exit
        shutil.rmtree(nv, ignore_errors=True)
        shutil.copytree(nv0, nv)
        if a.bl_settings:  # Black Label's test-menu settings under every pass (research/noir/bl_settings.lua)
            env = {**env, "BL_SETTINGS": a.bl_settings, "BL_SCRIPT": str(script)}
            script = ROOT / "research/noir/bl_settings.lua"
        if a.holds:  # a board's lost refreshes, which the .inp does not carry
            env = {**env, "HOLDS": str(a.holds.resolve()), "HOLD_SCRIPT": str(script)}
            script = ROOT / "tools/pcb_tap/sync/session3/holds.lua"
        cmd = mame_base(a, nv) + extra + ["-autoboot_script", script]
        print("+", " ".join(str(c) for c in cmd), flush=True)
        jobs.append((name, subprocess.Popen([str(c) for c in cmd], stdout=open(w / f"{name}.log", "w"),
                                            stderr=subprocess.STDOUT, env={**os.environ, **env}, cwd=w)))
    for name, p in jobs:
        print(f"arcade {name}: exit {p.wait()}")
    for p in outs:
        if not (p.exists() and p.stat().st_size):
            raise SystemExit(f"arcade: {p} is missing or empty (see the .log beside it)")


def stage_card(a):
    out = a.work / "run.card"
    if out.exists():
        print("card: done already")
        return
    cmd = [PY, ROOT / "tools/mame_to_replay.py", a.run, a.template, out, "--inp", a.inp]
    cmd += ["--gates", a.work / "gates.txt"]
    if not a.noir:  # Black Label: no texture or residue data yet (research/noir)
        cmd += ["--textures", a.work / "textures.txt", "--ibara-rom", a.ibara_rom]
    if a.updates:
        cmd += ["--updates", a.updates]
    if a.bl_settings:
        cmd += ["--bl-settings", a.bl_settings]
    if a.frames0 is not None:
        cmd += ["--frames0", a.frames0]
    if a.players_from:
        cmd += ["--players-from", a.players_from]
    if (a.work / "players.txt").exists():  # who is in play at each frame: a two-player run's joins and continues
        cmd += ["--players", a.work / "players.txt"]
    if any(l.startswith("# p1start ") for l in open(a.work / "arc_rows.txt")):
        cmd += ["--arcade-start", a.work / "arc_rows.txt"]
    if run(cmd).returncode:
        raise SystemExit("card: mame_to_replay.py failed")


def stage_disc(a):
    iso, syms = a.work / "trace.iso", a.work / "trace.json"
    if iso.exists() and syms.exists():
        print("disc: done already")
        return
    kuro = ROOT / "ps2/prebuilt/kuro.json"
    kept = kuro.read_bytes()  # the build rewrites the release image's symbols: keep what was there (a release not
    # committed yet included), not git's copy
    r = run([PY, ROOT / "research/phase55/build_trace_disc.py", a.iso, iso, syms, "--small", "--bl-rom", a.bl_rom,
             "--ibara-rom", a.ibara_rom, "--define", "RPL_TEST_FREE_RANK", "--define", "RPL_XTRACE_LOADER",
             "--define", "RPL_XTRACE_POOLS"], log=a.work / "disc.log", cwd=ROOT)
    kuro.write_bytes(kept)
    if r.returncode or not iso.exists():
        raise SystemExit(f"disc: build failed (see {a.work / 'disc.log'})")


def stage_ps2(a):
    w = a.work
    if (w / "x/run/pools.txt").exists():
        print("ps2: done already")
        return
    shutil.rmtree(w / "play", ignore_errors=True)
    shutil.rmtree(w / "x", ignore_errors=True)
    if not a.pcsx2_work or not (a.pcsx2_work / "ext/pcsx2/build/bin").is_dir():
        raise SystemExit("ps2: give --pcsx2-work (or set WORK): the folder with ext/pcsx2/build/bin")
    run([PY, ROOT / "tools/replay_check.py", w / "run.card", w / "trace.iso", "--syms", w / "trace.json",
         "--out", w / "play", "--keep", "--poll", "60", "--limit", str(a.limit)], log=w / "ps2.log",
        env={"WORK": str(a.pcsx2_work)}, cwd=ROOT)
    print("\n".join((w / "ps2.log").read_text().strip().splitlines()[-3:]))
    letter = "N" if a.noir else "A"  # replay_check.py names its savestates by the mode's letter
    if not (w / f"play/{letter}0.p2s").exists():
        raise SystemExit(f"ps2: the replay left no savestate (see {w / 'ps2.log'})")
    states = sorted((w / "play").glob(f"{letter}0_*.p2s")) + [w / f"play/{letter}0.p2s"]
    version = int(next(l for l in (ROOT / "tools/mame_to_replay.py").read_text().splitlines()
                       if l.startswith("FORMAT = ")).split("=")[1].split("#")[0])
    if run([PY, ROOT / "research/phase55/run_export.py", w / "x", *states, "--recorded-version", version],
           log=w / "export.log").returncode or not (w / "x/run/ps2.txt").stat().st_size:
        raise SystemExit(f"ps2: the export is empty (a disc without RPL_XTRACE_LOADER?): see {w / 'export.log'}")


def stage_compare(a):
    w = a.work
    with open(w / "compare.txt", "w") as out:
        for cmd in ([PY, ROOT / "tools/arcade_sync.py", w / "x/run/ps2.txt", w / "arc_rows.txt"],
                    [PY, ROOT / "tools/pool_state.py", "diff", w / "x/run/pools.txt", w / "arc_pools.txt"]):
            r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, cwd=ROOT)
            out.write(r.stdout + r.stderr)
    text = (w / "compare.txt").read_text()
    print("\n".join(text.strip().splitlines()[-16:]))


STAGES = {"arcade": stage_arcade, "card": stage_card, "disc": stage_disc, "ps2": stage_ps2, "compare": stage_compare}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work", type=Path)
    ap.add_argument("--run", type=Path, required=True, help="tools/mame_record.lua's log of the run")
    ap.add_argument("--inp", type=Path, required=True, help="the run's MAME input file")
    ap.add_argument("--mame", type=Path, help="MAME 0.289 binary (stage arcade)")
    ap.add_argument("--ibara-rom", type=Path, required=True, help="the ibara set (zip, or its folder)")
    ap.add_argument("--bl-rom", type=Path, help="the ibarablk set (stage disc)")
    ap.add_argument("--iso", type=Path, help="the original disc image (stage disc)")
    ap.add_argument("--template", type=Path, help="a card with a player 1 Arcade replay (stage card)")
    ap.add_argument("--pcsx2-work", type=Path, default=Path(os.environ["WORK"]) if os.environ.get("WORK") else None,
                    help="the PCSX2 work folder for tools/replay_check.py (default: $WORK)")
    ap.add_argument("--nodrc", action="store_true", help="play back with -nodrc (a run recorded with -nodrc)")
    ap.add_argument("--empty-nvram", action="store_true",
                    help="start the playbacks from an empty NVRAM folder (a run recorded from one: its first boot "
                    "initialises the EEPROM and flash and runs longer)")
    ap.add_argument("--nvram", type=Path, help="an NVRAM folder to start the playbacks from (default: a fresh one)")
    ap.add_argument("--players-from", type=Path, help="a card with a PS2 Arcade replay played with the run's fighter "
                    "type (tools/mame_to_replay.py --players-from), when the template's type differs")
    ap.add_argument("--frames0", type=int, help="for a log from before mame_record.lua logged the frame counter")
    ap.add_argument("--pools-dump", help='mame_rows.lua POOLS_DUMP: update ranges "n0 n1, n2 n3" to dump whole')
    ap.add_argument("--limit", type=int, default=900, help="replay_check.py --limit (seconds)")
    ap.add_argument("--stage", default=",".join(STAGES), help="comma-separated stages to run, in order")
    ap.add_argument("--bl-settings", help="Black Label only: difficulty,extend,players,continue as the run's MAME "
                    "playbacks apply them (research/noir/bl_settings.lua) and the replay's header takes them "
                    "(tools/mame_to_replay.py --bl-settings); the run log must come from a playback with the same")
    ap.add_argument("--holds", type=Path, help="a real board's session: the refreshes it lost, forced in every playback "
                    "(tools/pcb_tap/sync/session3/holds.lua)")
    ap.add_argument("--updates", type=int, help="convert only the first N updates (mame_to_replay.py --updates)")
    a = ap.parse_args()
    a.noir = is_noir(a)
    if a.noir:
        print("a Black Label run: Noir")
    a.work = a.work.resolve()
    a.work.mkdir(parents=True, exist_ok=True)
    a.inp = a.inp.resolve()
    rec = inp_set(a.inp)  # the set the .inp was recorded on decides '05 or '06; the log must come from the same set
    if rec != system(a):
        raise SystemExit(f"{a.inp.name} was recorded on {rec}, but the log was made on {system(a)}: record the log "
                         f"again on {rec} (tools/mame_record.lua)")
    print(f"recorded on {rec}: " + {"ibarao": "ARCADE '05", "ibara": "ARCADE '06", "ibarablk": "Noir"}.get(rec, rec))
    for s in a.stage.split(","):
        need = {"arcade": ["mame"] + (["bl_rom"] if a.noir else []), "card": ["template"],
                "disc": ["bl_rom", "iso"]}.get(s, [])
        missing = [n for n in need if getattr(a, n) is None]
        if missing:
            raise SystemExit(f"stage {s} needs --{', --'.join(m.replace('_', '-') for m in missing)}")
        STAGES[s](a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
