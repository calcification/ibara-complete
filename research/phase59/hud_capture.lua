-- Phase 59 HUD capture (MAME ibarablk -autoboot_script): OUT=log FRAMES=a,b,... [STOP=n] [HACKF=f HLV= HBO= HFR=]
-- state line every 30 frames (OUT.state); at each FRAMES frame a snapshot, the draw list (D lines) and an S state line;
-- U lines + OUT.bin: every distinct blitter upload since power-on (build_hud_atlas.py). HACKF: force player 1 lives,
-- bombs, fragments for the 5 frames up to f (a display test; the run diverges after it).
local m = manager.machine; local sp = m.devices[":maincpu"].spaces["program"]
local frame = 0
local out = io.open(os.getenv("OUT"), "w"); local bin = io.open(os.getenv("OUT") .. ".bin", "wb")
local seen = {}; local binpos = 0
local want = {}
for f in string.gmatch(os.getenv("FRAMES") or "", "%d+") do want[tonumber(f)] = true end
local stop = tonumber(os.getenv("STOP"))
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
local P1, STRIDE = 0x0C29D1D8, 0x2A0
local function st()
  local s = string.format("%d boss %d row %x hide %x", frame, sp:read_u8(0x0C175064), sp:read_u32(0x0C3CC30C), sp:read_u32(0x0C3C86AC))
  for p = 0, 1 do
    local r = P1 + p * STRIDE
    s = s .. string.format(" | p%d on %x ship %x sc %d lv %d bo %d fr %d wp %d", p + 1, sp:read_u32(r), sp:read_u32(r + 4), sp:read_u32(r + 0x290), sp:read_u8(r + 0x25A), sp:read_u8(r + 0x25D), sp:read_u8(r + 0x25E), sp:read_u8(r + 0x26F))
  end
  s = s .. " | stk"
  for k = 0, 6 do s = s .. " " .. sp:read_u32(0x0C22E028 + 4 * k) end
  return s
end
local log = io.open(os.getenv("OUT") .. ".state", "w")
local hackf = tonumber(os.getenv("HACKF") or "-100")
emu.register_frame_done(function()
  frame = frame + 1
  if frame >= hackf - 4 and frame <= hackf then
    sp:write_u8(P1 + 0x25A, tonumber(os.getenv("HLV") or "7")); sp:write_u8(P1 + 0x25D, tonumber(os.getenv("HBO") or "5")); sp:write_u8(P1 + 0x25E, tonumber(os.getenv("HFR") or "33"))
  end
  local draws = want[frame] ~= nil
  local base = copy_addr:read(0) & 0x1FFFFFFF
  local ok, l = pcall(walk, base, draws)
  if ok and draws then out:write(string.format("F %d %X %d\n", frame, base, #l)); for _, e in ipairs(l) do out:write("D " .. e .. "\n") end; out:write("S " .. st() .. "\n"); m.video:snapshot() end
  if frame % 30 == 0 then log:write(st() .. "\n"); log:flush() end
  if frame == stop then out:close(); bin:close(); log:close(); m:exit() end
end)
