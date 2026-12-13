-- Each player's state at every frame of a recorded Ibara run, played back from its .inp (a two-player run's joins and
-- continues happen while the other player plays, so no held screen marks them: tools/mame_to_replay.py --players).
--
--   mame ibara -playback run.inp -exit_after_playback -autoboot_script mame_players.lua   (IBARA_PLAYERS=out.txt)
--
-- One line per frame, numbered as tools/mame_record.lua's: frame, then per player the record's first word (+0x00, bit
-- 31: in play) and lives (+0x26C), then the credit count 0x0C26C878 and the tick 0x0C21F880 (to check the playback
-- against the log). Nothing is written into the game.
assert(emu.romname() == "ibara", "run the original Ibara arcade set (ibara)")
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local P1, STRIDE, LIVES, CREDITS, TICK = 0x0C283794, 0x280, 0x26C, 0x0C26C878, 0x0C21F880
local out = assert(io.open(os.getenv("IBARA_PLAYERS") or "players.txt", "w"))
out:write("# frame word1 lives1 word2 lives2 credits tick\n")
local frame = 0
emu.register_frame_done(function()
  out:write(string.format("%d %08x %d %08x %d %d %d\n", frame, sp:read_u32(P1), sp:read_u32(P1 + LIVES),
    sp:read_u32(P1 + STRIDE), sp:read_u32(P1 + STRIDE + LIVES), sp:read_u8(CREDITS), sp:read_u32(TICK)))
  frame = frame + 1
  if frame % 600 == 0 then out:flush() end
end)
PLAYERS_STOP = emu.add_machine_stop_notifier(function() out:close() end)
