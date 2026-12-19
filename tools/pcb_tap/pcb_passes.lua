-- Feed a PCB session to MAME one game pass at a time (the pass counter 0x0C286298 = the game's main loop), so the
-- board's slowdown and MAME's cannot shift the inputs. PASSES: "video_frame bits" per board pass (bits: U D L R B1 B2
-- B3 Start Coin). START: the refresh of the first pass. SNAP: every this many passes a snapshot (pNNNNNN_vNNNNNN.png).
local machine = manager.machine
local ram = machine.devices[":maincpu"].spaces.program
local ports = machine.ioport.ports
local NAMES = {{":PORT_D", "P1 Up"}, {":PORT_D", "P1 Down"}, {":PORT_D", "P1 Left"}, {":PORT_D", "P1 Right"},
  {":PORT_D", "P1 Button 1"}, {":PORT_D", "P1 Button 2"}, {":PORT_D", "P1 Button 3"},
  {":PORT_C", "1 Player Start"}, {":PORT_C", "Coin 1"}}
local fields = {}
for i, pn in ipairs(NAMES) do fields[i] = assert(ports[pn[1]] and ports[pn[1]].fields[pn[2]], pn[2]) end
local passes = {}
for line in io.lines(assert(os.getenv("PASSES"))) do
  local v, b = line:match("(%d+) (%x+)")
  if v then passes[#passes + 1] = {v = tonumber(v), bits = tonumber(b, 16)} end
end
local START = tonumber(os.getenv("START") or "1800")
local SNAP = tonumber(os.getenv("SNAP") or "0")
local LAST = tonumber(os.getenv("LAST") or tostring(#passes))
local out = assert(io.open(assert(os.getenv("OUT")), "w"))
out:write("# refresh passctr idx video scene tick held ax ay bx by score\n")
local screen = machine.screens[":screen"]
local current = -1
local function apply(bits)
  if bits == current then return end
  for i, f in ipairs(fields) do
    if (bits >> (i - 1)) & 1 == 1 then f:set_value(1) else f:clear_value() end
  end
  current = bits
end
local refresh, idx, last = 0, 0, nil
emu.register_frame_done(function()
  local pc = ram:read_u32(0x0C286298)
  local adv = last ~= nil and pc ~= last
  if refresh == START then idx = 1; apply(passes[1].bits)
  elseif idx > 0 and adv then
    idx = idx + 1
    if idx > LAST or not passes[idx] then out:close(); machine:exit(); return end
    apply(passes[idx].bits)
    if SNAP > 0 and idx % SNAP == 0 then
      screen:snapshot(string.format("p%06d_v%06d.png", idx - 1, passes[idx - 1].v))
    end
  end
  if idx > 0 then
    out:write(string.format("%d %d %d %d %d %d %d %d %d %d %d %d\n", refresh, pc, idx, passes[idx] and passes[idx].v or -1,
      ram:read_u32(0x0C392B08), ram:read_u32(0x0C21F880), adv and 0 or 1,
      ram:read_i32(0x0C2837A4), ram:read_i32(0x0C2837A8), ram:read_i32(0x0C283A20), ram:read_i32(0x0C283A24),
      ram:read_u32(0x0C283A04)))
  end
  if idx > 0 and adv and os.getenv("DUMP") and idx >= tonumber(os.getenv("DUMP")) and idx < tonumber(os.getenv("DUMP")) + 60 then
    local t = {}
    for o = 0, 0x4FC, 4 do t[#t + 1] = string.format("%08X", ram:read_u32(0x0C283794 + o)) end
    out:write("D " .. idx .. " " .. passes[idx].bits .. " " .. table.concat(t, " ") .. "\n")
  end
  last = pc; refresh = refresh + 1
end)
