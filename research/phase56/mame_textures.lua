-- The arcade's texture residency table (0x0C38BC64, 512 halfwords: 0x8000 | id queued, 0x4000 | id uploading, id
-- resident) during a run's -playback, for tools/mame_to_replay.py --textures (research/phase56). No -debug: it only
-- reads memory, so the playback keeps the run's timing.
--   QOUT=textures.txt mame ibara -nvram_directory NV -cfg_directory CFG -input_directory DIR -playback run.inp \
--     -exit_after_playback -noreadconfig -autoboot_delay 0 -autoboot_script research/phase56/mame_textures.lua
-- Lines (a frame whose table or stage tick changed): frame scene tick script_cursor slot:value ...
local SH = manager.machine.system.name == "ibarao" and 0x30 or 0 -- ibarao (2005): data from 0x0C160000 on lies 0x30 later (research/phase61)
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local out = assert(io.open(os.getenv("QOUT"), "w"))
local frame, prev, ptick = 0, {}, nil
emu.register_frame_done(function()
  local scene, tick = sp:read_u8((0x0C392B08 + SH)), sp:read_u32((0x0C21F880 + SH))
  local ch = {}
  for i = 0, 511 do
    local v = sp:read_u16((0x0C38BC64 + SH) + 2*i)
    if prev[i] ~= v then ch[#ch+1] = string.format("%d:%04x", i, v) end
    prev[i] = v
  end
  if #ch > 0 or tick ~= ptick then
    out:write(string.format("%d %d %d %08x %s\n", frame, scene, tick, sp:read_u32((0x0C2859A0 + SH)), table.concat(ch, " ")))
  end
  ptick = tick
  frame = frame + 1
end)
QSTOP = emu.add_machine_stop_notifier(function() out:close() end)
