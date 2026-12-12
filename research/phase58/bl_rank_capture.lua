-- Phase 58: Black Label's ranking ("Today's Heroes") and name entry, read from the blitter's copy of each frame's list (MAME ibarablk).
-- OUT=log.txt STOP=frame [DRAW_FROM=f DRAW_TO=f] [SCENE=attract|entry1|entry2] mame ibarablk -autoboot_script this
-- Logs every upload (U dx dy w h ram frame binoffset, pixels in log.txt.bin, once per distinct image) from power-on,
-- and every draw list run between DRAW_FROM and DRAW_TO (F frame base count, then D lines of 10 hex words). SCENE entry1 / entry2: a coin,
-- one or two players start, both are sent to their game over with a forced score, and the name entry is driven
-- through the whole character set (Up held), a few letters, a delete, then left to time out (P2 types three letters).
local m = manager.machine; local sp = m.devices[":maincpu"].spaces["program"]
local ports = m.ioport.ports
local frame = 0
local out = io.open(os.getenv("OUT"), "w"); local bin = io.open(os.getenv("OUT") .. ".bin", "wb")
local seen = {}; local binpos = 0
local from, to = tonumber(os.getenv("DRAW_FROM") or "0"), tonumber(os.getenv("DRAW_TO") or "0")
local scene = os.getenv("SCENE") or "attract"
-- Read at the end of each frame from the blitter's own copy of the list it last ran (MAME copies the list when the
-- program starts the blitter: m_ram16_copy, at the list address m_gfx_addr_shadowcopy), so a list the program is
-- already rewriting for the next frame does not mix in. Upload pixels come from main RAM unless they differ there.
local items = m.devices[":blitter"].items
local copy, copy_addr = emu.item(items["0/m_ram16_copy"]), emu.item(items["0/m_gfx_addr_shadowcopy"])
local function w16(a) return copy:read(((a & 0x7FFFFF) >> 1) ~ 3) end
local function walk(base, draws)
  local a = base; local list = {}
  for n = 1, 6000 do
    local op = w16(a); local t = op & 0xF000
    if t == 0x1000 then
      if draws then local f = {}; for k = 0, 9 do f[#f + 1] = string.format("%x", w16(a + 2 * k)) end; list[#list + 1] = table.concat(f, ",") end
      a = a + 20
    elseif t == 0xC000 then a = a + 4
    elseif t == 0x2000 then
      local dx, dy, dimx, dimy = w16(a + 8) & 0x1fff, w16(a + 10) & 0xfff, (w16(a + 12) & 0x1fff) + 1, (w16(a + 14) & 0xfff) + 1
      local n2 = dimx * dimy
      local data = sp:read_range(a + 16, a + 16 + n2 * 2 - 1, 8)
      local ok = true
      for _, k in ipairs({0, n2 // 2, n2 - 1}) do
        if ((data:byte(2 * k + 1) << 8) | data:byte(2 * k + 2)) ~= w16(a + 16 + 2 * k) then ok = false end
      end
      if not ok then
        local t2 = {}
        for k = 0, n2 - 1 do local v = w16(a + 16 + 2 * k); t2[#t2 + 1] = string.char(v >> 8, v & 0xFF) end
        data = table.concat(t2)
      end
      local key = string.format("%d,%d,%d,%d", dx, dy, dimx, dimy)
      if not seen[key .. data] then seen[key .. data] = 1; bin:write(data); out:write(string.format("U %d %d %d %d %08X %d %d\n", dx, dy, dimx, dimy, a + 16, frame, binpos)); binpos = binpos + #data end
      a = a + 16 + n2 * 2
    else break end
  end
  return list
end
local last_base = -1
local function grab()
  local base = copy_addr:read(0) & 0x1FFFFFFF
  local draws = frame >= from and frame <= to and os.getenv("NODRAW") == nil
  local ok, l = pcall(walk, base, draws)
  if ok and draws then out:write(string.format("F %d %X %d\n", frame, base, #l)); for _, e in ipairs(l) do out:write("D " .. e .. "\n") end end
end
local plan = {}
local function at(f, fn) plan[f] = plan[f] or {}; table.insert(plan[f], fn) end
local function fld(p, n) return ports[p].fields[n] end
local function press(f, p, n, len) at(f, function() fld(p, n):set_value(1) end); at(f + (len or 6), function() fld(p, n):clear_value() end) end
local P1, STRIDE = 0x0C29D1D8, 0x2A0
if scene ~= "attract" then
  local t0 = 2400
  local two = scene == "entry2"
  press(t0, ":PORT_C", "Coin 1", 8); press(t0 + 30, ":PORT_C", "Coin 1", 8)
  press(t0 + 60, ":PORT_C", "1 Player Start", 8)
  if two then press(t0 + 90, ":PORT_C", "2 Players Start", 8) end
  for i = 0, 8 do press(t0 + 300 + i * 40, ":PORT_D", "P1 Button 1", 6); if two then press(t0 + 300 + i * 40, ":PORT_L", "P2 Button 1", 6) end end
  for f = t0 + 900, t0 + 3000 do -- no stock left (held: the stage start sets it again)
    at(f, function()
      if f == t0 + 900 then sp:write_u32(P1 + 0x290, 23456780); if two then sp:write_u32(P1 + STRIDE + 0x290, 12345670) end end
      sp:write_u8(P1 + 0x25A, 0); if two then sp:write_u8(P1 + STRIDE + 0x25A, 0) end
      if os.getenv("ALLCLEAR") then sp:write_u8(0x0C238020, 1) end -- the byte BL's ending sets (the row's colour)
    end)
  end
  -- the entry starts around frame 5,900 with these timings (research/phase58 README); ENTRY overrides
  local e = tonumber(os.getenv("ENTRY") or "5960")
  -- P1: Up held through the whole set twice (repeat), then letters A, B (Down from A), delete, C, and the timeout
  at(e, function() fld(":PORT_D", "P1 Up"):set_value(1) end); at(e + 400, function() fld(":PORT_D", "P1 Up"):clear_value() end)
  press(e + 420, ":PORT_D", "P1 Button 1", 4)
  press(e + 450, ":PORT_D", "P1 Down", 4); press(e + 470, ":PORT_D", "P1 Button 1", 4)
  press(e + 500, ":PORT_D", "P1 Button 2", 4)
  if two then for i = 0, 2 do press(e + 40 + i * 30, ":PORT_L", "P2 Down", 4); press(e + 55 + i * 30, ":PORT_L", "P2 Button 1", 4) end end
end
local log = io.open(os.getenv("OUT") .. ".state", "w")
emu.register_frame_done(function()
  frame = frame + 1
  grab()
  if plan[frame] then for _, fn in ipairs(plan[frame]) do fn() end end
  if frame % 30 == 0 then
    log:write(string.format("%d p1 %d %d %d p2 %d %d %d col %d stk %d\n", frame, sp:read_u32(P1 + 0x290), sp:read_u8(P1 + 0x28A), sp:read_u8(P1 + 0x25A),
      sp:read_u32(P1 + STRIDE + 0x290), sp:read_u8(P1 + STRIDE + 0x28A), sp:read_u8(P1 + STRIDE + 0x25A), sp:read_u8(0x0C238020), sp:read_u8(0x0C239483)))
    log:flush()
  end
  if frame >= from and frame <= to and frame % tonumber(os.getenv("SNAP") or "20") == 0 then m.video:snapshot() end
  if frame == tonumber(os.getenv("STOP")) then out:close(); bin:close(); log:close(); m:exit() end
end)
