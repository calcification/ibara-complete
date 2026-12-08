-- Test driver for tools/mame_record_bl.lua (research/noir): plays a short scripted Black Label game while the recorder
-- logs it, so the recorder, the .inp and the checks can be tried without a player.
--
--   IBARA_REC=run.txt DRIVE_FRAMES=12000 mame ibarablk -nodrc -nvram_directory EMPTY -cfg_directory EMPTY \
--     -noreadconfig -video none -sound none -nothrottle -record run.inp -autoboot_delay 0 \
--     -autoboot_script research/noir/drive_test.lua
--
-- Environment: RECORDER (the recorder's path; default tools/mame_record_bl.lua from MAME's cwd), DRIVE_FRAMES (exit
-- after this many frames, default 12000), SHIP (0..7: ship << 2 | type, default 0), BOOT (frame of the coin, 1500).
-- The inputs are a fixed pattern (sweeps, shot held, a bomb now and then): no game state is read to choose them, so
-- the same frames get the same inputs on every run.
dofile(os.getenv("RECORDER") or "tools/mame_record_bl.lua")
local machine = manager.machine
local ports = machine.ioport.ports
local function fld(p, n) return ports[p].fields[n] end
local MAXF = tonumber(os.getenv("DRIVE_FRAMES") or "12000")
local SHIP = tonumber(os.getenv("SHIP") or "0")
local BOOT = tonumber(os.getenv("BOOT") or "1500")
local plan = {}
local function at(f, fn) plan[f] = plan[f] or {}; table.insert(plan[f], fn) end
local function press(f, p, n, len)
  at(f, function() fld(p, n):set_value(1) end)
  at(f + (len or 6), function() fld(p, n):clear_value() end)
end
press(BOOT, ":PORT_C", "Coin 1", 8)
press(BOOT + 60, ":PORT_C", "1 Player Start", 8)
-- the select screen (tools/mame_replay.lua's sequence): Right for the second ship, Button 1 opens TYPE A-D, Down per
-- type, Button 1 confirms
local t = BOOT + 400
if SHIP >= 4 then press(t, ":PORT_D", "P1 Right", 6); t = t + 50 end
press(t + 10, ":PORT_D", "P1 Button 1", 6); t = t + 50
for _ = 1, SHIP & 3 do press(t, ":PORT_D", "P1 Down", 6); t = t + 20 end
press(t + 30, ":PORT_D", "P1 Button 1", 6)
local play0 = t + 200
local DIRS = {"P1 Left", "P1 Right", "P1 Up", "P1 Down"}
local frame = 0
emu.register_frame_done(function()
  frame = frame + 1
  if plan[frame] then for _, fn in ipairs(plan[frame]) do fn() end end
  if frame >= play0 then
    local k = frame - play0
    fld(":PORT_D", "P1 Button 1"):set_value(1)  -- shot held (Black Label's XTC builds while it is held)
    local d = (k // 90) % 6  -- left, right, left, up, right, down: a few seconds each way
    local want = ({1, 2, 1, 3, 2, 4})[d + 1]
    for i, n in ipairs(DIRS) do
      if i == want and (k % 90) < 40 then fld(":PORT_D", n):set_value(1) else fld(":PORT_D", n):clear_value() end
    end
    if k % 1500 == 700 then fld(":PORT_D", "P1 Button 2"):set_value(1) end
    if k % 1500 == 708 then fld(":PORT_D", "P1 Button 2"):clear_value() end
  end
  if frame >= MAXF then machine:exit() end
end)
