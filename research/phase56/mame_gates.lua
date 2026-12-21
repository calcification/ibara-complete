-- The arcade's texture-residency answers during a run's playback (research/phase56), for tools/mame_to_replay.py.
-- Needs -debug (-debugger none); reads only. Every call of the check 0x0C057A50(type) (rpl.c G_RES on the PS2) writes
-- "E type" at its entry and "X answer" at its exit (0x0C057AD4, r0: 1 resident, 0 queued), and every frame
-- "F frame scene tick seed" after it, so a reader can place the calls and check that the playback still matches.
--   GATES=gates.txt mame ibara ... -debug -debugger none -playback run.inp -autoboot_script research/phase56/mame_gates.lua
local dbg = manager.machine.debugger
local sp = manager.machine.devices[":maincpu"].spaces["program"]
-- ibarablk: the check is 0x0C069510(type) (exit 0x0C069594), the same rule (Noir's spawns wait on it as well).
local out = assert(io.open(assert(os.getenv("GATES"), "set GATES to the output file"), "w"))
local blk = manager.machine.system.name == "ibarablk"
local A = blk and {entry = "0c069510", exit = "0c069594", scene = 0x0C3C4170, tick = 0x0C2380B0, seed = 0x0C207578}
  or manager.machine.system.name == "ibarao" and {entry = "0c057ab0", exit = "0c057b34", scene = 0x0C392B38,
    tick = 0x0C21F8B0, seed = 0x0C1F61A8} -- ibarao: the check's code 0x60 later, its data 0x30 (research/phase61)
  or {entry = "0c057a50", exit = "0c057ad4", scene = 0x0C392B08, tick = 0x0C21F880, seed = 0x0C1F6178}
dbg:command('bpset ' .. A.entry .. ',1,{printf "E %d",r4&ffff;g}')
dbg:command('bpset ' .. A.exit .. ',1,{printf "X %d",r0;g}')
dbg:command("g")
local seen, frame = 0, 0
GATES_FRAME = emu.add_machine_frame_notifier(function()
  local log = dbg.consolelog
  for i = seen + 1, #log do
    local l = log[i]
    if l:match("^[EX] ") then out:write(l, "\n") end
  end
  seen = #log
  out:write(string.format("F %d %d %d %08x\n", frame, sp:read_u8(A.scene), sp:read_u32(A.tick), sp:read_u32(A.seed)))
  frame = frame + 1
end)
GATES_STOP = emu.add_machine_stop_notifier(function() out:close() end)
