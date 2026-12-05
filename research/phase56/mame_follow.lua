-- Follow a run's own slowdown while its input file plays back (research/phase56). Needs -debug (-debugger none).
--
-- A player's MAME and this one can disagree on a frame where an update only just fits before the next refresh (run 2
-- frame 9,658: the player's game skipped that refresh, this one did not), and the inputs, which are per frame, then
-- meet other updates. The game's main loop ends each iteration in the refresh wait 0x0C04A0A4(r4 = 1: return after
-- one more refresh). FOLLOW_LOG=run.txt (tools/mame_record.lua's log) sets r4 at each call to the refreshes until the
-- log's next update (0 when this game is one update behind), so the updates fall on the log's frames. It acts only
-- while the tick runs (the next logged tick change in the same scene at most 3 refreshes away, attract included:
-- -debug alone moved run 2's attract by a refresh at frame 2,020) and never changes anything else.
--
-- GATES=... runs research/phase56/mame_gates.lua and ROWS=... tools/mame_rows.lua alongside. FOLLOW_OUT=path lists
-- each frame where it changed the wait ("frame r4").
local dbg = manager.machine.debugger
local ticks, scenes = {}, {}
for line in io.lines((assert(os.getenv("FOLLOW_LOG"), "set FOLLOW_LOG to the run's log"))) do
  if line:sub(1, 1) ~= "#" then
    local f, s, t = line:match("^(%d+) (%d+) (%d+)")
    ticks[tonumber(f)], scenes[tonumber(f)] = tonumber(t), tonumber(s)
  end
end
local last = #ticks
local nxt = {}  -- nxt[h]: the first frame after h whose tick differs from h's
do
  local k = nil
  for h = last, 0, -1 do
    nxt[h] = k
    if h > 0 and ticks[h] ~= ticks[h - 1] then k = h end
  end
end
local fout = os.getenv("FOLLOW_OUT") and assert(io.open(os.getenv("FOLLOW_OUT"), "w"))
-- The two values per frame sit in arcade RAM the game never uses (0x0C7C0000, research/phase53's stub area), so no
-- debugger command runs between frames (one per frame moved run 2's attract by a refresh): +0 the log's tick at the
-- end of this frame, +4 the refreshes to the log's next update (0: leave the wait alone).
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local VARS = 0x0C7C0000
for a = VARS, VARS + 0xFC, 4 do assert(sp:read_u32(a) == 0, string.format("%08x is in use", a)) end
dbg:command('bpset 0c04a0a4,d@0c7c0004,{temp2=r4;r4=(d@0c21f880+1==d@0c7c0000)?0:d@0c7c0004;printf "R %d %d",temp2,r4;g}')
dbg:command("g")
local frame, seen = 0, 0
local function setup(h)
  local u = nxt[h]
  local stage = scenes[h] and u and scenes[u] == scenes[h]
  local wait = (stage and u - h <= 3) and (u - h) or 0
  sp:write_u32(VARS, ticks[h] or 0)
  sp:write_u32(VARS + 4, wait)
end
setup(0)
FOLLOW_FRAME = emu.add_machine_frame_notifier(function()
  if fout then
    local log = dbg.consolelog
    for i = seen + 1, #log do
      local a, b = log[i]:match("^R (%d+) (%d+)")
      if a and a ~= b then fout:write(string.format("%d %s\n", frame, b)) end
    end
    seen = #log
  end
  frame = frame + 1
  setup(frame)
end)
FOLLOW_STOP = emu.add_machine_stop_notifier(function() if fout then fout:close() end end)
if os.getenv("GATES") then dofile("research/phase56/mame_gates.lua") end
if os.getenv("ROWS") then dofile("tools/mame_rows.lua") end
