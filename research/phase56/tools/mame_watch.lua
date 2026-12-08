-- Who writes this word, who calls this routine: MAME debugger watchpoints and breakpoints with no window, limited
-- to a range of gameplay ticks, logged to error.log in MAME's working folder; then tools/mame_rows.lua runs as usual
-- (ROWS_STOP_AT ends the run). Needs `-debug -debugger none -log`.
--
--   WP="0C26CE70 4 14E2F 14E48; 0C27E0FC FC 14E47 14E48" BP="0C0A81B0 14E47 14E48" \
--   ROWS=rows.txt ROWS_STOP_AT=85258 mame ibara ... -playback run.inp -nodrc -debug -debugger none -log \
--     -autoboot_script research/phase56/tools/mame_watch.lua
--
-- WP: "address length first_tick last_tick" (hex, ';' between entries): each write to [address, address+length)
--   while the gameplay tick (0x0C21F880) is in range logs "W addr data t=tick pc pr r0..r8" (pc is the instruction
--   after the store; for a halfword or byte store the address is the one written).
-- BP: "pc first_tick last_tick": each time the routine starts in range logs "B pc t=tick pr r4..r14" (pr = the
--   caller's return address, r4..r7 the arguments; a fifth argument is at @r15).
-- Ticks: the dump labels and these conditions use the gameplay tick = update + tick0 (run 5: 320). Writes made by
-- an update's code happen while the tick still reads the previous value: watch a tick or two before the label.
local cpu = manager.machine.devices[":maincpu"]
local function split(s, sep)
  local out = {}
  for part in (s or ""):gmatch("[^" .. sep .. "]+") do
    if part:match("%S") then out[#out + 1] = part end
  end
  return out
end
local started = false
emu.register_frame_done(function()
  if started then return end
  started = true
  for _, e in ipairs(split(os.getenv("WP"), ";")) do
    local w = split(e, " ")
    local cond = string.format("d@0c21f880 >= %s && d@0c21f880 <= %s", w[3], w[4])
    cpu.debug:wpset(cpu.spaces["program"], "w", tonumber(w[1], 16), tonumber(w[2], 16), cond,
      'logerror "W %08x %08x t=%x pc=%08x pr=%08x r0=%08x r1=%08x r2=%08x r3=%08x r4=%08x r5=%08x r6=%08x r7=%08x ' ..
      'r8=%08x\\n",wpaddr,wpdata,d@0c21f880,pc,pr,r0,r1,r2,r3,r4,r5,r6,r7,r8; g')
  end
  for _, e in ipairs(split(os.getenv("BP"), ";")) do
    local w = split(e, " ")
    local cond = string.format("d@0c21f880 >= %s && d@0c21f880 <= %s", w[2], w[3])
    cpu.debug:bpset(tonumber(w[1], 16), cond,
      'logerror "B %08x t=%x pr=%08x r4=%08x r5=%08x r6=%08x r7=%08x r8=%08x r9=%08x r10=%08x r11=%08x r12=%08x ' ..
      'r13=%08x r14=%08x\\n",pc,d@0c21f880,pr,r4,r5,r6,r7,r8,r9,r10,r11,r12,r13,r14; g')
  end
  cpu.debug:go()
end)
local here = debug.getinfo(1, "S").source:match("^@(.*)/[^/]*$") or "."
dofile(os.getenv("ROWS_LUA") or (here .. "/../../../tools/mame_rows.lua"))
