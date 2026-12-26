-- MAME driven one game pass at a time by an outside program over two FIFOs (CMD in, RES out).
-- At START and at every refresh where the game pass counter 0x0C286298 advances (every refresh with EVERY=1), it writes
--   "P <passctr> <tick> <refresh> <x> <y> <score> <camera>\n"
-- and reads commands until "C":
--   I <hexbits>  set inputs (U D L R B1 B2 B3 Start Coin as bits 0..8)
--   S <name>     save state     L <name>  load state (reports P again when the loaded frame is reached)
--   G <path>     write the screen (raw 32-bit pixels) to path, answers "G w h"
--   B <name> / R <name>  save / restore an in-memory state at once (R answers with a P line)
--   M <hex> <n>  read n bytes of memory, answers "M <hex>"
--   W <hex> <hexbytes>  write bytes to memory (experiments only)
--   X <command>  run a MAME debugger command (MAME started with -debug -debugger none)
--   H <0|1>      the next vblank finds the blitter busy (1: the game loses that refresh, as in a board slowdown) or
--                ready (0: MAME's own hold is dropped); see session3/feed.lua. Use with EVERY=1
--   Q            quit
local machine = manager.machine
local ram = machine.devices[":maincpu"].spaces.program
local ports = machine.ioport.ports
local NAMES = {{":PORT_D", "P1 Up"}, {":PORT_D", "P1 Down"}, {":PORT_D", "P1 Left"}, {":PORT_D", "P1 Right"},
  {":PORT_D", "P1 Button 1"}, {":PORT_D", "P1 Button 2"}, {":PORT_D", "P1 Button 3"},
  {":PORT_C", "1 Player Start"}, {":PORT_C", "Coin 1"}}
-- PLAYER=2: the same bits drive player 2's stick, buttons and start (a stick on the supergun's second port); the
-- coin stays Coin 1
if os.getenv("PLAYER") == "2" then
  NAMES = {{":PORT_L", "P2 Up"}, {":PORT_L", "P2 Down"}, {":PORT_L", "P2 Left"}, {":PORT_L", "P2 Right"},
    {":PORT_L", "P2 Button 1"}, {":PORT_L", "P2 Button 2"}, {":PORT_L", "P2 Button 3"},
    {":PORT_C", "2 Players Start"}, {":PORT_C", "Coin 1"}}
end
local fields = {}
for i, pn in ipairs(NAMES) do fields[i] = assert(ports[pn[1]] and ports[pn[1]].fields[pn[2]], pn[2]) end
-- RAM_SHIFT: added to every game RAM address (0x30 for ibarao, whose data sits 0x30 bytes higher than ibara's)
local SH = tonumber(os.getenv("RAM_SHIFT") or "0")
local START = tonumber(os.getenv("START") or "2300")
-- EVERY=1: stop at every refresh from START, not only where the pass counter advances (for per-frame input logs)
local EVERY = os.getenv("EVERY") == "1"
local cin = assert(io.open(assert(os.getenv("CMD")), "r"))
local rout = assert(io.open(assert(os.getenv("RES")), "w"))
local screen = machine.screens[":screen"]
local function apply(bits)
  for i, f in ipairs(fields) do
    if (bits >> (i - 1)) & 1 == 1 then f:set_value(1) else f:clear_value() end
  end
end
local refresh, last, active = 0, nil, false
local saved = {}
local bufs, bufpc = {}, {}
local pending_load = nil
local busy, raised = nil, false
for tag, dev in pairs(machine.devices) do
  for name, id in pairs(dev.items) do if name:find("m_blitter_busy", 1, true) then busy = emu.item(id) end end
end
local function serve(pc)
  rout:write(string.format("P %d %d %d %d %d %d %d\n", pc, ram:read_u32(SH + 0x0C21F880), refresh,
    ram:read_i32(SH + 0x0C2837A4), ram:read_i32(SH + 0x0C2837A8), ram:read_u32(SH + 0x0C283794 + 0x270), ram:read_u32(SH + 0x0C3929E0)))
  rout:flush()
  while true do
    local line = cin:read("l")
    if not line then machine:exit(); return end
    local c, arg = line:match("^(%a) ?(.*)$")
    if c == "C" then return
    elseif c == "I" then apply(tonumber(arg, 16))
    elseif c == "S" then machine:save(arg); saved[arg] = {pc = pc, refresh = refresh}
    elseif c == "L" then machine:load(arg); pending_load = arg; return
    elseif c == "G" then
      local px, w, h = screen:pixels()
      local f = assert(io.open(arg, "wb")); f:write(px); f:close()
      rout:write(string.format("G %d %d\n", w, h)); rout:flush()
    elseif c == "B" then
      bufs[arg] = nil; collectgarbage()  -- a state is some 80 MB, and Lua is slow to let old ones go
      bufs[arg] = machine:buffer_save(); bufpc[arg] = {pc = pc, refresh = refresh}
    elseif c == "R" then
      collectgarbage()  -- the grabbed pictures too
      machine:buffer_load(bufs[arg]); raised = false; local s = bufpc[arg]; last = s.pc; refresh = s.refresh
      pc = ram:read_u32(SH + 0x0C286298)
      rout:write(string.format("P %d %d %d %d %d %d %d\n", pc, ram:read_u32(SH + 0x0C21F880), refresh,
        ram:read_i32(SH + 0x0C2837A4), ram:read_i32(SH + 0x0C2837A8), ram:read_u32(SH + 0x0C283794 + 0x270), ram:read_u32(SH + 0x0C3929E0))); rout:flush()
    elseif c == "M" then  -- M <hexaddr> <count>: count bytes of memory as hex, answers "M <hex>"
      local ad, cnt = arg:match("^(%x+) (%d+)$"); ad = tonumber(ad, 16); cnt = tonumber(cnt)
      local t = {}
      for k = 0, cnt - 1 do t[#t + 1] = string.format("%02x", ram:read_u8(ad + k)) end
      rout:write("M " .. table.concat(t) .. "\n"); rout:flush()
    elseif c == "W" then  -- W <hexaddr> <hexbytes>: write bytes to memory (for experiments), no answer
      local ad, hx = arg:match("^(%x+) (%x+)$"); ad = tonumber(ad, 16)
      for k = 0, #hx / 2 - 1 do ram:write_u8(ad + k, tonumber(hx:sub(2 * k + 1, 2 * k + 2), 16)) end
    elseif c == "X" then machine.debugger:command(arg)
    elseif c == "H" then
      if arg == "1" then if busy:read(0) == 0 then busy:write(0, 1); raised = true end else busy:write(0, 0) end
    elseif c == "Q" then machine:exit(); return
    end
  end
end
FRAME_SUB = emu.register_frame_done(function()
  if raised then busy:write(0, 0); raised = false end
  local pc = ram:read_u32(SH + 0x0C286298)
  if pending_load then
    -- the frame after the load was scheduled: the machine is back at the saved point
    local s = saved[pending_load]; pending_load = nil
    last = pc; if s then refresh = s.refresh end  -- a state saved by another run keeps this run's refresh count
    serve(pc); refresh = refresh + 1; return
  end
  if refresh == START then active = true; serve(pc)
  elseif active and (EVERY or (last ~= nil and pc ~= last)) then serve(pc) end
  last = pc; refresh = refresh + 1
end)
