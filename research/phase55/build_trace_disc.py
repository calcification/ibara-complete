#!/usr/bin/env python3
"""research/phase53/build_trace_disc.py with the phase 55 options: the same arguments, plus

  --bg-trace   count the background-event interpreter's calls per played update (rpl.c RPL_BG_TRACE): the main
               update's call 0x0012E64C and the other four (0x0013C0A4 in the loader fade 0x0013BFA0, 0x0013C290,
               0x0013D6E4, 0x0013DBF8)

Always adds RPL_XTRACE_RING (the whole-run rows as a ring; research/phase55/run_export.py).
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "research/phase53")]
import build_ee_hooks as hooks  # noqa: E402
import build_trace_disc as phase53  # noqa: E402

JAL_INTERPRETER = 0x0C045588  # jal 0x00115620
BG_SITES = (0x0012E64C, 0x0013C0A4, 0x0013C290, 0x0013D6E4, 0x0013DBF8)


def main():
    argv = sys.argv[1:]
    profile = hooks.HOOKS["kuro"]
    if "--bg-trace" in argv:
        argv.remove("--bg-trace")
        argv += ["--define", "RPL_BG_TRACE"]
        profile["sym_patches"] = profile["sym_patches"] + [
            (site, JAL_INTERPRETER, "jal", f"bg_trace_{i}") for i, site in enumerate(BG_SITES)]
    argv += ["--define", "RPL_XTRACE_RING"]
    sys.argv = [sys.argv[0], *argv]
    return phase53.main()


if __name__ == "__main__":
    sys.exit(main())
