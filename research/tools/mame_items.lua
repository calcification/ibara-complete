-- Players' x/y and the live items (0x0C38C064, 256 x 0x54) per tick A_FIRST..A_LAST, to DUMP_OUT.
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(os.getenv("DUMP_OUT"), "w"))
local T0, T1 = tonumber(os.getenv("A_FIRST")), tonumber(os.getenv("A_LAST"))
local last = -1
SH_SUB = emu.add_machine_frame_notifier(function()
  local t = sp:read_u32(0x0C21F880)
  if t == last or t < T0 or t > T1 then return end
  last = t
  out:write(string.format("P %d %08X %08X\n", t, sp:read_u32(0x0C283C80 - 0x270 + 0x10), sp:read_u32(0x0C283C80 - 0x270 + 0x14)))
  for i = 0, 255 do
    local a = 0x0C38C064 + i * 0x54
    if sp:read_u32(a) ~= 0 then
      local s = string.format("I %d %d", t, i)
      for o = 0, 0x50, 4 do s = s .. string.format(" %08X", sp:read_u32(a + o)) end
      out:write(s .. "\n")
    end
  end
  out:flush()
end)
dofile("research/phase53/arcade_gate_match.lua")
