-- Per-update rows of an arcade run, in tools/arcade_sync.lua's format, for comparing a PS2 replay made from the run
-- (tools/mame_to_replay.py) with the run itself. Writes nothing into the game: play the run's own input file
-- (research/phase56) with this as the autoboot script.
--
--   ROWS=rows.txt mame ibara -nvram_directory NV -cfg_directory EMPTY -noreadconfig -input_directory DIR \
--     -playback run1.inp -exit_after_playback -autoboot_delay 0 -autoboot_script tools/mame_rows.lua
--
-- Row n is the state after n updates of the replay, which starts at the first update that begins in Stage 1 (rpl.c
-- game_start); row 0, the start, is not written (that update has already run when it is found).
-- Columns: update seed scene tick x y score enemies bullets enemy_type_sum rank(hex) lives script(hex) clock refresh
assert(emu.romname() == "ibara", "run the original Ibara arcade set (ibara)")
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local SEED, SCENE, LOGIC, RANK = 0x0C1F6178, 0x0C392B08, 0x0C21F880, 0x0C27DFF8
local SCRIPT, CLOCK = 0x0C2859A0, 0x0C283CA4
local P1, SCORE, LIVES = 0x0C283794, 0x270, 0x26C
local ENEMIES, BULLETS = 0x0C26CD40, 0x0C27E0FC
local out = assert(io.open(assert(os.getenv("ROWS"), "set ROWS to the output file"), "w"))
local refresh, base, last, prev_scene, prev_tick = 0, nil, nil, nil, nil

local function row(n)
  local en, ty, bu = 0, 0, 0
  for k = 0, 191 do
    local a = ENEMIES + k * 0xB4
    if sp:read_u32(a) & 0x80000000 ~= 0 then en = en + 1; ty = ty + sp:read_u32(a + 4) end
  end
  for k = 0, 255 do
    if sp:read_u32(BULLETS + k * 0x54) & 0x80000000 ~= 0 then bu = bu + 1 end
  end
  out:write(string.format("%d %08x %d %d %d %d %d %d %d %d %x %d %08x %d %d\n", n, sp:read_u32(SEED), sp:read_u8(SCENE),
    sp:read_u32(LOGIC), sp:read_u32(P1 + 0x10) >> 16, sp:read_u32(P1 + 0x14) >> 16, sp:read_u32(P1 + SCORE),
    en, bu, ty, sp:read_u32(RANK), sp:read_u8(P1 + LIVES), sp:read_u32(SCRIPT), sp:read_i16(CLOCK), refresh))
end

emu.register_frame_done(function()
  local scene, tick = sp:read_u8(SCENE), sp:read_u32(LOGIC)
  if not base then
    -- the replay starts at the first update that begins in Stage 1 (rpl.c game_start): the previous frame's state
    if prev_scene == 2 and scene == 2 and tick ~= prev_tick then
      base = prev_tick
      out:write(string.format("# start refresh %d tick %d\n", refresh - 1, base))
      last = tick
      row(tick - base)
    end
  elseif tick ~= last then
    last = tick
    row(tick - base)
  end
  prev_scene, prev_tick = scene, tick
  refresh = refresh + 1
  if refresh % 600 == 0 then out:flush() end
end)

ROWS_STOP = emu.add_machine_stop_notifier(function() out:close() end)  -- a global: MAME drops a notifier nothing refers to
