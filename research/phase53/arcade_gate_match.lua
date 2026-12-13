-- Lockstep diagnostic: the arcade's texture-residency answers follow the PS2 recording (MAME -nodrc only).
--
-- Every enemy factory on both machines asks whether a type's textures are resident before it spawns (arcade
-- 0x0C057A50(type), PS2 0x00135D70(type), recorded by the replay as loader gate kind 0, rpl.c G_RES). Each machine
-- answers from its own texture cache, so the waits differ (research/phase53, docs/arcade-parity-k104). With
-- GATE_MATCH=gates.tsv this script puts a stub at the arcade check's entry: for a type the PS2 checked in the same
-- update it returns the PS2's first answer of that update, otherwise it runs the arcade's own check. It counts the
-- arcade's calls per type, and GATE_LOG=path lists per update the arcade's calls next to the PS2's checks.
-- GATE_STUB=hex: free arcade RAM for the stub and its tables (0x300 bytes; default 0x0C7C0000, checked zero).
-- Runs tools/arcade_sync.lua with its options (Stage 1 from the start, or START_STAGE/STAGE_STATE).
-- Black Label (ibarablk, a PS2 Noir replay; research/noir): the same stub at Black Label's check 0x0C069510 (the
-- routine matcher's twin of 0x0C057A50, the same code; rpl.c format 1002), which a Noir recording's gate log answers.
-- The Stage 2 and port controls below (BATCH_EFFECTS, PORT_LEFT, PORT_PART_WINDOW), RNG_OUT and TAPS are ibara only.
local sp = manager.machine.devices[":maincpu"].spaces.program
local BL = emu.romname() == "ibarablk"
local CHECK = BL and 0x0C069510 or 0x0C057A50
local base = tonumber(os.getenv("GATE_STUB") or "0C7C0000", 16)
local STUB, COUNTS, TABLE = base, base + 0x100, base + 0x200

