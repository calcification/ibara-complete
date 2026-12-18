-- Play a PS2 Arcade replay in MAME's original Ibara (ibara, U4 CRC d5fb6657) in lockstep and log the arcade's state
-- per update, to compare with the PS2's own per-update trace (rpl.c RPL_XTRACE; tools/arcade_sync.py).
--
--   REPLAY=run.txt OUT=arcade.txt mame ibara -rompath ROMS -nothrottle -video none -sound none -skip_gameinfo \
--     -noreadconfig -cfg_directory FRESH_CFG -nvram_directory FRESH_NVRAM -nonvram_save -autoboot_delay 0 \
--     -autoboot_script tools/arcade_sync.lua
--
-- The arcade resets its random seed at every game start (seed 0), the PS2 does not; and the PS2's opening waits for
-- the disc, so Stage 1 (scene 2) starts there with the player already flown in. At the arcade's first Stage 1 update
-- this script gives the arcade the PS2 replay's start state (seed, rank, P1 position), then feeds one recorded update
-- per arcade game update (the gameplay tick 0x0C21F880). OUT: one line per update, the state at its start:
--   update seed scene tick x y score enemies bullets enemy_type_sum rank(hex) lives script(hex) clock refresh
-- Environment: INJECT=0 skips the start state (to see the raw difference); MAXUPD stops early.
-- PADLOG=path logs the controls held on every frame from the coin on, for tools/pcb_inputs.py (the PCB input
-- player, docs/PCB_INPUT_PLAYER.md). Only a run that wrote nothing into the game (INJECT=0, none of the diagnostics
-- below) is a valid source for the board: its header says so.
-- LOADER_GATES=path (optional): use the Stage 1 FF27 interval from arcade_trace_ps2.py in a separate diagnostic run.
-- MATCH_RESIDENCY=1 also delays the opening wave of enemy type 76 until its first recorded ready check.
-- RANK_TRACE=ps2.txt copies the PS2 rank into MAME before each update (diagnostic only).
-- COMBAT_OUT=path logs live enemy and bullet records in updates 600..799.
-- COIN_AT=refresh puts the coin in at another refresh than 2400 (Start 60 refreshes later), for a longer attract.
-- CLEAR_FREE=1 zeroes the free enemy slots and 0x50 shots at the first Stage 1 update, as the PS2 has them. The
-- arcade's spawners leave some fields as the slot's last user left them (the parent of a type 18/19 sub-24 part, the
-- distance at +0x50, a homing shot's target +0x46), and what the attract left there depends on how long it ran
-- (research/phase49, "Update 1118").
-- CLEAR_P2=1 zeroes the absent player's record (P2: 0x0C283794 + 0x280, 0x280 bytes) at the first Stage 1 update of a one-player game,
-- as the PS2 has it. The arcade leaves the attract demo's P2 there (its position depends on COIN_AT), and enemies that
-- alternate their aim between the players (0x0C057430 toggles +0x9E when neither has flag 0x04000000) turn toward it
-- (research/phase49, "Update 1900").
-- START_STAGE=2..6 STAGE_STATE=path: test-only native later-stage entry
-- using a stage-relative REPLAY created by research/phase53/export_stage.py.
-- MATCH_STAGE_LOADER=1 matches the PS2 opening loader wait for diagnostic comparisons.
-- TYPE13_LANE_TRACE=combat.txt matches the first type-13 plane's initial Y for the combat experiment.
-- Its modified command timing makes that run unsuitable as the native arcade cadence reference.
--
-- Black Label (ibarablk, research/noir): the same lockstep for a PS2 Noir replay (tools/replay_inputs.py "mode noir")
-- in MAME's ibarablk, chosen by the set. Its addresses are tools/mame_rows.lua's (the player record 0x2A0 bytes, lives
-- +0x25A, score +0x290); the frame counter is 0x0C2B039C. The ship is picked on Black Label's select screen (the
-- replay's "fighter", ship * 4 + type, as tools/mame_replay.lua navigates it), confirmed so that Stage 1 starts near
-- the replay's tick0; the buttons of the replay's first update are held from the moment the select screen closes.
-- Black Label's four buttons: the replay word's 0x10 (A, shot) and 0x20 (B, bomb) are Buttons 1 and 2, its 0x80 (BL's
-- C, full auto) Button 3 and its 0x40 (BL's D) Button 4 (tools/mame_to_replay.py noir_words); 0x100 (Black Label's own
-- Start bit, in replays made from a BL run) and 0x200 are Start. START_ROWS, CLEAR_FREE, CLEAR_P2, MATCH_TICK, RANK_TRACE,
-- CONTINUES, KINDS_OUT, COMBAT_OUT and PADLOG work as for ibara; the Stage 1 loader diagnostics, later-stage entry and
-- FRAMES_ADDR are ibara only. A live Noir recording starts from zeroed slots (game_start.c clears them and RNG ARCADE
-- writes no boot copy in Noir unless the replay carries a BL run's own, format 1008): START_ROWS=zero writes that
-- (a residue of zeros, P2's position 0).
local BL = emu.romname() == "ibarablk"
assert(BL or emu.romname() == "ibara", "use the original Ibara arcade set (ibara) or Black Label (ibarablk)")
local machine = manager.machine
local sp = machine.devices[":maincpu"].spaces["program"]
local ports = machine.ioport.ports
local SEED, SCENE, LOGIC, RANK = 0x0C1F6178, 0x0C392B08, 0x0C21F880, 0x0C27DFF8
local SCRIPT, CLOCK = 0x0C2859A0, 0x0C283CA4
local P1, STRIDE = 0x0C283794, 0x280
local SCORE, LIVES = 0x270, 0x26C  -- the PS2 record's +0x280 / +0x27C (its tail is 0x10 further on)
-- the frame counter (every main-loop pass), the camera, list-B shots, the select screen's flag (Black Label)
local FRAME_COUNTER, CAMERA, SHOTSB, SELECT = 0x0C286298, 0x0C3929E0, 0x0C21F8A0, nil
if BL then  -- tools/mame_rows.lua, research/noir/README.md
  SEED, SCENE, LOGIC, RANK = 0x0C207578, 0x0C3C4170, 0x0C2380B0, 0x0C297A3C
  SCRIPT, CLOCK = 0x0C2ABAA4, 0x0C29D728
  P1, STRIDE = 0x0C29D1D8, 0x2A0
  SCORE, LIVES = 0x290, 0x25A
  FRAME_COUNTER, CAMERA, SHOTSB, SELECT = 0x0C2B039C, 0x0C3C4048, 0x0C2380D0, 0x0C3C86AC
end

local replay = assert(os.getenv("REPLAY"), "set REPLAY (tools/replay_inputs.py output)")
local out = assert(io.open(assert(os.getenv("OUT"), "set OUT"), "w"))
local INJECT = os.getenv("INJECT") ~= "0"
local MAXUPD = tonumber(os.getenv("MAXUPD") or "1e9")
local COIN_AT = tonumber(os.getenv("COIN_AT") or "2400")  -- the refresh of the coin (test: a longer attract first)
local CLEAR_FREE = os.getenv("CLEAR_FREE") == "1"
local CLEAR_P2 = os.getenv("CLEAR_P2") == "1"
-- START_STICK=up|down: hold that direction over the game's Start press, as the arcade picks its mode (Up+Start HARDER,
-- Down+Start EXTENDED; tools/mame_to_replay.py reads it from the run's log). Default: neither (NORMAL).
local START_STICK = ({up = 0x01, down = 0x02})[os.getenv("START_STICK") or ""] or 0
-- INVINCIBLE=1 (training runs for the slowdown cost model, research/phase51): keep P1 invincible (+0x269 = 240 every
-- update, as research/phase22/cv1000_stage6.lua does) so a run that has drifted from the PS2 game keeps going, keep
-- feeding through the scenes between stages, and number updates by counting tick changes (the gameplay tick restarts
-- between stages). Ends after 600 refreshes outside gameplay. Writes into the game: never for PCB input files.
local KEEP_LIVES = os.getenv("INVINCIBLE") == "1"
local counted, away = 0, 0
local FRAMES = tonumber(os.getenv("FRAMES_ADDR") or "0")  -- test: the arcade counter that takes the PS2's frames0
-- MATCH_TICK=1 (research/phase55): start the gameplay tick at the PS2's (the replay's tick0, or the stage state's
-- tick), and from Stage 1 the frame counter 0x0C286298 at the replay's frames0 - 1 (below, where both are written).
-- The game reads its low bits: the second shot list's collisions take one player per update by its parity (PS2
-- 0x0012B310, arcade 0x0C05EAB4), so with the parities apart a shot hits an update early or late (N1 Stage 4 at 344).
local MATCH_TICK = os.getenv("MATCH_TICK") == "1"
-- START_ROWS=arc_rows.txt (research/phase56, measuring an arcade run's slowdown on another MAME build that cannot
-- play its .inp): with INJECT, also write the run's own start from tools/mame_rows.lua's header: player 1's record
-- ('# p1start'), the camera ('# camera0') and the slot bytes no spawn clears ('# residue'), as the PS2 replay has them.
local START_ROWS
if os.getenv("START_ROWS") == "zero" then  -- zeroed slots (a live Noir recording's start)
  START_ROWS = {residue = string.rep("00", 2344)}
elseif os.getenv("START_ROWS") then
  START_ROWS = {}
  for line in io.lines(os.getenv("START_ROWS")) do
    local key, rest = line:match("^# (%S+) (.*)$")
    if key == "p1start" then START_ROWS.p1 = rest
    elseif key == "p2start" then START_ROWS.p2 = rest
    elseif key == "camera0" then START_ROWS.camera = tonumber(rest, 16)
    elseif key == "residue" then START_ROWS.residue = rest end
    if line:sub(1, 1) ~= "#" then break end
  end
  -- a residue alone (no '# p1start') is a PS2 recording's start: RNG ARCADE's boot copy (tools/boot_residue.py)
  assert(START_ROWS.residue, "START_ROWS: no '# residue' line")
end
local cfg, runs, gaps, ngaps = {}, {}, {}, 0
for line in io.lines(replay) do
  local w = {}
  for t in line:gmatch("%S+") do w[#w + 1] = t end
  if w[1] == "R" then runs[#runs + 1] = {tonumber(w[2]), tonumber(w[3]), tonumber(w[4])}
  elseif w[1] == "G" then  -- a continue screen's frames before update entry w[2] (replay_inputs.py)
    local e = tonumber(w[2])
    if not gaps[e] then gaps[e] = {}; ngaps = ngaps + 1 end
    local g = gaps[e]
    g[#g + 1] = {tonumber(w[3]), tonumber(w[4]), tonumber(w[5])}
  elseif w[1] == "mode" then cfg.mode = w[2]
  elseif w[1] ~= "check" then
    cfg[w[1]] = {}
    for i = 2, #w do cfg[w[1]][i - 1] = tonumber(w[i]) end
  end
end
assert(cfg.mode == (BL and "noir" or "arcade"),
  BL and "export a Noir replay with tools/replay_inputs.py" or "export an Arcade replay with tools/replay_inputs.py")
local total = cfg.updates[1]
local stage_number = tonumber(os.getenv("START_STAGE") or "1")
assert(stage_number and stage_number >= 1 and stage_number <= 6 and math.type(stage_number) == "integer", "invalid START_STAGE")
local stage_state = os.getenv("STAGE_STATE")
assert((stage_number ~= 1) == (stage_state ~= nil), "START_STAGE and STAGE_STATE must be set together")
local stage_entry
assert(not BL or (not stage_state and not os.getenv("LOADER_GATES") and not os.getenv("FRAMES_ADDR")),
  "Black Label: no later-stage entry, loader diagnostics or FRAMES_ADDR")
if stage_state then
  assert(INJECT and not os.getenv("LOADER_GATES") and not CLEAR_FREE and not CLEAR_P2,
    "later-stage entry needs injection and does not use the Stage 1 loader or attract-state corrections")
  stage_entry = dofile("research/phase53/arcade_stage_entry.lua").open(sp, stage_number, stage_state,
    {scene=SCENE, logic=LOGIC, script=SCRIPT, p1=P1, stride=STRIDE, seed=SEED, rank=RANK})
end
-- the side that started (replay_inputs.py "side": 0 P1, 1 P2)
local start_side = stage_entry and stage_entry.side or ((cfg.side and cfg.side[1] or 0) & 1) + 1
local sampled_player = P1 + (start_side - 1) * STRIDE
local sampled_lives = stage_entry and 0x253 or LIVES
local rank_path = os.getenv("RANK_TRACE")
local ranks = {}
if rank_path then
  assert(INJECT, "RANK_TRACE requires start-state injection")
  for line in io.lines(rank_path) do
    local fields = {}
    for token in line:gmatch("%S+") do fields[#fields + 1] = token end
    local n, rank = tonumber(fields[1]), tonumber(fields[11], 16)
    assert(n and n >= 0 and rank and rank >= 0 and rank <= 0xffffff and not ranks[n], "invalid PS2 rank row")
    ranks[n] = {rank, tonumber(fields[3])}
  end
  for n = 0, math.min(total, MAXUPD) - 1 do assert(ranks[n], "missing PS2 rank at update " .. n) end
end

local function align_rank(n)
  if not rank_path then return end
  assert(ranks[n][2] == sp:read_u8(SCENE), "PS2 and arcade scenes differ at update " .. n)
  sp:write_u32(RANK, ranks[n][1])
end

local combat_path = os.getenv("COMBAT_OUT")
local combat = combat_path and assert(io.open(combat_path, "w"))
-- KINDS_OUT=path (the slowdown model's per-kind costs, research/phase56): per update, the live enemies and enemy
-- bullets counted by kind (+4), and the live enemies counted by each set bit of their flags word (+0):
-- "n E kind:count ... B kind:count ... F bit:count ..."
local kinds = os.getenv("KINDS_OUT") and assert(io.open(os.getenv("KINDS_OUT"), "w"))
local lane_path = os.getenv("TYPE13_LANE_TRACE")
local lane_update, lane_x, lane_y
if lane_path then
  assert(INJECT and os.getenv("MATCH_RESIDENCY") == "1", "TYPE13_LANE_TRACE requires the loader diagnostics")
  for line in io.lines(lane_path) do
    if not lane_update then
      local n, x, y = line:match("^(%d+) E %d+ %d+ 13 0 %d+ (-?%d+) (-?%d+) 200$")
      if n then lane_update, lane_x, lane_y = tonumber(n), tonumber(x), tonumber(y) end
    end
  end
  assert(lane_update and lane_update >= 600 and lane_update < math.min(total, MAXUPD), "missing first type-13 spawn")
end
local gate_path = os.getenv("LOADER_GATES")
local match_residency = os.getenv("MATCH_RESIDENCY") == "1"
assert(not match_residency or gate_path, "MATCH_RESIDENCY requires LOADER_GATES")
local opening, type76 = {}, {}
if gate_path then
  for line in io.lines(gate_path) do
    local n, kind, arg, ready = line:match("^(%d+)%s+(%d+)%s+(%d+)%s+([01])$")
    if kind == "2" and arg == "0" and not opening.release then
      if ready == "0" then opening.first = opening.first or tonumber(n)
      elseif opening.first then opening.release = tonumber(n) + 1 end
    elseif match_residency and opening.release and kind == "0" and arg == "76" and not type76.release then
      if ready == "0" then type76.first = type76.first or tonumber(n)
      elseif type76.first then type76.release = tonumber(n) end
    end
  end
  assert(opening.release and opening.release > opening.first and opening.release < total,
    "missing completed Stage 1 FF27 wait")
  assert(not match_residency or (type76.release and type76.first > opening.release and type76.release < total),
    "missing completed Stage 1 type-76 residency wait")
end

-- Move the next command timestamp out of reach while the controls, update clock and RNG keep running.
local function barrier(n, gate, cursor, name)
  if not gate.release then return end
  if n == gate.first then
    assert(sp:read_u8(SCENE) == 2 and sp:read_u32(SCRIPT) == cursor,
      "the arcade did not reach the " .. name .. " command at the expected update")
    gate.time = sp:read_u16(cursor)
    sp:write_u16(cursor, 0x7fff)
  elseif n == gate.release then
    assert(gate.time and sp:read_u32(SCRIPT) == cursor and sp:read_u16(cursor) == 0x7fff,
      "the arcade passed or replaced the " .. name .. " command early")
    sp:write_u16(cursor, gate.time)
    emu.print_info(string.format("Stage 1 %s barrier: held updates %d..%d; restored at %d",
      name, gate.first, n - 1, n))
  end
end

local function loader_barriers(n)
  if stage_entry then stage_entry.loader(n) end
  barrier(n, opening, 0x0C1EEFDC, "FF27")
  barrier(n, type76, 0x0C1EEFF0, "type-76")
end

local run_i, run_at = 1, 0
local function input_at(n)
  while run_i < #runs and run_at + runs[run_i][1] <= n do run_at = run_at + runs[run_i][1]; run_i = run_i + 1 end
  return runs[run_i][2], runs[run_i][3]
end

local NAMES = {[0x01] = "Up", [0x02] = "Down", [0x04] = "Left", [0x08] = "Right",
               [0x10] = "Button 1", [0x20] = "Button 2", [0x40] = "Button 3"}
-- Black Label: the replay's 0x40 is BL's D (Button 4), its 0x80 BL's C (Button 3); 0x100 (BL's Start bit) is Start
if BL then NAMES[0x40], NAMES[0x80] = "Button 4", "Button 3" end
local START_BITS, HELD_MASK = 0x200, 0x27F
if BL then START_BITS, HELD_MASK = 0x300, 0x3FF end
local pad = {{}, {}}
for p = 1, 2 do
  for bit, n in pairs(NAMES) do pad[p][bit] = ports[p == 1 and ":PORT_D" or ":PORT_L"].fields["P" .. p .. " " .. n] end
end
local START = {ports[":PORT_C"].fields["1 Player Start"], ports[":PORT_C"].fields["2 Players Start"]}
local COIN = ports[":PORT_C"].fields["Coin 1"]
local held = {0, 0, 0}  -- P1 word, P2 word (bits as the replay's, Start 0x200), coin
local function set_word(p, word)
  for bit, f in pairs(pad[p]) do if word & bit ~= 0 then f:set_value(1) else f:clear_value() end end
  if word & START_BITS ~= 0 then START[p]:set_value(1) else START[p]:clear_value() end
  held[p] = word & HELD_MASK
end
local padlog = os.getenv("PADLOG") and assert(io.open(os.getenv("PADLOG"), "w"))
if padlog then
  local pure = not INJECT and not os.getenv("LOADER_GATES") and not os.getenv("MATCH_RESIDENCY") and not KEEP_LIVES
    and not os.getenv("RANK_TRACE") and not os.getenv("TYPE13_LANE_TRACE") and not os.getenv("FRAMES_ADDR")
    and not CLEAR_FREE and not CLEAR_P2 and not stage_entry and not MATCH_TICK
  padlog:write(string.format("# ibara arcade_sync padlog pure=%d replay=%s\n# frame p1 p2 coin (frame 0 = the coin)\n",
    pure and 1 or 0, replay))
end

local refresh, phase, base, last, opening = 0, "boot", nil, nil, false
local gap, gap_from, gap_next, coin_at = nil, 0, 0, nil
-- the updates whose recorded word presses Start (0x200, after a word without it), per side: joins are among them
local start_presses = {{}, {}}
do
  local at, was = 0, {0, 0}
  for _, r in ipairs(runs) do
    for p = 1, 2 do
      if r[p + 1] & 0x200 ~= 0 and was[p] == 0 then start_presses[p][at] = true end
      was[p] = r[p + 1] & 0x200
    end
    at = at + r[1]
  end
end
local JOIN_LEAD = 12
-- the continue screen in progress: its runs' words per frame from the update before it, then the next update's
local function gap_frame()
  if not gap then return end
  -- the PS2 takes a continue's Start a frame after the arcade (rpl.c format 44): its gap holds one frame more, so the
  -- next update's words come on the gap's last frame
  local off, at = refresh - gap_from + 1, 0
  -- still no update on the gap's third frame: a continue screen, which takes a credit, on its fourth (coin_pulse runs
  -- before this in a frame, so the coin is scheduled a refresh ahead)
  if off == 3 then coin_at = refresh + 1 end
  for _, r in ipairs(gap) do
    if off < at + r[1] then set_word(1, r[2]); set_word(2, r[3]); return end
    at = at + r[1]
  end
  local a, b = input_at(gap_next); set_word(1, a); set_word(2, b)
  gap = nil
end
local function coin_pulse()  -- a coin scheduled at coin_at, held 8 refreshes (the most the arcade takes: 0x0C04F000)
  if not coin_at then return end
  if refresh == coin_at then COIN:set_value(1) elseif refresh >= coin_at + 8 then COIN:clear_value(); coin_at = nil end
end
local warped = false
-- Black Label's select screen (tools/mame_replay.lua): presses planned by refresh, the ship (Right for ship 1), Button 1
-- to open its types, Down per type; the confirm (Button 1) once the gameplay tick reaches the replay's tick0 less the
-- select screen's close (33 updates) and the takeoff before Stage 1 (280), so Stage 1 starts near the PS2's tick
local bl_plan, bl_select, bl_nav_end = {}, nil, nil
local function bl_press(f, field, len)
  for _, e in ipairs({{f, 1}, {f + (len or 6), 0}}) do
    bl_plan[e[1]] = bl_plan[e[1]] or {}
    table.insert(bl_plan[e[1]], function() if e[2] == 1 then field:set_value(1) else field:clear_value() end end)
  end
end
local function bl_select_frame()
  if bl_plan[refresh] then for _, fn in ipairs(bl_plan[refresh]) do fn() end; bl_plan[refresh] = nil end
  if bl_select == "closed" then return end
  local flag, tick = sp:read_u32(SELECT), sp:read_u32(LOGIC)
  local f = cfg.fighter and cfg.fighter[start_side] or 0
  if not bl_select and flag ~= 0 then
    bl_select = "nav"
    local t = refresh + 90
    if f & 4 ~= 0 then bl_press(t, pad[start_side][0x08]); t = t + 50 end
    bl_press(t + 10, pad[start_side][0x10]); t = t + 50
    for _ = 1, f & 3 do bl_press(t, pad[start_side][0x02]); t = t + 20 end
    bl_nav_end = t + 20
    emu.print_info(string.format("select screen at refresh %d, tick %d", refresh, tick))
  elseif bl_select == "nav" and refresh >= bl_nav_end and tick >= (cfg.tick0 and cfg.tick0[1] or 0) - 280 - 33 then
    bl_press(refresh + 1, pad[start_side][0x10])
    bl_select = "confirm"
  elseif bl_select == "confirm" and flag == 0 then
    bl_select = "closed"
    local got = sp:read_u32(P1 + (start_side - 1) * STRIDE + 4)
    assert(got == f, string.format("the select screen chose fighter %d, the replay's is %d", got, f))
    emu.print_info(string.format("select closed at refresh %d, tick %d (fighter %d)", refresh, tick, got))
    opening = true  -- the takeoff: hold the buttons the replay's first update holds (all four), as for ibara's opening
    local a, b = input_at(0); set_word(start_side, (start_side == 1 and a or b) & 0xF0)
  end
end
local ENEMIES, BULLETS = 0x0C26CD40, 0x0C27E0FC  -- 192 x 0xB4, 256 x 0x54 (the PS2's pools)
local SHOTSC = 0x0C217A04  -- 2 x 128 x 0x50 (the PS2's 0x0044EA40)
if BL then ENEMIES, BULLETS, SHOTSC = 0x0C286578, 0x0C297B40, 0x0C229004 end  -- the same strides
local function align_first_plane(n)
  if n ~= lane_update then return end
  for k = 0, 190 do
    local plane = ENEMIES + k * 0xB4
    local companion = plane + 0xB4
    local y = sp:read_i32(plane + 0x28)
    if sp:read_u32(plane) & 0x80000000 ~= 0 and sp:read_u32(companion) & 0x80000000 ~= 0
      and sp:read_u32(plane + 4) == 13 and sp:read_u32(companion + 4) == 13
      and sp:read_u32(plane + 8) == 0 and sp:read_u32(companion + 8) == 32
      and sp:read_i32(plane + 0x24) == lane_x and sp:read_i32(companion + 0x24) == lane_x
      and sp:read_i32(companion + 0x28) == y then
      sp:write_i32(plane + 0x28, lane_y)
      sp:write_i32(companion + 0x28, lane_y)
      emu.print_info(string.format("Stage 1 type-13 lane: update %d, Y %.2f -> %.2f", n, y / 65536, lane_y / 65536))
      return
    end
  end
  error("the arcade did not reach the first type-13 spawn at the expected update")
end

local function row(n)
  local en, ty, bu = 0, 0, 0
  local ek, bk, fb = {}, {}, {}
  local detail = combat and n >= tonumber(os.getenv("COMBAT_FROM") or "600") and n < tonumber(os.getenv("COMBAT_TO") or "800")
  for k = 0, 191 do
    local a = ENEMIES + k * 0xB4
    local flags = sp:read_u32(a)
    if flags & 0x80000000 ~= 0 then
      local kind = sp:read_u32(a + 4)
      en = en + 1; ty = ty + kind
      ek[kind] = (ek[kind] or 0) + 1
      if kinds then for bit = 0, 30 do if flags & (1 << bit) ~= 0 then fb[bit] = (fb[bit] or 0) + 1 end end end
      if detail then
        combat:write(string.format("%d E %d %d %d %d %d %d %d %d\n", n, k, flags, kind,
          sp:read_u32(a + 8), sp:read_u16(a + 0x3C), sp:read_i32(a + 0x24), sp:read_i32(a + 0x28),
          sp:read_u32(a + 0x40)))
      end
    end
  end
  for k = 0, 255 do
    local a = BULLETS + k * 0x54
    local flags = sp:read_u32(a)
    if flags & 0x80000000 ~= 0 then
      bu = bu + 1
      local bkind = sp:read_u32(a + 4)
      bk[bkind] = (bk[bkind] or 0) + 1
      if detail then
        combat:write(string.format("%d B %d %d %d %d %d\n", n, k, flags, sp:read_u32(a + 4),
          sp:read_i32(a + 0x28), sp:read_i32(a + 0x2C)))
      end
    end
  end
  if kinds then
    local parts = {tostring(n), "E"}
    for k, c in pairs(ek) do parts[#parts + 1] = k .. ":" .. c end
    parts[#parts + 1] = "B"
    for k, c in pairs(bk) do parts[#parts + 1] = k .. ":" .. c end
    parts[#parts + 1] = "F"
    for k, c in pairs(fb) do parts[#parts + 1] = k .. ":" .. c end
    kinds:write(table.concat(parts, " "), "\n")
  end
  out:write(string.format("%d %08x %d %d %d %d %d %d %d %d %x %d %08x %d %d\n", n, sp:read_u32(SEED), sp:read_u8(SCENE),
    sp:read_u32(LOGIC), sp:read_u32(sampled_player + 0x10) >> 16, sp:read_u32(sampled_player + 0x14) >> 16, sp:read_u32(sampled_player + SCORE),
    en, bu, ty, sp:read_u32(RANK), sp:read_u8(sampled_player + sampled_lives), sp:read_u32(SCRIPT), sp:read_i16(CLOCK), refresh))
end
local function finish()
  if combat then combat:close() end
  if kinds then kinds:close() end
  if padlog then padlog:close(); padlog = nil end
  out:close()
  machine:exit()
end
-- Continue screens: a PS2 replay records the frames without an update (replay_inputs.py "G" lines); from the update
-- before one, its pad words are fed frame by frame, and the next update's own words (the Start that ends it, with the
-- ship select's buttons) from the frame the PS2 took it. Each credit goes in when it is needed, not before: a coin
-- early in each continue screen, and one 12 updates before a Start on a side that is not playing (a join). A credit
-- in the machine is game logic: with one, a death does not stop for the continue screen (run 6's round trip
-- continued at once). A PS2 recording must not pause (the arcade has no pause).
-- CONTINUES=path: coins and Start presses after the game's first (continues, a later credit), from the arcade run's
-- own log: one line "scene tick coin|start offset length" per press, offset in refreshes from the first refresh this
-- script sees that scene and gameplay tick (the game holds its tick during the continue countdown); the press is
-- held for length refreshes, over the replay's own inputs
local presses, seen = {}, {}
if os.getenv("CONTINUES") then
  for line in io.lines(os.getenv("CONTINUES")) do
    local sc, tk, what, off, len = line:match("^(%d+) (%d+) (%a+) (%d+) (%d+)")
    if sc then presses[#presses + 1] = {key = sc .. ":" .. tk, what = what, off = tonumber(off), len = tonumber(len)} end
  end
end
local function continue_presses()
  if #presses == 0 or phase ~= "feed" then return end
  local key = sp:read_u8(SCENE) .. ":" .. sp:read_u32(LOGIC)
  if not seen[key] then seen[key] = refresh end
  for _, p in ipairs(presses) do
    local at = seen[p.key]
    -- from the tick's first refresh to the press's end: the replay's own inputs can hold Start (the game takes a
    -- continue on a new press only), so it reads released until the press
    if at and refresh < at + p.off + p.len then
      local f = p.what == "coin" and COIN or START[start_side]
      if refresh >= at + p.off then f:set_value(1) else f:clear_value() end
      p.was = true
    elseif p.was then
      (p.what == "coin" and COIN or START[start_side]):clear_value()
      p.was = false
    end
  end
end
local frame
emu.register_frame_done(function()
  frame()
  continue_presses()
  -- what is set now is held during the next frame
  if padlog and refresh >= COIN_AT then padlog:write(string.format("%d %d %d %d\n", refresh - COIN_AT, held[1], held[2], held[3])) end
end)
frame = function()
  refresh = refresh + 1
  if refresh == COIN_AT then COIN:set_value(1); held[3] = 1 elseif refresh == COIN_AT + 8 then COIN:clear_value(); held[3] = 0 end
  -- a game both players start (replay_inputs.py "ship": both words set): a second coin, the other side's Start
  local other = 3 - start_side
  local both = cfg.ship and cfg.ship[other] ~= 0
  if BL then  -- one player on side 1 (two-player Noir starts are not handled here yet)
    assert(start_side == 1 and not (cfg.players and cfg.players[2] ~= 0), "Black Label: one player on side 1 only")
    both = false
    if phase == "boot" then bl_select_frame() end
  end
  if both and refresh == COIN_AT + 20 then COIN:set_value(1) elseif both and refresh == COIN_AT + 28 then COIN:clear_value() end
  if refresh == COIN_AT + 56 and cfg.ship and not BL then  -- the start ship's buttons, held over the Start press (arcade_ship.c):
    -- type A none, B shot, C bomb, D shot + bomb
    set_word(start_side, ({0, 0x10, 0x20, 0x30})[(cfg.ship[start_side] & 3) + 1])
    if both then set_word(other, ({0, 0x10, 0x20, 0x30})[(cfg.ship[other] & 3) + 1]) end
  elseif refresh == COIN_AT + 72 and cfg.ship and not BL then
    -- let go of the ship's buttons, except those the replay's first update still holds (held through the opening,
    -- no new press: the arcade's bomb counts frames from a press, +0x261, and fires a held bomb 16 frames after it)
    local a, b = input_at(0)
    set_word(start_side, (start_side == 1 and a or b) & 0x70 & ({0, 0x10, 0x20, 0x30})[(cfg.ship[start_side] & 3) + 1])
    if both then set_word(other, (other == 1 and a or b) & 0x70 & ({0, 0x10, 0x20, 0x30})[(cfg.ship[other] & 3) + 1]) end
  end
  if START_STICK ~= 0 and not BL and refresh >= COIN_AT + 56 and refresh < COIN_AT + 72 then
    pad[start_side][START_STICK]:set_value(1)  -- the mode, held over the Start press (after the ship's buttons)
  elseif START_STICK ~= 0 and not BL and refresh == COIN_AT + 72 then
    pad[start_side][START_STICK]:clear_value()
  end
  if refresh == COIN_AT + 60 then START[start_side]:set_value(1); held[start_side] = held[start_side] | 0x200
  elseif refresh == COIN_AT + 68 then START[start_side]:clear_value(); held[start_side] = held[start_side] & ~0x200 end
  if both and refresh == (tonumber(os.getenv("JOIN2_AT")) or COIN_AT + 64) then START[other]:set_value(1)
  elseif both and refresh == (tonumber(os.getenv("JOIN2_AT")) or COIN_AT + 64) + 8 then START[other]:clear_value() end
  if phase == "boot" and stage_entry and not warped and refresh > COIN_AT + 60 then
    warped = stage_entry.warp()
    assert(warped or refresh < COIN_AT + 600, "native later-stage selector was not reached")
    if warped then return end
  end
  if phase == "boot" and not stage_entry and not BL and refresh > COIN_AT + 70 and sp:read_u8(SCENE) == 1 and not opening then
    opening = true  -- the PS2 player usually holds shot (and a type C or D bomb) through the opening: so does the
    -- arcade one, with the buttons the replay's first update holds
    local a, b = input_at(0); set_word(start_side, (start_side == 1 and a or b) & 0x70)
    if both then set_word(other, (other == 1 and a or b) & 0x70) end
  end
  if phase == "boot" and refresh > COIN_AT + 60 and sp:read_u8(SCENE) == stage_number + 1 then
    phase = "feed"
    if stage_entry then
      stage_entry.inject()
    elseif INJECT then
      sp:write_u32(SEED, cfg.seed0[1])
      sp:write_u32(RANK, cfg.rank0[1])
      if FRAMES ~= 0 then sp:write_u32(FRAMES, cfg.frames0[1]) end
      -- auto-fire state: the PS2 record's +607..+613 are the arcade's +600..+606 (fired, hold, counter, period,
      -- rapid-fire timers; PS2 0x0013B380, arcade 0x0C062424)
      if cfg.fire0 and not BL then for i = 1, 7 do sp:write_u8(sampled_player + 599 + i, cfg.fire0[i]) end end
      sp:write_u32(sampled_player + 0x10, cfg.xy0[1]); sp:write_u32(sampled_player + 0x14, cfg.xy0[2])
      if BL then
        -- Black Label's game start sets every ship's speed from ship word 0 and its select changes only the word; a
        -- replay recorded on the PS2 carries its own set-up's speed (a live recording before format 1029 its CONFIG
        -- pick's), and the pods' search cursor, which no game start resets (BL 0x0C17F75E, PS2 0x00338B98)
        if cfg.speed0 then sp:write_u32(sampled_player + 0x18, cfg.speed0[1]); sp:write_u32(sampled_player + 0x1C, cfg.speed0[2]) end
        if cfg.cursor0 then sp:write_u16(0x0C17F75E, cfg.cursor0[1]) end
      end
      if cfg.xyboth and cfg.ship and cfg.ship[3 - start_side] ~= 0 then  -- a two-player start: the other one too
        local o = 3 - start_side
        sp:write_u32(P1 + (o - 1) * STRIDE + 0x10, cfg.xyboth[2 * o - 1])
        sp:write_u32(P1 + (o - 1) * STRIDE + 0x14, cfg.xyboth[2 * o])
      end
    end
    if CLEAR_FREE then  -- free enemy slots as the PS2 has them at Stage 1: all zero
      for k = 0, 191 do
        local a = ENEMIES + k * 0xB4
        if sp:read_u32(a) == 0 then for o = 0, 0xB0, 4 do sp:write_u32(a + o, 0) end end
      end
      -- and the free 0x50 shots (both players' halves): a bomb's homing shots keep their slot's last target (+0x46)
      -- until they find one, and the attract demo's bomb leaves 0xC0 there (no target), the PS2's start 0 (enemy 0)
      for k = 0, 255 do
        local a = SHOTSC + k * 0x50
        if sp:read_u32(a) & 0x80000000 == 0 then for o = 0, 0x4C, 4 do sp:write_u32(a + o, 0) end end
      end
    end
    if CLEAR_P2 then  -- the absent P2 as the PS2 has it: all zero
      local absent = start_side == 1 and P1 + STRIDE or P1
      for o = 0, STRIDE - 4, 4 do sp:write_u32(absent + o, 0) end
    end
    if START_ROWS then  -- the arcade run's own start (tools/mame_rows.lua's header lines), after the clears above
      local w = {}
      for t in (START_ROWS.p1 or ""):gmatch("%x+") do w[#w + 1] = tonumber(t, 16) end
      for k = 1, #w do sp:write_u32(P1 + 4 * (k - 1), w[k]) end
      if START_ROWS.p2 then  -- player 2's start record (mame_rows.lua '# p2start', a side 2 run)
        local v = {}
        for x in START_ROWS.p2:gmatch("%x+") do v[#v + 1] = tonumber(x, 16) end
        for k = 1, #v do sp:write_u32(P1 + STRIDE + 4 * (k - 1), v[k]) end
      end
      if START_ROWS.camera then sp:write_u32(CAMERA, START_ROWS.camera) end
      local r, at = START_ROWS.residue, 1
      local function byte() local v = tonumber(r:sub(at, at + 1), 16); at = at + 2; return v end
      for k = 0, 255 do sp:write_u8(BULLETS + k * 0x54 + 0x51, byte()) end
      for k = 0, 95 do sp:write_u8(SHOTSB + k * 0x34 + 0x30, byte()) end
      for k = 0, 191 do sp:write_u8(ENEMIES + k * 0xB4 + 0x98, byte()) end
      for k = 0, 7 do sp:write_u8(P1 + STRIDE + 0x10 + k, byte()) end  -- P2's position
      for k = 0, 191 do sp:write_u16(ENEMIES + k * 0xB4 + 0x86, byte() << 8 | byte()) end
      if #r >= 2 * 2344 then  -- formats 58 and 61: the enemies' +0x8A, the 0x50 shots' +0x4C and +0x4E
        for k = 0, 191 do sp:write_u16(ENEMIES + k * 0xB4 + 0x8A, byte() << 8 | byte()) end
        for k = 0, 255 do for j = 0, 3 do sp:write_u8(SHOTSC + k * 0x50 + 0x4C + j, byte()) end end
      end
    end
    if MATCH_TICK then
      sp:write_u32(LOGIC, assert(stage_entry and stage_entry.tick or (cfg.tick0 and cfg.tick0[1]), "no PS2 tick to match"))
      -- and the frame counter 0x0C286298 (every main-loop refresh since boot): enemies read its low bits (a boss and
      -- others fire on its parity, 0x0C092750; kind 0x31 turns on (counter + slot) & 3), and the arcade's own value
      -- depends on how long the boot took. The PS2 header's frames0 is the counter after the first update
      -- (tools/mame_to_replay.py writes an arcade run's + 1): a live PS2 recording parted at update 13,902 without it.
      if not stage_entry and cfg.frames0 then sp:write_u32(FRAME_COUNTER, (cfg.frames0[1] - 1) & 0xFFFFFFFF) end
    end
    base = sp:read_u32(LOGIC); last = base
    row(0)
    align_rank(0)
    loader_barriers(0)
    local a, b = input_at(0); set_word(1, a); set_word(2, b)
    return
  end
  if phase ~= "feed" then return end
  coin_pulse()
  gap_frame()
  if KEEP_LIVES then
    away = sp:read_u8(SCENE) < 2 and away + 1 or 0
    if away > 600 then finish(); return end
  elseif (stage_entry and sp:read_u8(SCENE) ~= stage_number + 1) or sp:read_u8(SCENE) < 2 or refresh > COIN_AT + 60 + 4 * total + 20000 then finish(); return end
  local lg = sp:read_u32(LOGIC)
  if lg == last then return end
  last = lg
  local n = lg - base
  if KEEP_LIVES then
    counted = counted + 1
    n = counted
    sp:write_u8(P1 + 0x269, 240)
  end
  align_first_plane(n)
  row(n)
  if n >= total or n >= MAXUPD then finish(); return end
  align_rank(n)
  loader_barriers(n)
  local a, b = input_at(n); set_word(1, a); set_word(2, b)
  -- the arcade ran on past the gap's update without stopping: a PS2-only hold (disc loading), not a continue (a
  -- continue's gap belongs to the update before it: the death's update still runs, then the continue screen)
  if gap and n > gap_next then gap = nil end
  -- (Black Label: a Noir gap holds the arcade's own frames, the last one the Start that ends it, so its words start a
  -- frame later: run 1's continue at update 16,558 then takes as many frames as in the arcade run)
  if gaps[n + 1] then gap, gap_from, gap_next = gaps[n + 1], refresh + (BL and 2 or 1), n + 1 end
  for p = 1, 2 do  -- a join: a side not playing (record +0x00 bit 31 clear) presses Start soon
    if start_presses[p][n + JOIN_LEAD] and sp:read_u32(P1 + (p - 1) * STRIDE) & 0x80000000 == 0 then coin_at = refresh + 1 end
  end
end
