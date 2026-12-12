-- Feed a PS2 Noir replay's inputs to MAME's ibarablk, one recorded game update per Black Label game update, and log
-- where Black Label slows down (refreshes without a game update). tools/replay_inputs.py writes the input file.
--
--   REPLAY=run.txt OUT=run.csv mame ibarablk -rompath ROMS -nothrottle -video none -sound none -skip_gameinfo \
--     -noreadconfig -cfg_directory FRESH_CFG -nvram_directory FRESH_NVRAM -nonvram_save \
--     -autoboot_delay 0 -autoboot_script tools/mame_replay.lua
--
-- Sequence: coin, Start on the recorded side, the ship select (recorded ship and type for each player in the game),
-- then from the first game update after the select screen closes, the recorded inputs. The game update counter is
-- 0x0C2B039C (the BL counterpart of the PS2 0x00338CDC). Each refresh in which it does not move is a held refresh.
--
-- OUT (CSV): update,refresh,held  — one row per fed update: its index in the replay, the refresh it ran on (counted
-- from the first fed update), and the held refreshes just before it. OUT.events: deaths, checkpoints (recorded score
-- vs Black Label's), the end. The run drifts from the recording at the first random choice that differs between the
-- two games: compare checkpoints, and treat slowdown after a death or a checkpoint mismatch as a different fight.
-- Environment: REPLAY, OUT (required); BOOT refreshes before the coin (default 2400); MAXHELD stop after this many
-- refreshes without an update once feeding (default 600); INVINCIBLE=1 keeps the players invincible while feeding
-- (BL +0x288), so a hit the PS2 run did not take does not end or reshape the fight (logged as "would have been hit"
-- only through lives, which then stay put).
assert(emu.romname() == "ibarablk", "use the Black Label arcade set (ibarablk)")
local machine = manager.machine
local sp = machine.devices[":maincpu"].spaces["program"]
local ports = machine.ioport.ports

local GAME_FRAME, SELECT_FLAG = 0x0C2B039C, 0x0C3C86AC
local PLAYER, STRIDE, SCORE, LIVES = 0x0C29D1D8, 0x2A0, 0x290, 0x25A

local replay = assert(os.getenv("REPLAY"), "set REPLAY (tools/replay_inputs.py output)")
local out_path = assert(os.getenv("OUT"), "set OUT")
local BOOT = tonumber(os.getenv("BOOT") or "2400")
local MAXHELD = tonumber(os.getenv("MAXHELD") or "600")
local INVINCIBLE = os.getenv("INVINCIBLE") == "1"
local INVUL = 0x288

-- the replay file
local side, tick0, players, fighter, total = 0, 0, {1, 0}, {0, 0}, 0
local checks, runs = {}, {}
for line in io.lines(replay) do
  local w = {}
  for t in line:gmatch("%S+") do w[#w + 1] = t end
  if w[1] == "side" then side = tonumber(w[2])
  elseif w[1] == "tick0" then tick0 = tonumber(w[2])
  elseif w[1] == "players" then players = {tonumber(w[2]), tonumber(w[3])}
  elseif w[1] == "fighter" then fighter = {tonumber(w[2]), tonumber(w[3])}
  elseif w[1] == "updates" then total = tonumber(w[2])
  elseif w[1] == "check" then checks[tonumber(w[2])] = tonumber(w[3])
  elseif w[1] == "R" then runs[#runs + 1] = {tonumber(w[2]), tonumber(w[3]), tonumber(w[4])} end
end
local inputs = {}  -- update index (0-based) -> {p1, p2}, expanded lazily by run
local run_i, run_left, run_at = 1, runs[1] and runs[1][1] or 0, 0
local function input_at(n)
  while run_at + run_left <= n and run_i < #runs do
    run_at = run_at + run_left
    run_i = run_i + 1
    run_left = runs[run_i][1]
  end
  local r = runs[run_i]
  return r[2], r[3]
end

local out = assert(io.open(out_path, "w"))
local ev = assert(io.open(out_path .. ".events", "w"))
out:write("update,refresh,held\n")
local function event(fmt, ...) ev:write(string.format(fmt, ...) .. "\n"); ev:flush() end

-- inputs (CV1000 PORT_D / PORT_L bit order matches the replay word)
local NAMES = {[0x01] = "Up", [0x02] = "Down", [0x04] = "Left", [0x08] = "Right",
               [0x10] = "Button 1", [0x20] = "Button 2", [0x40] = "Button 3"}
local function fld(port, name) return ports[port].fields[name] end
local pad = {}
for p = 1, 2 do
  pad[p] = {}
  for bit, n in pairs(NAMES) do pad[p][bit] = fld(p == 1 and ":PORT_D" or ":PORT_L", "P" .. p .. " " .. n) end
end
local START = {fld(":PORT_C", "1 Player Start"), fld(":PORT_C", "2 Players Start")}
local COIN = fld(":PORT_C", "Coin 1")
local function set_word(p, word)
  for bit, f in pairs(pad[p]) do
    if word & bit ~= 0 then f:set_value(1) else f:clear_value() end
  end
  if word & 0x200 ~= 0 then START[p]:set_value(1) else START[p]:clear_value() end
end

-- start and select: a timed plan of (refresh, function)
local plan = {}
local function at(f, fn) plan[f] = plan[f] or {}; table.insert(plan[f], fn) end
local function press(f, field, len) at(f, function() field:set_value(1) end); at(f + (len or 6), function() field:clear_value() end) end
local first = side + 1
local both = players[1] + players[2] == 2
press(BOOT, COIN, 8)
if both then press(BOOT + 20, COIN, 8) end
press(BOOT + 60, START[first], 8)

-- The select screen runs on the stage clock (TICK). Stage 1 proper (stage byte 2) starts STAGE_AFTER updates after
-- it closes, and the screen closes CLOSE_AFTER updates after the last confirm. The confirm waits until the stage then
-- starts on the replay's own start tick (tick0), as the PS2 player's select screen took that long.
local TICK, STAGE = 0x0C2380B0, 0x0C3C4170
local STAGE_AFTER = tonumber(os.getenv("STAGE_AFTER") or "280")
local CLOSE_AFTER = tonumber(os.getenv("CLOSE_AFTER") or "33")
local confirm_tick = tick0 - STAGE_AFTER - CLOSE_AFTER
local order = {first}
if both then order[2] = 3 - first end
local confirms, nav_end = {}, math.huge  -- refresh-planned navigation, then the confirms by tick
local function plan_select(base)
  local t = base
  for k, p in ipairs(order) do
    if k == 2 then press(t, START[p], 8); t = t + 60 end
    local f = (fighter[p] ~ (4 * (p - 1))) & 7  -- the header's FIGHTER TYPE is relative to the side (bl_select.c finish)
    if f >= 4 then press(t, pad[p][0x08], 6); t = t + 50 end
    press(t + 10, pad[p][0x10], 6); t = t + 50   -- open TYPE A-D
    for _ = 1, f & 3 do press(t, pad[p][0x02], 6); t = t + 20 end
    confirms[#confirms + 1] = p
  end
  nav_end = t + 20
end

local refresh, phase = 0, "boot"
local base, last_gf, held, fed_refresh, lives_prev, stage_prev = nil, nil, 0, 0, {}, 2
emu.register_frame_done(function()
  refresh = refresh + 1
  if plan[refresh] then for _, fn in ipairs(plan[refresh]) do fn() end end
  local flag = sp:read_u32(SELECT_FLAG)
  local tick = sp:read_u32(TICK)
  if phase == "boot" and flag ~= 0 then
    phase = "select"
    event("select screen at refresh %d, tick %d; confirm at tick %d", refresh, tick, confirm_tick)
    plan_select(refresh + 90)
  elseif phase == "select" and #confirms > 0 and tick >= confirm_tick and refresh >= nav_end then
    for _, p in ipairs(confirms) do press(refresh + 1, pad[p][0x10], 6) end
    event("confirm at tick %d", tick)
    confirms = {}
  elseif phase == "select" and flag == 0 then
    phase = "takeoff"
    event("select closed at tick %d (%d after the confirm target)", tick, tick - confirm_tick)
    set_word(1, select(1, input_at(0))); set_word(2, select(2, input_at(0)))  -- the takeoff: the first recorded input
  elseif phase == "takeoff" and sp:read_u8(STAGE) >= 2 then
    phase = "feed"
    base = sp:read_u32(GAME_FRAME) - 1  -- this refresh's update was the stage's first: replay update 0
    last_gf, fed_refresh = base + 1, refresh
    event("stage 1 at tick %d, replay start tick %d (offset %d): feeding %d updates", tick, tick0, tick - tick0, total)
    out:write(string.format("%d,%d,%d\n", 0, 0, 0))
    for p = 1, 2 do lives_prev[p] = sp:read_u8(PLAYER + (p - 1) * STRIDE + LIVES) end
    set_word(1, select(1, input_at(1))); set_word(2, select(2, input_at(1)))
  elseif phase == "feed" then
    local gf = sp:read_u32(GAME_FRAME)
    if gf == last_gf then
      held = held + 1
      if held >= MAXHELD then event("no game update for %d refreshes at update %d; stopping", held, gf - base); machine:exit() end
      return
    end
    for u = last_gf - base + 1, gf - base do
      out:write(string.format("%d,%d,%d\n", u - 1, refresh - fed_refresh, held))
      held = 0
    end
    last_gf = gf
    local n = gf - base
    local st = sp:read_u8(STAGE)
    if st ~= stage_prev then event("stage byte %d (Stage %d) at update %d", st, st - 1, n); stage_prev = st end
    if checks[n] then
      local score = 0
      for p = 1, 2 do if players[p] == 1 then score = score + sp:read_u32(PLAYER + (p - 1) * STRIDE + SCORE) end end
      event("checkpoint update %d: recorded score %d, Black Label %d%s", n, checks[n], score,
            score == checks[n] and "" or "  DIFFERS")
    end
    for p = 1, 2 do
      local l = sp:read_u8(PLAYER + (p - 1) * STRIDE + LIVES)
      if lives_prev[p] and l < lives_prev[p] then event("P%d lost a life at update %d", p, n) end
      lives_prev[p] = l
    end
    if n >= total then
      event("end of the replay at update %d, refresh %d", n, refresh - fed_refresh)
      out:close()
      machine:exit()
      return
    end
    local a, b = input_at(n)
    set_word(1, a); set_word(2, b)
    if INVINCIBLE then
      for p = 1, 2 do if players[p] == 1 then sp:write_u8(PLAYER + (p - 1) * STRIDE + INVUL, 240) end end
    end
  end
end)
