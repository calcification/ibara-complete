#!/usr/bin/env python3
"""Build a local Arcade-mode-only rank experiment from a clean Japanese PS2 ISO."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import build_black_label_iso as disc  # noqa: E402


RANK_WORDS = (
    (0x0012E478, 0x8F829250, 0x0000102D),  # time creep: move v0,zero
    (0x00129DC0, 0x8F839250, 0x0000182D),  # easier events: move v1,zero
    (0x00129DF0, 0x8F839250, 0x0000182D),  # harder events: move v1,zero
    (0x0012CCBC, 0x8F829250, 0x0000102D),  # start offset: move v0,zero
    (0x0012CD08, 0x00621821, 0x00000000),  # keep base creep step, still consume the RNG call
)


def main():
    hooks = disc.build_ee_hooks
    if not hooks.have_toolchain():
        raise SystemExit("install the EE cross toolchain to build this source-only diagnostic")
    profile = hooks.HOOKS["kuro"]
    profile["defines"].extend(("RPL_XTRACE_LOADER", "RPL_TRACE"))
    profile["patches"].extend(RANK_WORDS)
    built, _ = hooks._load_hook("kuro")
    print(f"Test finish symbol {built['syms']['rpl_test_finish']:#x}", flush=True)
    return disc.main([*sys.argv[1:], "--no-noir"])


if __name__ == "__main__":
    sys.exit(main())
