-- The arcade's texture-residency answers during a run's playback (research/phase56), for tools/mame_to_replay.py.
-- Needs -debug (-debugger none); reads only. Every call of the check 0x0C057A50(type) (rpl.c G_RES on the PS2) writes
-- "E type" at its entry and "X answer" at its exit (0x0C057AD4, r0: 1 resident, 0 queued), and every frame
-- "F frame scene tick seed" after it, so a reader can place the calls and check that the playback still matches.
--   GATES=gates.txt mame ibara ... -debug -debugger none -playback run.inp -autoboot_script research/phase56/mame_gates.lua
local dbg = manager.machine.debugger
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(assert(os.getenv("GATES"), "set GATES to the output file"), "w"))
dbg:command('bpset 0c057a50,1,{printf "E %d",r4&ffff;g}')
dbg:command('bpset 0c057ad4,1,{printf "X %d",r0;g}')
dbg:command("g")
local seen, frame = 0, 0
GATES_FRAME = emu.add_machine_frame_notifier(function()
  local log = dbg.consolelog
  for i = seen + 1, #log do
    local l = log[i]
    if l:match("^[EX] ") then out:write(l, "\n") end
  end
  seen = #log
  out:write(string.format("F %d %d %d %08x\n", frame, sp:read_u8(0x0C392B08), sp:read_u32(0x0C21F880), sp:read_u32(0x0C1F6178)))
  frame = frame + 1
end)
GATES_STOP = emu.add_machine_stop_notifier(function() out:close() end)
