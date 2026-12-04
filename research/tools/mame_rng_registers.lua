-- Every arcade RNG write (0x0C1F6178) in gameplay tick REG_TICK: PC, PR, R0-R15 and 16 stack words, to DUMP_OUT.
-- PR labels sit a few instructions off the PS2's ra-8 labels: align draws by value and count. Runs arcade_gate_match.lua.
local sp = manager.machine.devices[":maincpu"].spaces["program"]
local cpu = manager.machine.devices[":maincpu"]
local out = assert(io.open(os.getenv("DUMP_OUT"), "w"))
local T = tonumber(os.getenv("REG_TICK"))
RTAP = sp:install_write_tap(0x0C1F6178, 0x0C1F617F, "rngreg", function(offset, data, mask)
  local t = sp:read_u32(0x0C21F880)
  if t == T then
    local s = string.format("%d PC %08X PR %08X", t, cpu.state["PC"].value, cpu.state["PR"].value)
    for i = 0, 15 do s = s .. string.format(" R%d=%08X", i, cpu.state["R" .. i].value) end
    local r15 = cpu.state["R15"].value
    for k = 0, 15 do s = s .. string.format(" %08X", sp:read_u32(r15 + k * 4)) end
    out:write(s .. "\n"); out:flush()
  end
end)
dofile("research/phase53/arcade_gate_match.lua")
