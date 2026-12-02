-- Loop-level work counts for the arcade cost model (research/phase51, step 2c). Same use as features.lua:
--   FIXTURE=research/phase22/cv1000_stage6.lua FEATURES=out.csv mame ibara ... -autoboot_script research/phase51/features2.lua
-- One row per gameplay tick (0x0C21F880), sampled at the end of the refresh in which the tick changed. Columns are the
-- iteration counts of the hot loops, read from the same tables the routines walk:
--   hitboxes / hitboxes_next   active entries of the collision table 0x0C217A04 (bank of the previous / this tick)
--   subrects / subrects_next   their rectangles (list at entry +28, 4 words each, ends at a zero word): 0x0C05ED70
--                              sweeps all 192 enemy slots once per rectangle
--   matched / matched_next     rectangle x enemy pairs passing 0x0C05ED70's tests ((enemy word 0 & mask) == mask,
--                              mask 0x01000000 or 0x03000000 by hitbox flag bit 15, table 0x0C162C90; byte +0xA9 >=
--                              byte +0xAB)
--   pairrects / pairrects_next the same pairs weighted by the enemy's rectangle count (the inner box tests)
--   enemies, enemy_rects       192 x 0xB4 at 0x0C26CD40 (bit 31) and their rectangles
--   bullets, bullet_rects      256 x 0x54 at 0x0C27E0FC (bit 31) and their rectangles (list at +28)
--   groups, group_rects        256 x 0x54 at 0x0C38C064 (word 0 nonzero; 0x0C06C3D0 sweeps all 256 per rectangle)
--   g0..g7                     those entries by word 1 (0x0C06C730, called per entry, sweeps all 256 for word 1 == 3)
--   shots                      2 x 16 x 0x34 at 0x0C285318 (nonzero first word)
--   s1r/s1p/s1q_a/_b           0x0C05E6E0: rectangles of the player shots in the bank of the previous (a) / this (b) tick
--                              parity, rectangle x enemy pairs (flag 0x02000000), pairs weighted by enemy rectangles
--   s2r/s2p/s2q_a/_b           0x0C05EAA0: the same for the 48-entry table 0x0C21F8A0
--   h4r/h4p/h4q_a/_b           0x0C05F020: rectangles of hitboxes flagged 0x04000000, x bullets flagged 0x01000000,
--                              weighted by bullet rectangles (list at +32)
--   fx, fx_new, fx_scan, ...   effects table 0x0C275E1C (see the code below)
--   <table>_b0..b31            in-use entries of each table with that bit of word 0 set (most routines sweep a whole
--                              table and work on the entries whose flags match)
dofile(assert(os.getenv("FIXTURE"), "set FIXTURE to the fixture script"))
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(assert(os.getenv("FEATURES"), "set FEATURES"), "w"))
out:write("tick,hitboxes,hitboxes_next,subrects,subrects_next,matched,matched_next,pairrects,pairrects_next," ..
          "enemies,enemy_rects,bullets,bullet_rects,groups,group_rects,shots,g0,g1,g2,g3,g4,g5,g6,g7," ..
          "s1r_a,s1p_a,s1q_a,s1r_b,s1p_b,s1q_b,s2r_a,s2p_a,s2q_a,s2r_b,s2p_b,s2q_b,h4r_a,h4p_a,h4q_a,h4r_b,h4p_b,h4q_b," ..
          "fx,fx_new,fx_scan,fx_cursor,fx_cursor2,fx0,fx1,fx2,fx3,fx4,fx5,fx6,fx7,fx8,fx9,fx10,fx11")
local TABLES = { -- name, base, count, stride: per-bit counts of word 0 over in-use entries (word 0 nonzero)
  {"en", 0x0C26CD40, 192, 0xB4}, {"bu", 0x0C27E0FC, 256, 0x54}, {"gr", 0x0C38C064, 256, 0x54},
  {"fxb", 0x0C275E1C, 512, 56}, {"hba", 0x0C217A04, 128, 80}, {"hbb", 0x0C217A04 + 10240, 128, 80},
}
for _, tb in ipairs(TABLES) do for b = 0, 31 do out:write(string.format(",%s_b%d", tb[1], b)) end end
out:write("\n")
local LOGIC, last = 0x0C21F880, nil
-- AREA=path (optional): the blitter statistics of each draw list, keyed by the gameplay tick current when it was
-- submitted (the list of update t goes out at tick t + 1), for runs whose fixture does not log them
local area_out, capture, area_seen = nil, nil, {}
if os.getenv("AREA") then
  local workload = dofile("research/phase22/cv1000_workload.lua")
  capture = workload.attach(manager.machine)
  capture.enabled = true
  area_out = assert(io.open(os.getenv("AREA"), "w"))
  area_out:write("logic,draws,visible_draws,dest_vram_blocks,list_bytes,upload_bytes\n")
