#!/bin/bash
# The PS2 game's code from a PCSX2 savestate: objdump of EE RAM (MIPS R5900, little-endian).
#
#   research/phase56/tools/ee_dis.sh STATE.p2s START_HEX COUNT        # COUNT instructions from START
#   research/phase56/tools/ee_dis.sh STATE.p2s 100000 262144 > text.txt  # the whole game text, to grep
#
# Needs mips-linux-gnu-objdump (binutils-mips-linux-gnu). The RAM image is cached in $EE_DIS_CACHE (default
# /tmp/ee_dis) and kept while the same state is asked for. Never commit its output: it is the game's code.
set -e
CACHE=${EE_DIS_CACHE:-/tmp/ee_dis}
mkdir -p "$CACHE"
here=$(cd "$(dirname "$0")/../../../scripts" && pwd)
if [ ! -f "$CACHE/ee.bin" ] || [ "$(cat "$CACHE/ee.src" 2>/dev/null)" != "$1" ]; then
  python3 -I -c "
import sys; sys.path.insert(0, sys.argv[1])
from p2s_tools import load_ee; from pathlib import Path
open(sys.argv[3], 'wb').write(load_ee(Path(sys.argv[2])))" "$here" "$1" "$CACHE/ee.bin"
  echo "$1" > "$CACHE/ee.src"
fi
a=$((16#$2)); e=$((a + 4 * $3))
mips-linux-gnu-objdump -D -b binary -m mips:5900 -EL --adjust-vma=0 --start-address=$a --stop-address=$e \
  "$CACHE/ee.bin" | tail -n +8 | sed 's/^ *//' | cut -f1,3-
