-- Black Label's random draws by caller (research/noir): every call of rand 0x0C0C2360 between frames F0 and F1 of a
-- playback writes "R frame caller(pr)" (a call from the bounded draw rand_n 0x0C062780 is logged there instead, as
-- "N frame caller"), and every frame "F frame scene tick seed". Needs -debug -debugger none.
--   OUT=rand.txt F0=3280 F1=3400 mame ibarablk ... -debug -debugger none -playback run.inp \
--     -autoboot_script research/noir/bl_rand_callers.lua
local dbg = manager.machine.debugger
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(assert(os.getenv("OUT"), "set OUT"), "w"))
local F0, F1 = tonumber(os.getenv("F0") or "0"), tonumber(os.getenv("F1") or "1000")
local seen, frame, on = 0, 0, false
dbg:command("g")
BLR_FRAME = emu.add_machine_frame_notifier(function()
  local log = dbg.consolelog
  for i = seen + 1, #log do
    local l = log[i]
    local k = l:match("^([RN]) ")
    if k then out:write(string.format("%s %d %s\n", k, frame, l:sub(3))) end
  end
  seen = #log
  out:write(string.format("F %d %d %d %08x\n", frame, sp:read_u8(0x0C3C4170), sp:read_u32(0x0C2380B0), sp:read_u32(0x0C207578)))
  frame = frame + 1
  if frame == F0 and not on then dbg:command('bpset 0c0c2360,(pr<0c062780)||(pr>0c0627a0),{printf "R %08x",pr;g}')
    dbg:command('bpset 0c062780,1,{printf "N %08x %d",pr,r4;g}'); on = true end
  if frame == F1 then out:close(); manager.machine:exit() end
end)
