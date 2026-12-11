local m = manager.machine; local sp = m.devices[":maincpu"].spaces["program"]
local frame = 0
local out = io.open(os.getenv("OUT"), "w"); local bin = io.open(os.getenv("OUT") .. ".bin", "wb"); local seen = {}; local binpos = 0
local function w16(a) return sp:read_u16(a) end
local function scan(base)
  local a = base; local list = {}
  for n = 1, 4000 do
    local op = w16(a); local t = op & 0xF000
    if t == 0x1000 then local f = {}; for k = 0, 9 do f[#f + 1] = string.format("%x", w16(a + 2 * k)) end; list[#list + 1] = table.concat(f, ","); a = a + 20
    elseif t == 0xC000 then a = a + 4
    elseif t == 0x2000 then
      local dx, dy, dimx, dimy = w16(a + 8) & 0x1fff, w16(a + 10) & 0xfff, (w16(a + 12) & 0x1fff) + 1, (w16(a + 14) & 0xfff) + 1
      local key = string.format("%d,%d,%d,%d", dx, dy, dimx, dimy)
      if a + 16 + dimx * dimy * 2 > 0x0C800000 then break end
      local data = sp:read_range(a + 16, a + 16 + dimx * dimy * 2 - 1, 8)
      if not seen[key .. data] then seen[key .. data] = 1; bin:write(data); out:write(string.format("U %d %d %d %d %08X %d %d\n", dx, dy, dimx, dimy, a + 16, frame, binpos)); binpos = binpos + #data end
      a = a + 16 + dimx * dimy * 2
    else break end
  end
  return list
end
local lastkey = {}
local function grab()
    for _, b in ipairs({0x0C3CC400, 0x0C46C500}) do
      local ok, l = pcall(scan, b); if not ok then l = {} end; local key = table.concat(l, ";")
      if #l > 0 and lastkey[b] ~= key then lastkey[b] = key; out:write(string.format("F %d %X %d\n", frame, b, #l)); for _, e in ipairs(l) do out:write("D " .. e .. "\n") end end
    end
end
emu.register_frame_done(function()
  frame = frame + 1
  grab()
  if frame % 60 == 0 then m.video:snapshot() end
  if frame == tonumber(os.getenv("STOP")) then out:close(); bin:close(); m:exit() end
end)
