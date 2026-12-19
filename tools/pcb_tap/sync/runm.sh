#!/bin/bash
# runm.sh DIR PASSES SNAP LAST [START]
S=${PCBSYNC:?set PCBSYNC}; HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$1"/nv "$1"/cfg "$1"/snap && cd "$1" && PASSES="$2" OUT=log.txt SNAP="$3" START="${5:-2300}" LAST="$4" timeout 2400 $S/ext/mame/cv1k ibara -rompath $S/ibara_rom -nothrottle -video none -sound none -skip_gameinfo -noreadconfig -cfg_directory cfg -nvram_directory nv -nonvram_save -snapshot_directory snap -autoboot_delay 0 -autoboot_script $HERE/../pcb_passes.lua > mame.log 2>&1
