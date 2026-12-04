-- Both player records (0x0C283794, stride 0x280) and enemy slots SLOTS ("19 20"; 0x0C26CD40, 0xB4 bytes) per tick
-- A_FIRST..A_LAST, to DUMP_OUT.
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(os.getenv("DUMP_OUT"), "w"))
local T0, T1 = tonumber(os.getenv("A_FIRST")), tonumber(os.getenv("A_LAST"))
local SL = {}
for s in string.gmatch(os.getenv("SLOTS") or "19", "%d+") do SL[#SL+1] = tonumber(s) end
local last = -1
SH_SUB = emu.add_machine_frame_notifier(function()
  local t = sp:read_u32(0x0C21F880)
  if t == last or t < T0 or t > T1 then return end
  last = t
  local s = "P " .. t; for p = 0, 1 do for o = 0, 0x1C, 4 do s = s .. string.format(" %08X", sp:read_u32(0x0C283794 + p * 0x280 + o)) end s = s .. " |" end out:write(s .. "\n")
  for _, i in ipairs(SL) do
    local a = 0x0C26CD40 + i * 0xB4
    local s = string.format("E %d %d", t, i)
    for o = 0, 0xB0, 4 do s = s .. string.format(" %08X", sp:read_u32(a + o)) end
    out:write(s .. "\n")
  end
  out:flush()
end)
dofile("research/phase53/arcade_gate_match.lua")
