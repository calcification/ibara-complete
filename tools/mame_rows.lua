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
-- The header's "# p1start" line is player 1's record (0x280 bytes, words) at the start of the first update: the
-- position and its history that tools/mame_to_replay.py --arcade-start writes into the replay's start state; "# p2start"
-- player 2's (a side 2 run starts from it; the rows' x, y, score and lives follow player 2 when only player 2 is in at
-- the start). "# rankstep" (Ibara only) is the time creep's step 0x0C393068 (the PS2's 0x00338EB8, the start state's
-- rank0[3]). "# camera0"
-- is the camera then; "# residue" the slot bytes no spawn clears (bullets +0x51, list-B shots +0x30, enemies +0x98,
-- P2's position, enemies +0x86 and +0x8A, the 0x50 shots' +0x4C and +0x4E as halfwords; hex, in apply_kuro_patch.py grid_residue's order), which a coin after the
-- attract demo has from the demo, not the boot (run 4).
--
-- POOLS=FILE also writes each row's pool fingerprints (tools/pool_state.py: update, then per pool the live count
-- and the fingerprint sum in hex; players shotsb enemies bullets items effects shotsc), as rpl.c RPL_XTRACE_POOLS does.
-- POOLS_DUMP="n0 n1[,n0 n1...]" also writes those pools whole for updates n0..n1 to FILE.dump ("tick pool words..."
-- lines, for tools/pool_state.py detail). ROWS_STOP_AT=n ends the run after row n.
--
-- Black Label (ibarablk, research/noir): the same rows from Black Label's RAM, for a Noir replay made from a
-- tools/mame_record_bl.lua run. Its addresses are the ibara ones moved by the routine matcher
-- (research/phase11/out/ibara_vs_ibarablk_ram_map.csv); the player record is 0x2A0 bytes with lives at +0x25A and the
-- score at +0x290 (checked in MAME). Its players pool fingerprint is not comparable with the PS2's yet (other
-- fields). Its '# residue' line holds the same fields from Black Label's own slots (the same records and offsets; P2's
-- position at its 0x2A0 stride), which a Noir replay carries (format 1008).
local BL = emu.romname() == "ibarablk"
assert(BL or emu.romname() == "ibara" or emu.romname() == "ibarao", "run the Ibara arcade set (ibara or ibarao) or Black Label (ibarablk)")
local SH = emu.romname() == "ibarao" and 0x30 or 0 -- ibarao (2005): data from 0x0C160000 on lies 0x30 later (research/phase61)
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local SEED, SCENE, LOGIC, RANK = (0x0C1F6178 + SH), (0x0C392B08 + SH), (0x0C21F880 + SH), (0x0C27DFF8 + SH)
local SCRIPT, CLOCK = (0x0C2859A0 + SH), (0x0C283CA4 + SH)
local P1, SCORE, LIVES = (0x0C283794 + SH), 0x270, 0x26C
local ENEMIES, BULLETS = (0x0C26CD40 + SH), (0x0C27E0FC + SH)
local SHOTSB, SHOTSC, ITEMS, EFFECTS, CAMERA, PSTRIDE = (0x0C21F8A0 + SH), (0x0C217A04 + SH), (0x0C38C064 + SH), (0x0C275E1C + SH), (0x0C3929E0 + SH), 0x280
if BL then
  SEED, SCENE, LOGIC, RANK = (0x0C207578 + SH), (0x0C3C4170 + SH), (0x0C2380B0 + SH), (0x0C297A3C + SH)
  SCRIPT, CLOCK = (0x0C2ABAA4 + SH), (0x0C29D728 + SH)
  P1, SCORE, LIVES = (0x0C29D1D8 + SH), 0x290, 0x25A
  ENEMIES, BULLETS = (0x0C286578 + SH), (0x0C297B40 + SH)
  SHOTSB, SHOTSC, ITEMS, EFFECTS, CAMERA, PSTRIDE = (0x0C2380D0 + SH), (0x0C229004 + SH), (0x0C3BC7CC + SH), (0x0C28F65C + SH), (0x0C3C4048 + SH), 0x2A0
