-- Feed a session's input words to MAME, one per refresh, in one uninterrupted run (no FIFO), and write a trace.
--   WORDS=file      "refresh hexbits" per line (U D L R B1 B2 B3 Start Coin = bits 0..8); other refreshes get 0
--   TRACE=file      refresh pass tick seed x y camera state score (x, y, camera raw 16.16; after each refresh)
--   READS=1         log every read of P2's port to MAME's error.log as "W frame beamy beamx" (run with
--                   -debug -debugger none -log); words.py takes that log
--   LAST=n          stop after refresh n
--   GRAB=file       raw 320x240 BGRA screens for refreshes GLO..GHI (optional)
--   PLAYER=1|2      whose controls
--   RECORDER=path   also dofile tools/mame_record.lua (with IBARA_REC), for -record runs (optional)
--   HOLDS=file      refreshes to lose, as the board did (holds.lua)
-- The words are set at the same point of the frame as sync/mame_server.lua sets them (frame done).
local HERE = debug.getinfo(1, "S").source:match("^@(.*/)") or "./"
if os.getenv("RECORDER") then dofile(os.getenv("RECORDER")) end
local machine = manager.machine
local ram = machine.devices[":maincpu"].spaces.program
local ports = machine.ioport.ports
local P2 = os.getenv("PLAYER") ~= "1"
local N = P2 and {{":PORT_L", "P2 Up"}, {":PORT_L", "P2 Down"}, {":PORT_L", "P2 Left"}, {":PORT_L", "P2 Right"},
    {":PORT_L", "P2 Button 1"}, {":PORT_L", "P2 Button 2"}, {":PORT_L", "P2 Button 3"}, {":PORT_C", "2 Players Start"}, {":PORT_C", "Coin 1"}}
  or {{":PORT_D", "P1 Up"}, {":PORT_D", "P1 Down"}, {":PORT_D", "P1 Left"}, {":PORT_D", "P1 Right"},
    {":PORT_D", "P1 Button 1"}, {":PORT_D", "P1 Button 2"}, {":PORT_D", "P1 Button 3"}, {":PORT_C", "1 Player Start"}, {":PORT_C", "Coin 1"}}
local fields = {}
for i, pn in ipairs(N) do fields[i] = assert(ports[pn[1]].fields[pn[2]], pn[2]) end
local SH = emu.romname() == "ibarao" and 0x30 or 0
local words = {}
for l in io.lines(assert(os.getenv("WORDS"))) do
  local r, w = l:match("^(%d+) (%x+)"); if r then words[tonumber(r)] = tonumber(w, 16) end
end
local out = assert(io.open(assert(os.getenv("TRACE")), "w"))
local LAST = tonumber(os.getenv("LAST") or "12000")
local GRAB = os.getenv("GRAB") and assert(io.open(os.getenv("GRAB"), "wb"))
local GLO, GHI = tonumber(os.getenv("GLO") or "0"), tonumber(os.getenv("GHI") or "0")
local screen = machine.screens[":screen"]
local REC = 0x0C283794 + SH + (P2 and 0x280 or 0)
local refresh, prev = 0, nil
if os.getenv("HOLDS") then dofile(HERE .. "holds.lua") end
if os.getenv("READS") then
  machine.debugger:command('wpset 0x4000134,2,r,1,{logerror "W %d %d %d\\n",frame,beamy,beamx; g}')
  machine.debugger:command("go")
end
FEED_SUB = emu.register_frame_done(function()
  -- the state left by the refresh just finished belongs to refresh - 1, as mame_server.lua's P line after a step
  out:write(string.format("%d %d %d %08x %d %d %d %x %d\n", refresh, ram:read_u32(0x0C286298 + SH), ram:read_u32(0x0C21F880 + SH),
    ram:read_u32(0x0C1F6178 + SH), ram:read_i32(REC + 0x10), ram:read_i32(REC + 0x14), ram:read_i32(0x0C3929E0 + SH),
    ram:read_u32(REC + 8), ram:read_u32(REC + 0x270)))
  if GRAB and refresh >= GLO and refresh <= GHI then GRAB:write((screen:pixels())) end
  local w = words[refresh] or 0
  if w ~= prev then
    for i, f in ipairs(fields) do
      if (w >> (i - 1)) & 1 == 1 then f:set_value(1) else f:clear_value() end
    end
    prev = w
  end
  if refresh >= LAST then out:close(); if GRAB then GRAB:close() end; machine:exit() end
  refresh = refresh + 1
end)
