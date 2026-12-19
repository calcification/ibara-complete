-- Record a PCB pass feed as an Ibara arcade run (research/phase56): tools/mame_record.lua's log (IBARA_REC) plus
-- pcb_passes.lua's feed (PASSES, START, LAST, OUT), in one MAME run with -record, for run_pipeline.py.
local dir = debug.getinfo(1, "S").source:match("^@(.*)/[^/]*$") or "."
dofile(dir .. "/../mame_record.lua")
dofile(dir .. "/pcb_passes.lua")
