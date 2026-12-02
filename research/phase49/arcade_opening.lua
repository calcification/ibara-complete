-- Native original Ibara opening. Use fresh cfg and nvram directories.
-- OUT is the trace path. SHOT_AT is the gameplay tick after which to hold shot; omit for idle.
-- Columns match arcade_trace_ps2.py --opening. The arcade has no disc wait word.
assert(emu.romname() == "ibara", "use original Ibara")
local machine = manager.machine
local space = machine.devices[":maincpu"].spaces["program"]
local ports = machine.ioport.ports
local coin = ports[":PORT_C"].fields["Coin 1"]
local start = ports[":PORT_C"].fields["1 Player Start"]
local shot = ports[":PORT_D"].fields["P1 Button 1"]
local shot_at = tonumber(os.getenv("SHOT_AT"))
local out = assert(io.open(assert(os.getenv("OUT"), "set the trace path"), "w"))
local frame, last_scene, last_tick = 0, nil, nil
local P1 = 0x0C283794

emu.register_frame_done(function()
  frame = frame + 1
  if frame == 2400 then coin:set_value(1) elseif frame == 2408 then coin:clear_value() end
  if frame == 2460 then start:set_value(1) elseif frame == 2468 then start:clear_value() end
  if frame <= 2460 then return end
  local scene = space:read_u8(0x0C392B08)
  local tick = space:read_u32(0x0C21F880)
  if scene ~= 1 and scene ~= 2 then return end
  if scene ~= last_scene or tick ~= last_tick then
    out:write(string.format("%d %d %08x %d - %08x %08x %04x %d %d %d %d\n", tick, scene,
      space:read_u32(0x0C27DFF8), space:read_u32(0x0C393068), space:read_u32(0x0C2859A0),
      space:read_u32(P1), space:read_u16(P1 + 0x24C), space:read_u8(P1 + 600),
      space:read_u8(P1 + 601), space:read_u8(P1 + 602), space:read_u8(P1 + 603)))
    last_scene, last_tick = scene, tick
  end
  if scene == 2 then
    out:close()
    machine:exit()
  elseif shot_at and tick >= shot_at then
    shot:set_value(1)
  end
end)
