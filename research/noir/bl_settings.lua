-- Black Label's test-menu settings for a playback (research/noir/README.md, "Other settings"), then another script:
--
--   BL_SETTINGS=difficulty,extend,players,continue BL_SCRIPT=tools/mame_rows.lua \
--     cv1k ibarablk ... -playback run.inp -autoboot_script research/noir/bl_settings.lua
--
--   difficulty  0-7 (SUPER EASY .. 3 NORMAL .. 7 UNBELIEVABLE): 0x0C234C04
--   extend      Black Label's extend code 0-18 (0 none, 1-9 every n x 10,000,000, 10-18 once at (n - 9) x
--               10,000,000): 0x0C234BA8, and the first extend 0x0C3C4150 and interval 0x0C2B181C that the boot's
--               0C065A30 derives from it
--   players     ships - 1, 0-5 (factory 2): 0x0C239483
--   continue    1 FREE PLAY (10, the factory setting), 0 DISABLE: 0x0C3CA6F8
--
-- The test menu's DIP SWITCH SETTING screen writes these into the EEPROM; the boot unpacks them to the addresses
-- above (0C0654D0), which the game reads (MAME watchpoints on run 1). This script writes them every frame from the
-- boot on, so a playback of a run recorded on the factory settings plays the same inputs under others, and every
-- pass of the pipeline (the run log, the rows, the gates) sees the same game. The PS2 replay of such a playback takes
-- the same settings (tools/mame_to_replay.py --bl-settings).
local set = {}
for v in assert(os.getenv("BL_SETTINGS"), "set BL_SETTINGS"):gmatch("%d+") do set[#set + 1] = tonumber(v) end
local difficulty, extend, players, continue = set[1], set[2], set[3], set[4]
assert(difficulty and difficulty <= 7 and extend and extend <= 18 and players and players <= 5 and continue
       and continue <= 1, "BL_SETTINGS: difficulty 0-7, extend 0-18, players 0-5, continue 0-1")
local first, interval = 0xFFFFFFFF, 1000000000
if extend >= 1 and extend <= 9 then
  first, interval = extend * 10000000, extend * 10000000
elseif extend >= 10 then
  first = (extend - 9) * 10000000
end
local space = manager.machine.devices[":maincpu"].spaces["program"]
local function apply()
  space:write_u8(0x0C234C04, difficulty)
  space:write_u8(0x0C234BA8, extend)
  space:write_u32(0x0C3C4150, first)
  space:write_u32(0x0C2B181C, interval)
  space:write_u8(0x0C239483, players)
  space:write_u8(0x0C3CA6F8, continue == 1 and 10 or 0)
end
BL_SETTINGS_NOTIFIER = emu.add_machine_frame_notifier(apply)
dofile(assert(os.getenv("BL_SCRIPT"), "set BL_SCRIPT to the script to run after the settings"))
