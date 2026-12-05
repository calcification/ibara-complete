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
--
-- POOLS=FILE also writes each row's pool fingerprints (tools/pool_state.py: update, then per pool the live count
-- and the fingerprint sum in hex; players shotsb enemies bullets items effects), as rpl.c RPL_XTRACE_POOLS does.
-- POOLS_DUMP="n0 n1[,n0 n1...]" also writes those pools whole for updates n0..n1 to FILE.dump ("tick pool words..."
-- lines, for tools/pool_state.py detail). ROWS_STOP_AT=n ends the run after row n.
assert(emu.romname() == "ibara", "run the original Ibara arcade set (ibara)")
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local SEED, SCENE, LOGIC, RANK = 0x0C1F6178, 0x0C392B08, 0x0C21F880, 0x0C27DFF8
local SCRIPT, CLOCK = 0x0C2859A0, 0x0C283CA4
local P1, SCORE, LIVES = 0x0C283794, 0x270, 0x26C
local ENEMIES, BULLETS = 0x0C26CD40, 0x0C27E0FC
local out = assert(io.open(assert(os.getenv("ROWS"), "set ROWS to the output file"), "w"))
local pools_out = os.getenv("POOLS") and assert(io.open(os.getenv("POOLS"), "w"))
local dump_out, dump_ranges = nil, {}
if pools_out and os.getenv("POOLS_DUMP") then
  for a, b in os.getenv("POOLS_DUMP"):gmatch("(%d+)%s+(%d+)") do dump_ranges[#dump_ranges + 1] = {tonumber(a), tonumber(b)} end
  dump_out = assert(io.open(os.getenv("POOLS") .. ".dump", "w"))
end
local stop_at = tonumber(os.getenv("ROWS_STOP_AT") or "")

local function dumping(n)
  for _, r in ipairs(dump_ranges) do
    if n >= r[1] and n <= r[2] then return true end
  end
  return false
end
-- tools/pool_state.py POOLS and FIELDS: base, stride, records, then the arcade offset | layout << 12 (0: the word;
-- 1: bytes swapped against the PS2's; 2: halves swapped)
local POOL_DEF = {
  {"players", 0x0C283794, 0x280, 2, {0x008, 0x010, 0x014, 0x22C, 0x230, 0x234, 0x238, 0x23C, 0x240, 0x244, 0x248, 0x2260, 0x1264, 0x270}},
  {"shotsb", 0x0C21F8A0, 0x34, 96, {0x000, 0x004, 0x008, 0x00C, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x202C}},
  {"enemies", 0x0C26CD40, 0xB4, 192, {0x004, 0x008, 0x00C, 0x024, 0x028, 0x1098, 0x109C}},
  {"bullets", 0x0C27E0FC, 0x54, 256, {0x000, 0x004, 0x008, 0x00C, 0x010, 0x028, 0x02C, 0x030, 0x034}},
  {"items", 0x0C38C064, 0x54, 256, {0x000, 0x004, 0x008, 0x00C, 0x028, 0x02C, 0x030, 0x034, 0x038, 0x03C, 0x040}},
  {"effects", 0x0C275E1C, 0x38, 576, {0x000, 0x004, 0x008, 0x00C, 0x010, 0x014, 0x018, 0x01C, 0x028}},
}

local function pools_row(n)
  local cols = {tostring(n)}
  for _, p in ipairs(POOL_DEF) do
    local live, h = 0, 0
    for s = 0, p[4] - 1 do
      local rec = p[2] + s * p[3]
      if sp:read_u32(rec) & 0x80000000 ~= 0 then
        local x = ((s + 1) * 0x9E3779B1) & 0xFFFFFFFF
        for _, f in ipairs(p[5]) do
          x = ((x ~ sp:read_u32(rec + (f & 0xFFF))) * 0x01000193) & 0xFFFFFFFF
          x = x ~ (x >> 15)
        end
        live = live + 1
        h = (h + x) & 0xFFFFFFFF
      end
    end
    cols[#cols + 1] = string.format("%d %08x", live, h)
  end
  pools_out:write(table.concat(cols, " "), "\n")
  if dump_out and dumping(n) then
    local tick = sp:read_u32(LOGIC)
    for _, p in ipairs(POOL_DEF) do
      local w = {}
      for o = 0, p[3] * p[4] - 4, 4 do w[#w + 1] = string.format("%08x", sp:read_u32(p[2] + o)) end
      dump_out:write(tick, " ", p[1], " ", table.concat(w, " "), "\n")
    end
    dump_out:flush()
  end
end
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
  if pools_out then pools_row(n) end
  if stop_at and n >= stop_at then manager.machine:exit() end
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
  if refresh % 600 == 0 then
    out:flush()
    if pools_out then pools_out:flush() end
  end
end)

ROWS_STOP = emu.add_machine_stop_notifier(function()
  out:close()
  if pools_out then pools_out:close() end
  if dump_out then dump_out:close() end
end)  -- a global: MAME drops a notifier nothing refers to
