-- Original Ibara debugger probe. Run with -debug -debugger none -nodrc and a
-- debug script containing "g". Usual tools/arcade_sync.lua variables apply.
-- RNG_OUT names a local log. RNG_FIRST_TICK and RNG_LAST_TICK use native
-- arcade gameplay ticks (Stage 1 starts at 320 in the fixture).
assert(emu.romname() == "ibara", "use original Ibara")
local machine = manager.machine
local debugger = assert(machine.debugger, "enable the MAME debugger with -debug -nodrc")
local cpu = machine.devices[":maincpu"]
local first = tonumber(os.getenv("RNG_FIRST_TICK") or "936")
local last = tonumber(os.getenv("RNG_LAST_TICK") or "952")
assert(first and last and first >= 0 and last >= first, "invalid RNG tick window")
local output = assert(io.open(assert(os.getenv("RNG_OUT"), "set RNG_OUT"), "w"))
local condition = string.format("d@0c21f880>=%x && d@0c21f880<=%x && b@0c392b08==2", first, last)
cpu.debug:bpset(0x0c0afe40, condition,
    [[printf "RNG %08X %08X %08X %08X %08X",d@0c21f880,pr,d@r14,d@0c1f6178,r4;g]])

emu.register_stop(function()
    output:write("tick_hex return_pc_hex parent_return_pc_hex seed_before_hex r4_hex\n")
    for i = 1, #debugger.consolelog do
        local line = debugger.consolelog[i]
        if line and line:match("^RNG ") then output:write(line:sub(5), "\n") end
    end
    output:close()
end)

dofile("tools/arcade_sync.lua")
