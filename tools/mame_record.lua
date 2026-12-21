-- Record an Ibara arcade run in MAME, for a PS2 replay made from it (the arcade is the reference: research/phase56).
--
--   mame ibara -autoboot_script mame_record.lua [-record run.inp]
--
-- Play as usual: insert a coin, start, play. Quit MAME when done (Esc); the log is closed then. Writes
-- ibara_run_<date>_<time>.txt in MAME's working folder (IBARA_REC=path to choose another), one line per frame:
--
--   frame scene tick seed score1 score2 rank in1 in2 portC portD portL frames
--
--   frame        refreshes since the machine started (the boot is frame 0)
--   scene, tick  0x0C392B08 (2..7 Stages 1-6) and the gameplay tick 0x0C21F880
--   seed, rank   0x0C1F6178, 0x0C27DFF8 (hex): each update's checks for the playback
--   score1/2     both players' scores (+0x270)
--   in1, in2     each player's input bytes as the game computed them on its last pass, +0x24C..+0x24F (held, pressed,
--                held on, released; hex, one byte each)
--   portC/D/L    the raw input ports (coin and start, player 1, player 2; hex), what the cabinet sent
--   frames       the game's frame counter 0x0C286298 (its main loop's passes since boot; a boss fires on its parity):
--                the PS2 replay starts its own (0x00338CDC) there
--
-- The header lists MAME's version, the set, and every input port's value at the first frame (the DIP switches). Nothing
-- is written into the game. Use fresh settings (an empty nvram and cfg folder, the default DIP switches) unless the
-- run is meant to use others; the header records them either way.
assert(emu.romname() == "ibara" or emu.romname() == "ibarao", "run the Ibara arcade set (ibara, or ibarao: the 2005 program)")
local SH = emu.romname() == "ibarao" and 0x30 or 0 -- ibarao (2005): data from 0x0C160000 on lies 0x30 later (research/phase61)
local machine = manager.machine
local sp = machine.devices[":maincpu"].spaces["program"]
local ports = machine.ioport.ports
local SEED, SCENE, TICK, RANK, FRAMES = (0x0C1F6178 + SH), (0x0C392B08 + SH), (0x0C21F880 + SH), (0x0C27DFF8 + SH), (0x0C286298 + SH)
local P1, STRIDE, SCORE, INPUT = (0x0C283794 + SH), 0x280, 0x270, 0x24C

local path = os.getenv("IBARA_REC") or os.date("ibara_run_%Y%m%d_%H%M%S.txt")
local out = assert(io.open(path, "w"))
out:write(string.format("# ibara mame_record v1\n# mame %s\n# set %s\n", emu.app_version(), emu.romname()))
local names = {}
for tag in pairs(ports) do names[#names + 1] = tag end
table.sort(names)
local function port(tag) local p = ports[tag]; return p and p:read() or 0 end
local frame, wrote_ports = 0, false

local function input_bytes(p)
  local a = P1 + p * STRIDE + INPUT
  return string.format("%02x%02x%02x%02x", sp:read_u8(a), sp:read_u8(a + 1), sp:read_u8(a + 2), sp:read_u8(a + 3))
end

emu.register_frame_done(function()
  if not wrote_ports then
    for _, tag in ipairs(names) do out:write(string.format("# port %s %x\n", tag, port(tag))) end
    out:write("# frame scene tick seed score1 score2 rank in1 in2 portC portD portL frames\n")
    wrote_ports = true
  end
  out:write(string.format("%d %d %d %08x %d %d %x %s %s %x %x %x %d\n", frame, sp:read_u8(SCENE), sp:read_u32(TICK),
    sp:read_u32(SEED), sp:read_u32(P1 + SCORE), sp:read_u32(P1 + STRIDE + SCORE), sp:read_u32(RANK),
    input_bytes(0), input_bytes(1), port(":PORT_C"), port(":PORT_D"), port(":PORT_L"), sp:read_u32(FRAMES)))
  frame = frame + 1
  if frame % 600 == 0 then out:flush() end
end)

REC_STOP = emu.add_machine_stop_notifier(function()  -- kept in a global: MAME drops a notifier nothing refers to
  out:write(string.format("# end frame %d\n", frame))
  out:close()
end)
emu.print_info("mame_record: writing " .. path)
