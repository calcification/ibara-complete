-- With ../pcb_passes.lua (dofile both; run MAME with -debug -debugger none -nodrc): logs the frame and beam line at
-- which the game runs its input routine (BP, default 0x0C05AF10) once a pass, to RT. Result on the session: lines
-- 242-244 in play (just after vblank, about 0.15 ms of spread).
local dbg = manager.machine.debugger
dbg:command('bpset ' .. (os.getenv("BP") or "0C05AF10") .. ',1,{printf "R %d %d %d",d@0C286298,frame,beamy; g}')
local f = assert(io.open(os.getenv("RT"), "w"))
local n = 0
emu.register_frame_done(function()
  local log = dbg.consolelog
  for i = n + 1, #log do f:write(log[i], "\n") end
  n = #log
end)
REC_RT = emu.add_machine_stop_notifier(function() f:close() end)
