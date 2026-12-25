-- Make MAME lose the refreshes a real board lost (its slowdown), so that a recorded run stays on the board's game passes.
--   HOLDS=file      one refresh per line (frames since the machine started; exact.py's OUT.holds); "-r" makes the
--                   blitter ready at r instead, which drops a hold of MAME's own
--   HOLD_SCRIPT=f   also run this script (to play an .inp under tools/mame_record.lua, mame_rows.lua, ... with holds)
-- The game's vblank handler (0x0C0501E0, ibara and ibarao alike) submits the finished display list only if the
-- blitter's ready bit is set; otherwise the list stays queued and the main loop waits another vblank before it reads the
-- controls and runs the next pass. So a hold is the blitter's busy flag up over that one vblank, as in a real one.
-- An .inp does not carry the holds: every playback of the run needs this script and the same file.
local machine = manager.machine
local holds, busy, raised, refresh = {}, nil, false, 0
for l in io.lines((assert(os.getenv("HOLDS"), "HOLDS: no file"))) do
  local n = tonumber(l:match("^%-?%d+")); if n then holds[math.abs(n)] = n > 0 and 1 or 0 end
end
for _, dev in pairs(machine.devices) do
  for name, id in pairs(dev.items) do if name:find("m_blitter_busy", 1, true) then busy = emu.item(id) end end
end
assert(busy, "no m_blitter_busy save item")
HOLDS_SUB = emu.register_frame_done(function()
  if raised then busy:write(0, 0); raised = false end
  local h = holds[refresh]
  if h == 1 and busy:read(0) == 0 then busy:write(0, 1); raised = true elseif h == 0 then busy:write(0, 0) end
  refresh = refresh + 1
end)
if os.getenv("HOLD_SCRIPT") then dofile(os.getenv("HOLD_SCRIPT")) end
