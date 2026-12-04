-- The camera scroll and the 48 list-B player shots (0x0C220260, 0x34 bytes) per tick A_FIRST..A_LAST, to DUMP_OUT.
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(os.getenv("DUMP_OUT"), "w"))
local T0, T1 = tonumber(os.getenv("A_FIRST")), tonumber(os.getenv("A_LAST"))
local last = -1
SH_SUB = emu.add_machine_frame_notifier(function()
  local t = sp:read_u32(0x0C21F880)
  if t == last or t < T0 or t > T1 then return end
  last = t
  out:write(string.format("S %d %08X\n", t, sp:read_u32(0x0C3929E0)))
  for i = 0, 47 do
    local a = 0x0C220260 + i * 0x34
    local s = string.format("A %d %d", t, i)
    for o = 0, 0x30, 4 do s = s .. string.format(" %08X", sp:read_u32(a + o)) end
    out:write(s .. "\n")
  end
  out:flush()
end)
dofile("research/phase53/arcade_gate_match.lua")