end
local fx_prev = {}
local function rects(list, cap)
  if list < 0x0C000000 or list >= 0x0D000000 then return 0 end
  local n = 0
  while n < (cap or 64) and sp:read_u32(list + n * 16) & 0x0FFFFFFF ~= 0 do n = n + 1 end
  return n
end
local function plain_rects(list)
  if list < 0x0C000000 or list >= 0x0D000000 then return 0 end
  local n = 0
  while n < 64 and sp:read_u32(list + n * 16) ~= 0 do n = n + 1 end
  return n
end
emu.register_frame_done(function()
  local t = sp:read_u32(LOGIC)
  if capture then
    for _, job in ipairs(capture:take_frame()) do
      if job.list and not area_seen[t] then
        area_seen[t] = true
        area_out:write(string.format("%d,%d,%d,%d,%d,%d\n", t, job.list.draws, job.list.visible_draws,
          job.list.dest_vram_blocks, job.list.list_bytes, job.list.upload_bytes))
        area_out:flush()
      end
    end
  end
  if t == last then return end
  last = t
  -- enemies: flags and rectangle counts
  local en, er, ef, ern = 0, 0, {}, {}
  for k = 0, 191 do
    local a = 0x0C26CD40 + k * 0xB4
    local f = sp:read_u32(a)
    if f & 0x80000000 ~= 0 then
      en = en + 1
      local r = plain_rects(sp:read_u32(a + 28))
      er = er + r
      local live = sp:read_u8(a + 0xA9) >= sp:read_u8(a + 0xAB)
      ef[#ef + 1] = live and f or 0; ern[#ern + 1] = r
    end
  end
  local function bank(b)
    local hb, sr, m, pr = 0, 0, 0, 0
    for k = 0, 127 do
      local a = b + k * 80
      local f = sp:read_u32(a)
      if f & 0x08000000 ~= 0 then
        hb = hb + 1
        local r = plain_rects(sp:read_u32(a + 28))
        sr = sr + r
        local mask = ((f >> 15) & 1) == 1 and 0x03000000 or 0x01000000
        local mm, mr = 0, 0
        for i = 1, #ef do
          if ef[i] & mask == mask then mm = mm + 1; mr = mr + ern[i] end
        end
        m = m + r * mm; pr = pr + r * mr
      end
    end
    return hb, sr, m, pr
  end
  local hb, sr, m, pr = bank(0x0C217A04 + ((t - 1) & 1) * 10240)
  local hn, srn, mn, prn = bank(0x0C217A04 + (t & 1) * 10240)
  local bu, br = 0, 0
  for k = 0, 255 do
    local a = 0x0C27E0FC + k * 0x54
    if sp:read_u32(a) & 0x80000000 ~= 0 then bu = bu + 1; br = br + plain_rects(sp:read_u32(a + 28)) end
  end
  local gr, grr, g = 0, 0, {0, 0, 0, 0, 0, 0, 0, 0}
  for k = 0, 255 do
    local a = 0x0C38C064 + k * 0x54
    if sp:read_u32(a) ~= 0 then
      gr = gr + 1; grr = grr + rects(sp:read_u32(a + 28))
      local s = sp:read_u32(a + 4)
      if s < 8 then g[s + 1] = g[s + 1] + 1 end
    end
  end
  local sh = 0
  for k = 0, 31 do if sp:read_u32(0x0C285318 + k * 0x34) ~= 0 then sh = sh + 1 end end
  -- player shot tables tested by 0x0C05E6E0 (16 per bank) and 0x0C05EAA0 (48 per bank): flag 0x08000000, rectangles
  -- through the sprite tables (0x0C16BEAC[+4] -> [+8] -> [+12] -> list at +4), each against all 192 enemy slots;
  -- pairs with enemies flagged 0x02000000 (and the 0xA9 >= 0xAB test), weighted by enemy rectangles
  local function shotbank(b, n)
    local r, p, q = 0, 0, 0
    for k = 0, n - 1 do
      local a = b + k * 0x34
      if sp:read_u32(a) & 0x08000000 ~= 0 then
        local t1 = sp:read_u32(0x0C16BEAC + sp:read_u32(a + 4) * 8)
        local nr = 0
        if t1 >= 0x0C000000 and t1 < 0x0D000000 then
          local r11 = sp:read_u32(t1 + sp:read_u32(a + 8) * 16)
          if r11 >= 0x0C000000 and r11 < 0x0D000000 then
            nr = plain_rects(sp:read_u32(r11 + sp:read_u32(a + 12) * 8 + 4))
          end
        end
        r = r + nr
        for i = 1, #ef do if ef[i] & 0x02000000 ~= 0 then p = p + nr; q = q + nr * ern[i] end end
      end
    end
    return r, p, q
  end
  local s1 = {}
  for _, par in ipairs({(t - 1) & 1, t & 1}) do
    local r, p, q = shotbank(0x0C285318 + par * 0x340, 16); s1[#s1 + 1] = r; s1[#s1 + 1] = p; s1[#s1 + 1] = q
  end
  for _, par in ipairs({(t - 1) & 1, t & 1}) do
    local r, p, q = shotbank(0x0C21F8A0 + par * 0x9C0, 48); s1[#s1 + 1] = r; s1[#s1 + 1] = p; s1[#s1 + 1] = q
  end
  -- 0x0C05F020: hitboxes flagged 0x04000000, each rectangle against all 256 bullets; pairs with bullets flagged
  -- 0x01000000, weighted by the bullet's rectangles (list at +32)
  local bf, brn = {}, {}
  for k = 0, 255 do
    local a = 0x0C27E0FC + k * 0x54
    local f = sp:read_u32(a)
    if f & 0x01000000 ~= 0 then bf[#bf + 1] = 1; brn[#brn + 1] = plain_rects(sp:read_u32(a + 32)) end
  end
  for _, par in ipairs({(t - 1) & 1, t & 1}) do
    local r, p, q = 0, 0, 0
    for k = 0, 127 do
      local a = 0x0C217A04 + par * 10240 + k * 80
      if sp:read_u32(a) & 0x04000000 ~= 0 then
        local nr = plain_rects(sp:read_u32(a + 28))
        r = r + nr; p = p + nr * #bf
        for i = 1, #brn do q = q + nr * brn[i] end
      end
    end
    s1[#s1 + 1] = r; s1[#s1 + 1] = p; s1[#s1 + 1] = q
  end
  out:write(string.format("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,",
    t, hb, hn, sr, srn, m, mn, pr, prn, en, er, bu, br, gr, grr, sh, g[1], g[2], g[3], g[4], g[5], g[6], g[7], g[8]))
  -- effects: 512 x 56 at 0x0C275E1C (word 0 nonzero = in use; 0x40000000 = drawn by 0x0C0AD2A0, which sweeps all 512
  -- per call). 0x0C0AA550 / 0x0C0AA630 allocate by scanning from the cursor 0x0C275DC4 for free slots, then (cursor 512)
  -- from 0x0C393082 for evictable ones: fx_new = slots in use now that were free at the previous tick, fx_scan = the
  -- highest such slot + 1; fx0..fx11 = in-use entries by word 1
  local fx, fxn, fxs, ft, cur = 0, 0, 0, {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}, {}
  for k = 0, 511 do
    local a = 0x0C275E1C + k * 56
    local w = sp:read_u32(a)
    if w ~= 0 then
      fx = fx + 1
      if not fx_prev[k] then fxn = fxn + 1; fxs = k + 1 end
      local ty = sp:read_u32(a + 4)
      if ty < 12 then ft[ty + 1] = ft[ty + 1] + 1 end
      cur[k] = true
    end
  end
  fx_prev = cur
  s1[#s1 + 1] = fx; s1[#s1 + 1] = fxn; s1[#s1 + 1] = fxs
  s1[#s1 + 1] = sp:read_u16(0x0C275DC4); s1[#s1 + 1] = sp:read_u16(0x0C393082)
  for i = 1, 12 do s1[#s1 + 1] = ft[i] end
  for _, tb in ipairs(TABLES) do
    local bits = {}
    for b = 0, 31 do bits[b] = 0 end
    for k = 0, tb[3] - 1 do
      local w = sp:read_u32(tb[2] + k * tb[4])
      if w ~= 0 then for b = 0, 31 do if w & (1 << b) ~= 0 then bits[b] = bits[b] + 1 end end end
    end
    for b = 0, 31 do s1[#s1 + 1] = bits[b] end
  end
  out:write(table.concat(s1, ",") .. "\n")
  out:flush()
end)
