-- Original Ibara: log every arcade rand draw (a write to the seed 0x0C1F6178) in a window of native gameplay ticks,
-- for MAME master (Codex's arcade_rng_trace.lua needs MAME 0.276's debugger console). Works with -drc when the probe
-- is on (IBARA_PROBE and IBARA_PROBE_EVENTS keep RAM on the taps); PR is the draw's return address (exact enough to
-- name the call), PC only the recompiled block. The usual tools/arcade_sync.lua variables apply.
--   RNG_OUT=draws.txt RNG_FIRST_TICK=1020 RNG_LAST_TICK=1030 MAXUPD=712 REPLAY=... LOADER_GATES=... MATCH_RESIDENCY=1
--   IBARA_PROBE=probe.txt IBARA_PROBE_EVENTS=tick:0c21f880:0 OUT=arc.txt cv1k ibara -drc ...
--   -autoboot_script research/phase49/arcade_rng_tap.lua
-- RNG_OUT lines: tick scene PC PR seed_after
local cpu = manager.machine.devices[":maincpu"]
local sp = cpu.spaces["program"]
local first = assert(tonumber(os.getenv("RNG_FIRST_TICK"))); local last = assert(tonumber(os.getenv("RNG_LAST_TICK")))
local out = assert(io.open(assert(os.getenv("RNG_OUT"), "set RNG_OUT"), "w"))
-- the end address must be 8-byte aligned on this bus
RNG_TAP = sp:install_write_tap(0x0C1F6178, 0x0C1F617F, "rngtap", function(offset, data, mask)
  local t = sp:read_u32(0x0C21F880)
  if t >= first and t <= last then  -- data: the 64-bit bus word, the new seed in its top half
    out:write(string.format("%d %d %08X %08X %08X\n", t, sp:read_u8(0x0C392B08), cpu.state["PC"].value,
      cpu.state["PR"].value, (data >> 32) & 0xFFFFFFFF))
  end
end)
RNG_STOP = emu.add_machine_stop_notifier(function() out:close() end)
dofile("tools/arcade_sync.lua")
