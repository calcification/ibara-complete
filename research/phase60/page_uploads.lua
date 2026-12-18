-- MAME (ibara): log every blitter upload that touches one VRAM rectangle, with its frame, until frame STOP.
--   REGION="x0,y0,x1,y1" STOP=80710 OUT=uploads.txt mame ibara -autoboot_script page_uploads.lua -playback run.inp
-- OUT gets "U dx dy w h addr frame binpos" per new upload (an upload seen before at the same place is skipped);
-- OUT.bin gets their pixels (big-endian 16-bit), for research/phase20/map_uploads.py. The game publishes each
-- frame's blitter list at 0x0c392dd8; ops 0x1xxx (draw) are 20 bytes, 0xCxxx 4, 0x2xxx (upload) 16 + pixels.
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local x0, y0, x1, y1 = string.match(os.getenv("REGION"), "(%d+),(%d+),(%d+),(%d+)")
x0, y0, x1, y1 = tonumber(x0), tonumber(y0), tonumber(x1), tonumber(y1)
local stop = tonumber(os.getenv("STOP"))
local out = io.open(os.getenv("OUT"), "w"); local bin = io.open(os.getenv("OUT") .. ".bin", "wb"); local pos = 0
local f, last, seen = 0, -1, {}
local function w16(a) return sp:read_u16(a) end
local function scan(base)
  local a = base
  for _ = 1, 20000 do
    local t = w16(a) & 0xF000
    if t == 0x1000 then a = a + 20
    elseif t == 0xC000 then a = a + 4
    elseif t == 0x2000 then
      local dx, dy = w16(a + 8) & 0x1fff, w16(a + 10) & 0xfff
      local w, h = (w16(a + 12) & 0x1fff) + 1, (w16(a + 14) & 0xfff) + 1
      if dx < x1 and dx + w > x0 and dy < y1 and dy + h > y0 then
        local data = sp:read_range(a + 16, a + 16 + w * h * 2 - 1, 8); local k = dx .. "," .. dy .. data
        if not seen[k] then
          seen[k] = 1; bin:write(data)
          out:write(string.format("U %d %d %d %d %08X %d %d\n", dx, dy, w, h, a + 16, f, pos)); pos = pos + #data
        end
      end
      a = a + 16 + w * h * 2
    else break end
  end
end
emu.register_frame_done(function()
  f = f + 1
  local l = sp:read_u32(0x0c392dd8) & 0x1fffffff
  if l ~= last then last = l; scan(l) end
  if f == stop then out:close(); bin:close(); manager.machine:exit() end
end)
