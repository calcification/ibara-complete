-- Each scene change with its frame and gameplay tick, to DUMP_OUT (finds stage boundaries).
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(os.getenv("DUMP_OUT"), "w"))
local last_scene = -1
SC_SUB = emu.add_machine_frame_notifier(function()
  local s, t = sp:read_u8(0x0C392B08), sp:read_u32(0x0C21F880)
  if s ~= last_scene then out:write(string.format("frame %d scene %d tick %d\n", manager.machine.screens[":screen"]:frame_number(), s, t)); out:flush(); last_scene = s end
end)
dofile("research/phase53/arcade_gate_match.lua")
