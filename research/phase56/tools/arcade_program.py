"""The arcade program (the ibara set's u4, 2 MB) as big-endian bytes at 0x0C000000, read from the user's set.

Never write what it returns into the repository: it is the game's code."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
BASE = 0x0C000000


def load(ibara_rom) -> bytes:
    sys.path.insert(0, str(ROOT / "patcher_src"))
    from apply_kuro_patch import read_ibara_program  # noqa: E402
    prog = read_ibara_program(Path(ibara_rom))
    return bytes(prog[i ^ 1] for i in range(len(prog)))  # ibara_u4 swaps each halfword's bytes