end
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
-- 1: bytes swapped against the PS2's; 2: halves swapped; 3: the first half's bytes swapped; the arcade side reads the word)
local POOL_DEF = {
  {"players", (0x0C283794 + SH), 0x280, 2, {0x008, 0x010, 0x014, 0x22C, 0x3260, 0x1264, 0x270}},
  {"shotsb", (0x0C21F8A0 + SH), 0x34, 96, {0x000, 0x004, 0x008, 0x00C, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x202C}},
  {"enemies", (0x0C26CD40 + SH), 0xB4, 192, {0x004, 0x008, 0x024, 0x028, 0x1098, 0x109C}},
  {"bullets", (0x0C27E0FC + SH), 0x54, 256, {0x000, 0x004, 0x008, 0x010, 0x028, 0x02C, 0x030, 0x034}},
  {"items", (0x0C38C064 + SH), 0x54, 320, {0x000, 0x004, 0x008, 0x00C, 0x028, 0x02C, 0x030, 0x034, 0x038, 0x03C, 0x040}},
  {"effects", (0x0C275E1C + SH), 0x38, 576, {0x000, 0x004, 0x008, 0x00C, 0x010, 0x014}},
  {"shotsc", (0x0C217A04 + SH), 0x50, 256, {0x000}},
}
if BL then  -- Black Label's bases (research/noir); the player record is 0x2A0 bytes, its score at +0x290
  local bases = {P1, SHOTSB, ENEMIES, BULLETS, ITEMS, EFFECTS, SHOTSC}
  for i, p in ipairs(POOL_DEF) do p[2] = bases[i] end
  POOL_DEF[1][3] = PSTRIDE
  POOL_DEF[5][3] = 0x60  -- BL's item records are 0x60 bytes (its spawner 0C07CD80), ibara's 0x54
  POOL_DEF[1][5] = {0x008, 0x010, 0x014, 0x22C, 0x3260, 0x1264, 0x290}
