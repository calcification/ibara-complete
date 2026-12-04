-- Play back a tools/mame_record.lua log in MAME: each frame gets the logged raw ports (coin and start, both players),
-- and each frame's scene, tick, seed, scores and rank are checked against the log (research/phase56).
--
--   IBARA_LOG=run.txt [OUT=check.txt] [MAXFRAME=n] mame ibara -nvram_directory EMPTY -cfg_directory EMPTY \
--     -noreadconfig -autoboot_delay 0 -autoboot_script tools/mame_playlog.lua
--
-- Prints the first frame that differs (or that every frame matched) and exits at the log's end. OUT lists every
-- differing frame (at most 50). The DIP switches must be the log's (its header).
assert(emu.romname() == "ibara", "run the original Ibara arcade set (ibara)")
local machine = manager.machine
local sp = machine.devices[":maincpu"].spaces["program"]
local ports = machine.ioport.ports
local SEED, SCENE, TICK, RANK = 0x0C1F6178, 0x0C392B08, 0x0C21F880, 0x0C27DFF8
local P1, STRIDE, SCORE = 0x0C283794, 0x280, 0x270

local rows = {}
for line in io.lines((assert(os.getenv("IBARA_LOG"), "set IBARA_LOG to a mame_record.lua log"))) do
  if line:sub(1, 1) ~= "#" then
    local f = {}
    for w in line:gmatch("%S+") do f[#f + 1] = w end
    rows[tonumber(f[1])] = f
  end
end
local MAXFRAME = tonumber(os.getenv("MAXFRAME") or "1e12")
local out = os.getenv("OUT") and assert(io.open(os.getenv("OUT"), "w"))

-- each input field of the three ports, set when its bits are low in the logged port (the inputs are active low)
local fields = {}
for _, tag in ipairs({":PORT_C", ":PORT_D", ":PORT_L"}) do
  local list = {}
  for _, field in pairs(ports[tag].fields) do list[#list + 1] = field end
  fields[tag] = list
end
local function set_port(tag, raw)
  for _, field in ipairs(fields[tag]) do
    if raw & field.mask == field.defvalue & field.mask then field:clear_value() else field:set_value(1) end
  end
end

local frame, bad, first_bad = 0, 0, nil
local function finish()
  local msg = first_bad and string.format("first differing frame %d (%d differing)", first_bad, bad)
    or string.format("all %d frames matched", frame)
  emu.print_info("mame_playlog: " .. msg)
  if out then out:write("# " .. msg .. "\n"); out:close() end
  machine:exit()
end

emu.register_frame_done(function()
  local f = rows[frame]
  if not f or frame > MAXFRAME then finish(); return end
  local now = {tostring(sp:read_u8(SCENE)), tostring(sp:read_u32(TICK)), string.format("%08x", sp:read_u32(SEED)),
    tostring(sp:read_u32(P1 + SCORE)), tostring(sp:read_u32(P1 + STRIDE + SCORE)), string.format("%x", sp:read_u32(RANK))}
  for k = 1, 6 do
    if now[k] ~= f[k + 1] then
      bad = bad + 1
      first_bad = first_bad or frame
      if out and bad <= 50 then
        out:write(string.format("%d log %s | play %s\n", frame, table.concat(f, " ", 2, 7), table.concat(now, " ")))
      end
      break
    end
  end
  -- the ports for the next frame, as logged at its end
  local nxt = rows[frame + 1]
  if nxt then
    set_port(":PORT_C", tonumber(nxt[10], 16)); set_port(":PORT_D", tonumber(nxt[11], 16))
    set_port(":PORT_L", tonumber(nxt[12], 16))
  end
  frame = frame + 1
end)
