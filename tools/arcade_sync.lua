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
--   update seed scene tick x y score enemies bullets enemy_type_sum rank(hex) lives
-- Environment: INJECT=0 skips the start state (to see the raw difference); MAXUPD stops early.
assert(emu.romname() == "ibara", "use the original Ibara arcade set (ibara)")
local machine = manager.machine
local sp = machine.devices[":maincpu"].spaces["program"]
local ports = machine.ioport.ports
local SEED, SCENE, LOGIC, RANK = 0x0C1F6178, 0x0C392B08, 0x0C21F880, 0x0C27DFF8
local P1, STRIDE = 0x0C283794, 0x280
local SCORE, LIVES = 0x270, 0x26C  -- the PS2 record's +0x280 / +0x27C (its tail is 0x10 further on)

local replay = assert(os.getenv("REPLAY"), "set REPLAY (tools/replay_inputs.py output)")
local out = assert(io.open(assert(os.getenv("OUT"), "set OUT"), "w"))
local INJECT = os.getenv("INJECT") ~= "0"
local MAXUPD = tonumber(os.getenv("MAXUPD") or "1e9")
local FRAMES = tonumber(os.getenv("FRAMES_ADDR") or "0")  -- test: the arcade counter that takes the PS2's frames0
local cfg, runs = {}, {}
for line in io.lines(replay) do
  local w = {}
  for t in line:gmatch("%S+") do w[#w + 1] = t end
  if w[1] == "R" then runs[#runs + 1] = {tonumber(w[2]), tonumber(w[3]), tonumber(w[4])}
  elseif w[1] ~= "check" then
    cfg[w[1]] = {}
    for i = 2, #w do cfg[w[1]][i - 1] = tonumber(w[i]) end
  end
end
assert(cfg.mode, "old input file: re-export with tools/replay_inputs.py")
local total = cfg.updates[1]
local run_i, run_at = 1, 0
local function input_at(n)
  while run_i < #runs and run_at + runs[run_i][1] <= n do run_at = run_at + runs[run_i][1]; run_i = run_i + 1 end
  return runs[run_i][2], runs[run_i][3]
end

local NAMES = {[0x01] = "Up", [0x02] = "Down", [0x04] = "Left", [0x08] = "Right",
               [0x10] = "Button 1", [0x20] = "Button 2", [0x40] = "Button 3"}
local pad = {{}, {}}
for p = 1, 2 do
  for bit, n in pairs(NAMES) do pad[p][bit] = ports[p == 1 and ":PORT_D" or ":PORT_L"].fields["P" .. p .. " " .. n] end
end
local START = {ports[":PORT_C"].fields["1 Player Start"], ports[":PORT_C"].fields["2 Players Start"]}
local COIN = ports[":PORT_C"].fields["Coin 1"]
local function set_word(p, word)
  for bit, f in pairs(pad[p]) do if word & bit ~= 0 then f:set_value(1) else f:clear_value() end end
  if word & 0x200 ~= 0 then START[p]:set_value(1) else START[p]:clear_value() end
end

local refresh, phase, base, last, opening = 0, "boot", nil, nil, false
local ENEMIES, BULLETS = 0x0C26CD40, 0x0C27E0FC  -- 192 x 0xB4, 256 x 0x54 (the PS2's pools)
local function row(n)
  local en, ty, bu = 0, 0, 0
  for k = 0, 191 do
    if sp:read_u32(ENEMIES + k * 0xB4) & 0x80000000 ~= 0 then en = en + 1; ty = ty + sp:read_u32(ENEMIES + k * 0xB4 + 4) end
  end
  for k = 0, 255 do if sp:read_u32(BULLETS + k * 0x54) & 0x80000000 ~= 0 then bu = bu + 1 end end
  out:write(string.format("%d %08x %d %d %d %d %d %d %d %d %x %d\n", n, sp:read_u32(SEED), sp:read_u8(SCENE),
    sp:read_u32(LOGIC), sp:read_u32(P1 + 0x10) >> 16, sp:read_u32(P1 + 0x14) >> 16, sp:read_u32(P1 + SCORE),
    en, bu, ty, sp:read_u32(RANK), sp:read_u8(P1 + LIVES)))
end
emu.register_frame_done(function()
  refresh = refresh + 1
  if refresh == 2400 then COIN:set_value(1) elseif refresh == 2408 then COIN:clear_value() end
  if refresh == 2460 then START[1]:set_value(1) elseif refresh == 2468 then START[1]:clear_value() end
  if phase == "boot" and refresh > 2470 and sp:read_u8(SCENE) == 1 and not opening then
    opening = true  -- the PS2 player usually holds shot through the opening: so does the arcade one
    local a = input_at(0); set_word(1, a & 0x10)
  end
  if phase == "boot" and refresh > 2460 and sp:read_u8(SCENE) == 2 then
    phase = "feed"
    if INJECT then
      sp:write_u32(SEED, cfg.seed0[1])
      sp:write_u32(RANK, cfg.rank0[1])
      if FRAMES ~= 0 then sp:write_u32(FRAMES, cfg.frames0[1]) end
      -- auto-fire state: the PS2 record's +607..+613 are the arcade's +600..+606 (fired, hold, counter, period,
      -- rapid-fire timers; PS2 0x0013B380, arcade 0x0C062424)
      if cfg.fire0 then for i = 1, 7 do sp:write_u8(P1 + 599 + i, cfg.fire0[i]) end end
      sp:write_u32(P1 + 0x10, cfg.xy0[1]); sp:write_u32(P1 + 0x14, cfg.xy0[2])
    end
    base = sp:read_u32(LOGIC); last = base
    row(0)
    local a, b = input_at(0); set_word(1, a); set_word(2, b)
    return
  end
  if phase ~= "feed" then return end
  if sp:read_u8(SCENE) < 2 or refresh > 2460 + 4 * total + 20000 then out:close(); machine:exit(); return end
  local lg = sp:read_u32(LOGIC)
  if lg == last then return end
  last = lg
  local n = lg - base
  row(n)
  if n >= total or n >= MAXUPD then out:close(); machine:exit(); return end
  local a, b = input_at(n); set_word(1, a); set_word(2, b)
end)