end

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
  local text, dump = table.concat(cols, " ") .. "\n", nil
  if dump_out and dumping(n) then
    local tick, lines = sp:read_u32(LOGIC), {}
    for _, p in ipairs(POOL_DEF) do
      local w = {}
      for o = 0, p[3] * p[4] - 4, 4 do w[#w + 1] = string.format("%08x", sp:read_u32(p[2] + o)) end
      lines[#lines + 1] = tick .. " " .. p[1] .. " " .. table.concat(w, " ") .. "\n"
    end
    dump = table.concat(lines)
  end
  return text, dump
end
local refresh, base, last, prev_scene, prev_tick = 0, nil, nil, nil, nil
local ROWP = P1  -- the player the rows follow: player 2's record when only player 2 is in at the start (a side 2 run)

local function row(n)
  local en, ty, bu = 0, 0, 0
  for k = 0, 191 do
    local a = ENEMIES + k * 0xB4
    if sp:read_u32(a) & 0x80000000 ~= 0 then en = en + 1; ty = ty + sp:read_u32(a + 4) end
  end
  for k = 0, 255 do
    if sp:read_u32(BULLETS + k * 0x54) & 0x80000000 ~= 0 then bu = bu + 1 end
  end
  local r = {n = n, seed = sp:read_u32(SEED), row = string.format("%d %08x %d %d %d %d %d %d %d %d %x %d %08x %d %d\n", n, sp:read_u32(SEED),
    sp:read_u8(SCENE), sp:read_u32(LOGIC), sp:read_u32(ROWP + 0x10) >> 16, sp:read_u32(ROWP + 0x14) >> 16,
    sp:read_u32(ROWP + SCORE), en, bu, ty, sp:read_u32(RANK), sp:read_u8(ROWP + LIVES), sp:read_u32(SCRIPT),
    sp:read_i16(CLOCK), refresh)}
  if pools_out then r.pools, r.dump = pools_row(n) end
  return r
end

local function put(r)
  out:write(r.row)
  if r.pools then pools_out:write(r.pools) end
  if r.dump then dump_out:write(r.dump); dump_out:flush() end
  if stop_at and r.n >= stop_at then manager.machine:exit() end
end

-- ROWS_AT_END=1: row n is the state at the last frame before update n + 1 that has drawn nothing more (after the
-- update and the frames without an update that follow it, as the PS2's rows: a death's freeze); else the frame update
-- n ran in.
local at_end = os.getenv("ROWS_AT_END") == "1"
local pending

local p2_prev  -- player 2's record then ('# p2start': a side 2 run's start state)
local p1_prev  -- player 1's record (0x280 bytes as words) at the end of the frame before: the start state
local camera_prev  -- the camera scroll (0x0C3929E0, PS2 0x00338DD4) then: ground enemies are placed against it
local residue_prev  -- the slot bytes no spawn clears, in apply_kuro_patch.py grid_residue's order (after its grid masks)
local function residue()
  local b = {}
  for i = 0, 255 do b[#b + 1] = string.format("%02x", sp:read_u8(BULLETS + i * 0x54 + 0x51)) end
  for i = 0, 95 do b[#b + 1] = string.format("%02x", sp:read_u8(SHOTSB + i * 0x34 + 0x30)) end
  for i = 0, 191 do b[#b + 1] = string.format("%02x", sp:read_u8(ENEMIES + i * 0xB4 + 0x98)) end
  b[#b + 1] = string.format("%08x%08x", sp:read_u32(P1 + PSTRIDE + 0x10), sp:read_u32(P1 + PSTRIDE + 0x14))
  for i = 0, 191 do b[#b + 1] = string.format("%04x", sp:read_u16(ENEMIES + i * 0xB4 + 0x86)) end
  for i = 0, 191 do b[#b + 1] = string.format("%04x", sp:read_u16(ENEMIES + i * 0xB4 + 0x8A)) end
  for i = 0, 255 do b[#b + 1] = string.format("%08x", sp:read_u32(SHOTSC + i * 0x50 + 0x4C)) end
  -- format 1022: the enemies' +0x3E (Black Label's per-flash damage cap; no spawn clears it), after the residue
  for i = 0, 191 do b[#b + 1] = string.format("%04x", sp:read_u16(ENEMIES + i * 0xB4 + 0x3E)) end
  return table.concat(b)
end
local ended = false
emu.register_frame_done(function()
  local scene, tick = sp:read_u8(SCENE), sp:read_u32(LOGIC)
  if ended then return end
  if base and scene < 2 then
    -- the play has ended (mame_to_replay.py stops there too): a log kept running past game over goes back to the
    -- attract, whose demo counts the same ticks again and would overwrite the game's rows
    ended = true
    if pending then put(pending) end
    pending = nil
    return
  end
  if not base then
    -- the replay starts at the first update that begins in Stage 1 (rpl.c game_start): the previous frame's state
    if prev_scene == 2 and scene == 2 and tick ~= prev_tick then
      base = prev_tick
      if sp:read_u32(P1) & 0x80000000 == 0 and sp:read_u32(P1 + PSTRIDE) & 0x80000000 ~= 0 then ROWP = P1 + PSTRIDE end
      out:write(string.format("# start refresh %d tick %d%s\n", refresh - 1, base, at_end and " rows at end" or ""))
      if p1_prev then out:write("# p1start ", p1_prev, "\n") end
      if p2_prev then out:write("# p2start ", p2_prev, "\n") end
      if not BL then out:write(string.format("# rankstep %08x\n", sp:read_u32((0x0C393068 + SH)))) end
      if camera_prev then out:write(string.format("# camera0 %08x\n", camera_prev)) end
      if residue_prev then out:write("# residue ", residue_prev, "\n") end
      last = tick
      if at_end then pending = row(tick - base) else put(row(tick - base)) end
    end
  elseif tick ~= last then
    last = tick
    if at_end then
      if pending then put(pending) end
      pending = row(tick - base)
    else
      put(row(tick - base))
    end
  elseif at_end and pending and sp:read_u32(SEED) == pending.seed then
    pending = row(last - base)  -- a frame without an update that draws nothing: the row follows it (a slowdown
  end                           -- frame that has begun the next update's draws does not)
  if not base and scene == 2 then
    local w = {}
    for o = 0, PSTRIDE - 4, 4 do w[#w + 1] = string.format("%08x", sp:read_u32(P1 + o)) end
    p1_prev = table.concat(w, " ")
    w = {}
    for o = 0, PSTRIDE - 4, 4 do w[#w + 1] = string.format("%08x", sp:read_u32(P1 + PSTRIDE + o)) end
    p2_prev = table.concat(w, " ")
    camera_prev = sp:read_u32(CAMERA)
    residue_prev = residue()
  end
  prev_scene, prev_tick = scene, tick
  refresh = refresh + 1
  if refresh % 600 == 0 then
    out:flush()
    if pools_out then pools_out:flush() end
  end
end)

ROWS_STOP = emu.add_machine_stop_notifier(function()
  if pending then put(pending) end
  out:close()
  if pools_out then pools_out:close() end
  if dump_out then dump_out:close() end
end)  -- a global: MAME drops a notifier nothing refers to