local want = {}  -- want[update][type] = first PS2 answer
-- FF08_MATCH (default on for Black Label, off for ibara): a PS2 recording played live waits on its disc at each stage's
-- opening (script FF27 / FF28, G_QUEUE / G_QUEUES: the user's Noir recording, Stage 1 updates 5..462), and its FF08
-- (background textures resident, G_BG, kind 1) passes only after that. The arcade's stage script has no FF27: its
-- first record is the FF08, which waits on the arcade's own images (7 updates each). The arcade's FF08 is held (its
-- record's time set out of reach, the clock still at 0 there) until the update whose FF08 the PS2 answered ready.
local ff08_match = os.getenv("FF08_MATCH") == "1" or (BL and os.getenv("FF08_MATCH") ~= "0")
local bg_ready = {}  -- the updates whose FF08 answered ready (the first of a run of answers)
for line in io.lines((assert(os.getenv("GATE_MATCH"), "set GATE_MATCH to a gates.tsv"))) do
  local n, kind, arg, ready = line:match("^(%d+)%s+(%d+)%s+(%d+)%s+([01])$")
  if kind == "0" then
    n, arg = tonumber(n), tonumber(arg)
    assert(arg < 256, "type out of the stub's range")
    want[n] = want[n] or {}
    if want[n][arg] == nil then want[n][arg] = tonumber(ready) end
  elseif kind == "1" and ready == "1" then
    n = tonumber(n)
    if #bg_ready == 0 or bg_ready[#bg_ready] < n - 1 then bg_ready[#bg_ready + 1] = n end
  end
end
-- PS2_ROWS=ps2.txt (with FF08_MATCH): release each FF08 so that the arcade reaches the record three commands on (FF08,
-- FF05, FF09, then FF06: 0x10 bytes past the FF08 record in both machines' scripts) on the update the PS2's script
-- cursor (the rows' twelfth column) did. Without it the FF08 is released on the update before the PS2's first ready
-- answer, which assumes the PS2 runs FF08 and FF05 in one update: it does in a stage's first 512 updates, while its
-- loader fade runs a second script pass (format 49), and not after a longer disc wait (a live recording's Stage 2,
-- FF08 at its update 667: one command an update there, and the arcade ran a step ahead).
if ff08_match and os.getenv("PS2_ROWS") then
  local cursor = {}
  for line in io.lines(os.getenv("PS2_ROWS")) do
    local w = {}
    for t in line:gmatch("%S+") do w[#w + 1] = t end
    if #w >= 12 then cursor[tonumber(w[1])] = tonumber(w[12], 16) end
  end
  for i, g in ipairs(bg_ready) do
    local c = cursor[g]
    if c then
      for r = g + 1, g + 64 do
        local v = cursor[r]
        if v and v >= c + 0x10 and v < c + 0x40 then bg_ready[i] = r - 2; break end
      end
    end
  end
end
-- BOSS_WAIT (default 100 for Black Label, off for ibara): the PS2 stops waiting for a type's textures after 100
-- not-ready answers in a row and spawns it on the 100th (the user's Noir recording: the bosses of Stages 2, 3, 4 and 6,
-- types 56, 57, 58 and 60, each 100 answers of 0 and then no check, the boss in the trace an update after the last).
-- Black Label's factory keeps asking until its own check answers ready (MAME spawned the Stage 2 boss 56 updates
-- later), so the 100th answer of such a run is given as ready.
local boss_wait = tonumber(os.getenv("BOSS_WAIT") or (BL and "100" or "0"))
if boss_wait > 0 then
  local upd = {}
  for n in pairs(want) do upd[#upd + 1] = n end
  table.sort(upd)
  local run = {}  -- type -> {first, last} of its current run of not-ready answers
  local function close(t)
    local r = run[t]
    if r and r[2] - r[1] + 1 == boss_wait and not (want[r[2] + 1] and want[r[2] + 1][t] ~= nil) then
      want[r[2]][t] = 1
      emu.print_info(string.format("type %d: %d not-ready answers %d..%d, the last answered ready", t, boss_wait, r[1], r[2]))
    end
    run[t] = nil
  end
  for _, n in ipairs(upd) do
    for t, r in pairs(want[n]) do
      if r == 0 and run[t] and run[t][2] == n - 1 then run[t][2] = n
      else
        close(t)
        if r == 0 then run[t] = {n, n} end
      end
    end
  end
  for t in pairs(run) do close(t) end
end
-- GATE_NEAR=N GATE_NEAR_FROM=u (diagnostic, off by default): from update u on, a type the PS2 did not check in an
-- update takes the PS2's nearest answer for it within N updates. For a PS2 trace that has left its recording (a build
-- that plays the recording's game differently from some update on): its checks move by a few updates, the recorded
-- answers stay where the recording had them, and the PS2 answers an unrecorded check from its own texture cache.
local near_n, near_from = tonumber(os.getenv("GATE_NEAR") or "0"), tonumber(os.getenv("GATE_NEAR_FROM") or "0")
local near = {}  -- near[update][type] = {answer, distance}
if near_n > 0 then
  for m, types in pairs(want) do
    for t, r in pairs(types) do
      for n = math.max(near_from, m - near_n), m + near_n do
        if not (want[n] and want[n][t] ~= nil) then
          near[n] = near[n] or {}
          local d = math.abs(n - m)
          if not near[n][t] or d < near[n][t][2] then near[n][t] = {r, d} end
        end
      end
    end
  end
end
local SCRIPT = BL and 0x0C2ABAA4 or 0x0C2859A0
local ff08_held  -- {record, time}: the arcade's FF08 record being held and its own time
local function ff08_hold(n)
  if not ff08_match then return end
  local rec = sp:read_u32(SCRIPT)
  if ff08_held and ff08_held[1] ~= rec then  -- the record moved (a new stage's script): give back the time
    sp:write_u16(ff08_held[1], ff08_held[2]); ff08_held = nil
  end
  if sp:read_u16(rec + 2) ~= 0xFF08 then return end
  local due  -- the PS2's next FF08 pass
  for _, r in ipairs(bg_ready) do if r >= n then due = r; break end end
  -- row n is written as update n - 1 ends (tools/arcade_sync.lua): the record is given back there, and the arcade's
  -- update n runs it, as the PS2's did
  if due and due - 1 > n then
    if not ff08_held then
      ff08_held = {rec, sp:read_u16(rec)}
      sp:write_u16(rec, 0x7FFF)
      emu.print_info(string.format("FF08 at %08x held from update %d to %d", rec, n, due - 1))
    end
  elseif ff08_held then
    sp:write_u16(rec, ff08_held[2]); ff08_held = nil
  end
end
local log = os.getenv("GATE_LOG") and assert(io.open(os.getenv("GATE_LOG"), "w"))

local ORIGINAL = {0x2F86, 0x2F96, 0x2FA6, 0x2FB6, 0x6A4F, 0x2FE6}  -- 0x0C057A50..0x0C057A5A (Black Label's the same)
local installed, last_n = false, nil
-- IBARA_DRC_FLUSH=1 (the probed MAME of research/phase54): after each code patch, ask the recompiler to drop its
-- cache, so these patches also work under -drc (slowdown measurement). The word at 0x0C7FFFF8 is written back unchanged.
local drc_flush = os.getenv("IBARA_DRC_FLUSH") == "1"
local function code_changed()
  if drc_flush then sp:write_u32(0x0C7FFFF8, sp:read_u32(0x0C7FFFF8)) end
end
local function install()
  for i, w in ipairs(ORIGINAL) do
    assert(sp:read_u16(CHECK + (i - 1) * 2) == w, string.format("unexpected word at %08x", CHECK + (i - 1) * 2))
  end
  for a = base, base + 0x2FF, 4 do assert(sp:read_u32(a) == 0, string.format("GATE_STUB %08x is in use", a)) end
  local code = {0xD009, 0x614C, 0x021C, 0x7201, 0x0124,  -- r0 = COUNTS; r1 = type & 0xFF; COUNTS[r1]++
                0xD008, 0x011C, 0x4111, 0x8B01,          -- r0 = TABLE; r1 = (s8)TABLE[r1]; if r1 < 0 run the check
                0x000B, 0x6013}                          -- rts; r0 = r1
  for _, w in ipairs(ORIGINAL) do code[#code + 1] = w end  -- the words the entry jump replaces
  code[#code + 1] = 0xD103; code[#code + 1] = 0x412B; code[#code + 1] = 0x0009  -- jmp CHECK + 12
  for i, w in ipairs(code) do sp:write_u16(STUB + (i - 1) * 2, w) end
  assert(#code * 2 == 0x28)
  sp:write_u32(STUB + 0x28, COUNTS); sp:write_u32(STUB + 0x2C, TABLE); sp:write_u32(STUB + 0x30, CHECK + 12)
  for t = 0, 255 do sp:write_u8(TABLE + t, 0xFF) end
  sp:write_u16(CHECK, 0xD101); sp:write_u16(CHECK + 2, 0x412B)  -- mov.l @(1,pc),r1; jmp @r1
  sp:write_u16(CHECK + 4, 0x0009); sp:write_u16(CHECK + 6, 0x0009); sp:write_u32(CHECK + 8, STUB)
  code_changed()
  installed = true
end

if BL then
  for _, v in ipairs({"BATCH_EFFECTS", "PORT_LEFT", "PORT_PART_WINDOW", "RNG_OUT", "TAPS"}) do
    assert(not os.getenv(v), v .. " is an ibara control")
  end
end
local function gate_match(n)
  if not installed then install() end
  if last_n and log then  -- the calls made during the previous update
    local calls, ps2 = {}, {}
    for t = 0, 255 do
      local c = sp:read_u8(COUNTS + t)
      if c ~= 0 then calls[#calls + 1] = string.format("%d:%d", t, c) end
    end
    for t, r in pairs(want[last_n] or {}) do ps2[#ps2 + 1] = string.format("%d=%d", t, r) end
    table.sort(ps2)
    if #calls > 0 or #ps2 > 0 then
      log:write(string.format("%d arcade %s ps2 %s\n", last_n, table.concat(calls, ","), table.concat(ps2, ",")))
      log:flush()
    end
  end
  for t = 0, 255 do sp:write_u8(COUNTS + t, 0); sp:write_u8(TABLE + t, 0xFF) end
  for t, r in pairs(want[n] or {}) do sp:write_u8(TABLE + t, r) end
  for t, r in pairs(near[n] or {}) do sp:write_u8(TABLE + t, r[1]) end
  last_n = n
  ff08_hold(n)
end

-- BATCH_EFFECTS=1 (Stage 2 only; EXTEND_BATCH=1 one update longer): the PS2 runs the secondary background-event
-- interpreter twice around the first updates after the opening FF06 (0x0012E64C and the loader pass 0x0013C0A4), the
-- arcade's dispatcher 0x0C060F22 one record per layer per pass; repeat the arcade's layer after a success for those
-- updates (Codex's phase53 arcade_stage2_probe.lua control).
local batch, extend = os.getenv("BATCH_EFFECTS") == "1", os.getenv("EXTEND_BATCH") == "1"
local scroll_command
if batch then
  assert(os.getenv("START_STAGE") == "2", "BATCH_EFFECTS is a Stage 2 control")
  for line in io.lines((assert(os.getenv("STAGE_STATE")))) do
    local value = line:match("^scroll_command (%d+)$")
    if value then scroll_command = tonumber(value) end
  end
  assert(scroll_command, "the stage state has no opening FF06 update")
end
local function checked(address, old, new)
  assert(sp:read_u16(address) == old, string.format("unexpected word at %08x", address))
  sp:write_u16(address, new)
  code_changed()
end
local function batch_effects(n)
  if not batch then return end
  if n == scroll_command + 3 then
    checked(0x0c060f28, 0x8901, 0x8903); checked(0x0c060f2e, 0xaf72, 0xaf5f)
    checked(0x0c060f30, 0x7901, 0x0009); checked(0x0c060f32, 0x0009, 0xaf6f)
    checked(0x0c1f021c, 1, 2)
  elseif n == scroll_command + 4 then
    checked(0x0c1f021c, 2, 1); checked(0x0c1f022e, 1, 2)
  elseif n == scroll_command + 5 then
    checked(0x0c1f022e, 2, 1)
  end
  if n == scroll_command + (extend and 6 or 5) then
    checked(0x0c060f28, 0x8903, 0x8901); checked(0x0c060f2e, 0xaf5f, 0xaf72)
    checked(0x0c060f30, 0x0009, 0x7901); checked(0x0c060f32, 0xaf6f, 0x0009)
  end
end
-- PORT_LEFT=1: the arcade's Left step (0x0C062100) moves by the argument, as the PS2 port (0x0013B930) and the
-- arcade's own Right step do: a control for PS2 recordings older than replay format 25 (rng_arcade.c LEFT_STEP)
local port_left, left_done = os.getenv("PORT_LEFT") == "1", false
local function left_step()
  if port_left and not left_done then
    checked(0x0C062114, 0x5177, 0x6163)  -- mov.l @(28,r7),r1 (the speed) -> mov r6,r1 (the argument)
    left_done = true
  end
end
-- PORT_PART_WINDOW=1: enemy types 9 and 12 (handler 0x0C06FF30) do nothing while their y is negative or at least
-- 0x3C00001, as the PS2 port's handler 0x0018D3B0 (its first two branches): a control for PS2 recordings older than
-- replay format 26 (rng_arcade.c PART_WINDOW). The table entries point at a stub after the gate stub (base + 0x300).
local port_window, window_done = os.getenv("PORT_PART_WINDOW") == "1", false
local function part_window()
  if not port_window or window_done then return end
  local stub, handlers = base + 0x300, 0x0C1D9668
  for a = stub, stub + 0x33, 4 do assert(sp:read_u32(a) == 0, string.format("%08x is in use", a)) end
  local code = {0x624F,          -- exts.w r4,r2 (the slot)
                0xD108, 0x0217,  -- r1 = 0xB4; macl = slot * 0xB4
                0xD108, 0x001A, 0x301C, 0x500A,  -- r0 = 0x0C26CD40 + macl; r0 = y (+40)
                0x4011, 0x8B05,  -- y < 0: return
                0xD106, 0x3013, 0x8902,  -- y >= 0x3C00001: return
                0xD105, 0x412B, 0x0009,  -- jmp 0x0C06FF30
                0x000B, 0x0009, 0x0009}  -- rts
  for i, w in ipairs(code) do sp:write_u16(stub + (i - 1) * 2, w) end
  sp:write_u32(stub + 0x24, 0xB4); sp:write_u32(stub + 0x28, 0x0C26CD40)
  sp:write_u32(stub + 0x2C, 0x03C00001); sp:write_u32(stub + 0x30, 0x0C06FF30)
  for _, t in ipairs({9, 12}) do
    assert(sp:read_u32(handlers + t * 4) == 0x0C06FF30, "unexpected enemy handler table")
    sp:write_u32(handlers + t * 4, stub)
  end
  code_changed()
  window_done = true
end
local gate_match_only = gate_match
gate_match = function(n) gate_match_only(n); batch_effects(n); left_step(); part_window() end

-- RNG_OUT=path RNG_FIRST_TICK=t RNG_LAST_TICK=t: every arcade draw in those gameplay ticks (as
-- research/phase49/arcade_rng_tap.lua): tick scene PC PR seed_after
if os.getenv("RNG_OUT") then
  local cpu = manager.machine.devices[":maincpu"]
  local first, last = tonumber(os.getenv("RNG_FIRST_TICK")), tonumber(os.getenv("RNG_LAST_TICK"))
  local rng = assert(io.open(os.getenv("RNG_OUT"), "w"))
  RNG_TAP = sp:install_write_tap(0x0C1F6178, 0x0C1F617F, "rngtap", function(offset, data, mask)
    local t = sp:read_u32(0x0C21F880)
    if t >= first and t <= last then
      rng:write(string.format("%d %d %08X %08X %08X\n", t, sp:read_u8(0x0C392B08), cpu.state["PC"].value,
        cpu.state["PR"].value, (data >> 32) & 0xFFFFFFFF))
      rng:flush()
    end
  end)
end

-- TAPS=taps.tsv (research/phase53/export_stage.py; needs -debug -debugger none): the presses the PS2 recording has
-- without a change in its per-update held word (a button let go and pressed again between two updates). The PS2
-- playback writes the recorded edge word (+0x24E) at each update; this feed gives the arcade held words only. At the
-- arcade's edge store (0x0C05AF24, its +0x24D) in the listed tick the bits are ORed in.
if os.getenv("TAPS") then
  local dbg = assert(manager.machine.debugger, "TAPS needs -debug -debugger none")
  for line in io.lines(os.getenv("TAPS")) do
    local _, side, bits, tick = line:match("^(%d+)%s+([01])%s+(%d+)%s+(%d+)$")
    if side then
      dbg:command(string.format("bpset 0c05af24,(r3==%x)&&(d@0c21f880==%x),{r2=r2|%x;g}",
        0x0C283794 + tonumber(side) * 0x280 + 0x24D, tonumber(tick), tonumber(bits)))
    end
  end
  dbg:command("g")
end

local file = assert(io.open("tools/arcade_sync.lua", "r"))
local fixture = file:read("*a")
file:close()
local replacements
fixture, replacements = fixture:gsub("local function row%(n%)\n", "local function row(n)\n  gate_match(n)\n", 1)
assert(replacements == 1, "expected the arcade_sync.lua row hook")
local env = setmetatable({gate_match = gate_match}, {__index = _ENV})
assert(load(fixture, "@tools/arcade_sync.lua", "t", env))()
