-- Resume a naturally reached stage checkpoint and record one boss HP source.
local machine = manager.machine
local space = machine.devices[":maincpu"].spaces.program
local function required(name)
  local value = assert(os.getenv(name), "set " .. name)
  return value
end

local checkpoint = required("RESUME_STATE")
local stage = assert(tonumber(required("STAGE")))
local seed = assert(tonumber(required("SEED")))
local target = assert(tonumber(required("BOSSTYPE")))
local gauge = tonumber(os.getenv("GAUGE_HP") or "")
local stop = tonumber(os.getenv("MAXFRAMES") or "18000")
local held = machine.ioport.ports[":PORT_D"].fields["P1 Button 1"]
local output = required("OUT")
local temporary = output .. ".partial"
local out = assert(io.open(temporary, "w"))
local frame, resumed, started = 0, 0, false
local seen = {}
local trace_loadout = os.getenv("TRACE_LOADOUT") == "1"
local trace_clock = os.getenv("TRACE_CLOCK") == "1"
local game_tick = 0x0C2380B0
local p1 = 0x0C29D1D8
local last_loadout
local contact_dir = os.getenv("CONTACT_OUT")
local close_contacts
if contact_dir then
  assert(target > 0, "CONTACT_OUT requires a specific BOSSTYPE")
  local contacts = dofile("research/phase31/bl_contacts.lua")
  close_contacts = contacts(machine.devices[":maincpu"], contact_dir, function() return resumed end, target)
end

local function finish(why)
  if close_contacts then close_contacts() end
  out:write("# ", why, "\n")
  out:close()
  assert(os.rename(temporary, output))
  machine:exit()
end

emu.register_frame_done(function()
  frame = frame + 1
  if frame == 1 then
    held:set_value(1)
    machine:load(checkpoint)
    return
  end
  local active_stage = space:read_u8(0x0C3C4170)
  if not started then
    if active_stage ~= stage then
      if frame > 120 then finish("checkpoint did not reach the requested stage") end
      return
    end
    space:write_u32(0x0C207578, seed)
    out:write(string.format("# stage %d seed %d\n", stage - 1, seed))
    if trace_clock then out:write("# refresh slot hp subtype game_tick part_x part_y p1_x p1_y\n") end
    started = true
  end
  if active_stage ~= stage then finish("stage ended"); return end
  if resumed >= stop then finish("sample limit"); return end
  space:write_u8(0x0C29D460, 240)
  space:write_u32(0x0C297A3C, 0x800000)
  space:write_u8(0x0C29D433, 2)
  if trace_loadout then
    local loadout = string.format("%d %d %d %d", space:read_u8(p1 + 0x26C), space:read_u8(p1 + 0x26D),
                                  space:read_u8(p1 + 0x26E), space:read_u8(p1 + 0x26F))
    if loadout ~= last_loadout then
      out:write(string.format("# loadout %d %s\n", resumed, loadout))
      last_loadout = loadout
    end
  end
  if trace_clock or resumed % 4 == 0 then
    for slot = 0, 191 do
      local part = 0x0C286578 + 0xB4 * slot
      if space:read_u32(part) & 0x80000000 ~= 0 then
        local kind, subtype = space:read_u32(part + 4), space:read_u32(part + 8)
        local hp = space:read_u16(part + 0x3C)
        if target == 0 then
          local value = space:read_u32(part + 0x40)
          local id = string.format("%d/%d", kind, subtype)
          if value >= 50000 and not seen[id] then
            out:write(string.format("# candidate %d %d %d %d %d %d\n", resumed, slot, kind, subtype, hp, value))
            seen[id] = true
          end
        elseif kind == target and subtype == 0 then
          if gauge then hp = space:read_u32(gauge) end
          out:write(string.format("%d %d %d 00000000", resumed, slot, hp))
          if trace_clock then
            out:write(string.format(" %d %d %d %d %d", space:read_u32(game_tick),
                                    space:read_i32(part + 0x24), space:read_i32(part + 0x28),
                                    space:read_i32(p1 + 0x10), space:read_i32(p1 + 0x14)))
          end
          out:write("\n")
          if hp > 0 then seen[slot] = true end
          if hp == 0 and seen[slot] then finish("observed zero HP"); return end
        end
      end
    end
  end
  resumed = resumed + 1
end)
