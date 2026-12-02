-- Per-update work counts for the arcade cost model (research/phase51). Runs a fixture and adds a feature log:
--   FIXTURE=research/phase22/cv1000_stage6.lua FEATURES=out.csv mame ibara ... -autoboot_script research/phase51/features.lua
-- One row per gameplay tick (0x0C21F880), sampled at the end of the refresh in which the tick changed:
--   tick, hitboxes (active shot hitbox entries in the collision table 0x0C217A04, the bank of the previous tick's
--   parity: the update that just ran tested that one), hitboxes_next (the other bank, being filled for the next),
--   enemies (192 x 0xB4 at 0x0C26CD40, bit 31), bullets (256 x 0x54 at 0x0C27E0FC, bit 31),
--   shots (2 x 16 x 0x34 at 0x0C285318, nonzero first word)
dofile(assert(os.getenv("FIXTURE"), "set FIXTURE to the fixture script"))
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(assert(os.getenv("FEATURES"), "set FEATURES"), "w"))
out:write("tick,hitboxes,hitboxes_next,enemies,bullets,shots\n")
local LOGIC, last = 0x0C21F880, nil
emu.register_frame_done(function()
  local t = sp:read_u32(LOGIC)
  if t == last then return end
  last = t
  local bank, other = 0x0C217A04 + ((t - 1) & 1) * 10240, 0x0C217A04 + (t & 1) * 10240
  local hb, hn, en, bu, sh = 0, 0, 0, 0, 0
  for k = 0, 127 do
    if sp:read_u32(bank + k * 80) & 0x08000000 ~= 0 then hb = hb + 1 end
    if sp:read_u32(other + k * 80) & 0x08000000 ~= 0 then hn = hn + 1 end
  end
  for k = 0, 191 do if sp:read_u32(0x0C26CD40 + k * 0xB4) & 0x80000000 ~= 0 then en = en + 1 end end
  for k = 0, 255 do if sp:read_u32(0x0C27E0FC + k * 0x54) & 0x80000000 ~= 0 then bu = bu + 1 end end
  for k = 0, 31 do if sp:read_u32(0x0C285318 + k * 0x34) ~= 0 then sh = sh + 1 end end
  out:write(string.format("%d,%d,%d,%d,%d,%d\n", t, hb, hn, en, bu, sh))
  out:flush()
end)
