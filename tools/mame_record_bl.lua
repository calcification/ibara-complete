-- Record an Ibara Kuro Black Label arcade run in MAME, for a PS2 Noir replay made from it (the arcade is the
-- reference: research/noir). The Black Label twin of tools/mame_record.lua: the same columns, from Black Label's RAM.
--
--   mame ibarablk -nodrc -nvram_directory EMPTY_NV -cfg_directory EMPTY_CFG \
--        -autoboot_script mame_record_bl.lua -record run.inp
--
-- Play as usual: insert a coin, start, pick a ship and type, play. Quit MAME when done (Esc); the log is closed then.
-- Writes ibarablk_run_<date>_<time>.txt in MAME's working folder (IBARA_REC=path to choose another), one line per
-- frame:
--
--   frame scene tick seed score1 score2 rank in1 in2 portC portD portL frames select fighter1 fighter2
--
--   frame        refreshes since the machine started (the boot is frame 0)
--   scene, tick  the stage byte 0x0C3C4170 (2..7 Stages 1-6) and the gameplay tick 0x0C2380B0
--   seed, rank   0x0C207578, 0x0C297A3C (hex): each update's checks for the playback
--   score1/2     both players' scores (+0x290; the records are 0x2A0 apart from 0x0C29D1D8)
--   in1, in2     each player's input words as the game computed them on its last pass, +0x24C..+0x253 (held, pressed,
--                held on, released; hex, four 16-bit words: Black Label widened Ibara's bytes for its four buttons,
--                0x10 A, 0x20 B, 0x40 C, 0x80 D). Logs before v2 held +0x24C..+0x24F only (held and pressed).
--   portC/D/L    the raw input ports (coin and start, player 1, player 2; hex), what the cabinet sent
--   frames       the game's frame counter 0x0C2B039C (its main loop's passes since boot)
--   select       the ship select screen's flag 0x0C3C86AC (nonzero while it is open; hex)
--   fighter1/2   each player's +0x04, ship * 4 + type (0..7: ship 0 types A-D, ship 1 types A-D), what the select
--                screen chose; the PS2 replay header's fighter word uses the same numbers
--
-- The addresses are the original Ibara's (tools/mame_record.lua) moved to Black Label by the routine matcher
-- (research/phase11/out/ibara_vs_ibarablk_ram_map.csv) and checked in MAME (research/noir/README.md).
-- The header lists MAME's version, the set, and every input port's value at the first frame (the DIP switches).
-- Nothing is written into the game. Record with -nodrc from empty nvram and cfg folders (research/phase56: a -nodrc
-- run replays exactly on another machine; a recompiler run does not).
assert(emu.romname() == "ibarablk", "run the Black Label arcade set (ibarablk, 2006/02/06. MASTER VER.)")
local machine = manager.machine
local sp = machine.devices[":maincpu"].spaces["program"]
local ports = machine.ioport.ports
local SEED, SCENE, TICK, RANK, FRAMES = 0x0C207578, 0x0C3C4170, 0x0C2380B0, 0x0C297A3C, 0x0C2B039C
local SELECT = 0x0C3C86AC
local P1, STRIDE, SCORE, INPUT, FIGHTER = 0x0C29D1D8, 0x2A0, 0x290, 0x24C, 0x04

local path = os.getenv("IBARA_REC") or os.date("ibarablk_run_%Y%m%d_%H%M%S.txt")
local out = assert(io.open(path, "w"))
out:write(string.format("# ibarablk mame_record v2\n# mame %s\n# set %s\n", emu.app_version(), emu.romname()))
local names = {}
for tag in pairs(ports) do names[#names + 1] = tag end
table.sort(names)
local function port(tag) local p = ports[tag]; return p and p:read() or 0 end
local frame, wrote_ports = 0, false

local function bytes_at(a, n)
  local s = {}
  for k = 0, n - 1 do s[#s + 1] = string.format("%02x", sp:read_u8(a + k)) end
  return table.concat(s)
end

emu.register_frame_done(function()
  if not wrote_ports then
    for _, tag in ipairs(names) do out:write(string.format("# port %s %x\n", tag, port(tag))) end
    out:write("# frame scene tick seed score1 score2 rank in1 in2 portC portD portL frames select fighter1 fighter2\n")
    wrote_ports = true
  end
  out:write(string.format("%d %d %d %08x %d %d %x %s %s %x %x %x %d %x %d %d\n", frame, sp:read_u8(SCENE),
    sp:read_u32(TICK), sp:read_u32(SEED), sp:read_u32(P1 + SCORE), sp:read_u32(P1 + STRIDE + SCORE), sp:read_u32(RANK),
    bytes_at(P1 + INPUT, 8), bytes_at(P1 + STRIDE + INPUT, 8), port(":PORT_C"), port(":PORT_D"), port(":PORT_L"),
    sp:read_u32(FRAMES), sp:read_u32(SELECT), sp:read_u32(P1 + FIGHTER), sp:read_u32(P1 + STRIDE + FIGHTER)))
  frame = frame + 1
  if frame % 600 == 0 then out:flush() end
end)

REC_STOP = emu.add_machine_stop_notifier(function()  -- kept in a global: MAME drops a notifier nothing refers to
  out:write(string.format("# end frame %d\n", frame))
  out:close()
end)
emu.print_info("mame_record_bl: writing " .. path)
