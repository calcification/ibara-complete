#!/bin/bash
# one Stage 6 fixture route under features2.lua and the probe: NAME SIDE RANK
S=${S:?set S to the scratch folder}; F=${F:-$S/fit}; P=${P:-$S/ext/mame-probe/cv1k}
EV=irq:0c392964:0,setup:0c27dc4c:0,update:0c392e04:0,list:0c283c94:0,submit:18000004:0,tick:0c21f880:0
n=$1; rm -rf "$F/nv_$n" "$F/trace_$n.csv"; cp -r $S/run1/nv0 "$F/nv_$n"
FIXTURE=research/phase22/cv1000_stage6.lua FEATURES=$F/q${n}_feat.csv AREA=$F/p$n.csv IBARA_TRACE=$F/trace_$n.csv \
IBARA_CPU_ONLY=1 IBARA_POST_RELEASE=600 IBARA_SIDE=$2 IBARA_RANK=$3 IBARA_PROBE_EVENTS=$EV IBARA_PROBE=$F/p${n}_probe.txt \
timeout 3000 $P ibara -drc -rompath $S/ibara_rom -nvram_directory "$F/nv_$n" -cfg_directory $S/cfgd -snapshot_directory $S/snap \
  -noreadconfig -noplugins -video none -sound none -nothrottle -skip_gameinfo -autoboot_delay 0 \
  -autoboot_script research/phase51/features2.lua > $F/$n.log 2>&1
python3 research/phase51/probe_costs.py $F/p${n}_probe.txt $F/p${n}_costs.csv | tail -1 | sed "s/^/$n /"
