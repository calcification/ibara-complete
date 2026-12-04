-- research/phase55: at the start of gameplay ticks DUMP_FIRST..DUMP_LAST (the arcade's tick 0x0C21F880; on a stage
-- entry run, stage update u + 1), the enemies (0x0C26CD40, 0x8700), both players' list-B shots (0x0C21F8A0, 0x1380),
-- the bullets (0x0C27E0FC, 0x5400), the items (0x0C38C064, 0x5400) and both players (0x0C283794, 0x500), as
-- "<tick> <name> <hex words>" lines to DUMP_OUT. The last pass through those ticks is the stage's (the attract demo
-- runs through the same tick numbers first). Runs arcade_gate_match.lua with its options.
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(os.getenv("DUMP_OUT"), "w"))
local T0, T1 = tonumber(os.getenv("DUMP_FIRST")), tonumber(os.getenv("DUMP_LAST"))
local parts = {{"enemies", 0x0C26CD40, 0x8700}, {"shotsb", 0x0C21F8A0, 0x1380}, {"bullets", 0x0C27E0FC, 0x5400},
               {"items", 0x0C38C064, 0x5400}, {"players", 0x0C283794, 0x500}}
-- DUMP_EXTRA="name:addr:size,..." (hex) adds parts, e.g. "effects:0c275e1c:7000,effcur:0c2755bc:810"
for name, addr, size in (os.getenv("DUMP_EXTRA") or ""):gmatch("([%w_]+):(%x+):(%x+)") do
  parts[#parts + 1] = {name, tonumber(addr, 16), tonumber(size, 16)}
end
local last = -1
DUMP_SUB = emu.add_machine_frame_notifier(function()
  local t = sp:read_u32(0x0C21F880)
  if t == last then return end
  last = t
  if t < T0 or t > T1 then return end
  for _, p in ipairs(parts) do
    local words = {}
    for o = 0, p[3] - 4, 4 do words[#words + 1] = string.format("%08x", sp:read_u32(p[2] + o)) end
    out:write(string.format("%d %s %s\n", t, p[1], table.concat(words, " ")))
  end
  out:flush()
end)
dofile("research/phase53/arcade_gate_match.lua")
