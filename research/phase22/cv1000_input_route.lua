-- Original Ibara parent set. The route begins on the refresh after the first live hostile shot.
assert(emu.romname() == "ibara", "use the base Ibara parent set")
local machine = manager.machine
local ram = machine.devices[":maincpu"].spaces.program
local ports = machine.ioport.ports
local deadline = dofile("research/phase22/cv1000_deadline.lua").open(machine, os.getenv("IBARA_DEADLINE"))
local plan = {}
for line in io.lines((assert(os.getenv("IBARA_PLAN"), "set IBARA_PLAN"))) do
    local mask = assert(tonumber(line), "invalid controller mask")
    assert(mask >= 0 and mask <= 63 and mask % 1 == 0, "only directions, shot and bomb belong in this route")
    plan[#plan + 1] = mask
end
assert(#plan > 0, "empty input plan")
local playback = os.getenv("IBARA_PLAYBACK") == "1"
local output = assert(io.open(assert(os.getenv("IBARA_TRACE"), "set IBARA_TRACE"), "w"))
output:write("frame,tick,observed_input,player_x,player_y,score,rank,bombs,hostile_bullets\n")

local function set(port, name, pressed)
    local field = assert(ports[port].fields[name], name)
    if pressed then field:set_value(1) else field:clear_value() end
end

local buttons = {"P1 Up", "P1 Down", "P1 Left", "P1 Right", "P1 Button 1", "P1 Button 2"}
local function drive(mask)
    for i, name in ipairs(buttons) do
        set(":PORT_D", name, (mask & (1 << (i - 1))) ~= 0)
    end
end

local function count_bullets()
    local count = 0
    for index = 0, 255 do
        if (ram:read_u32(0x0C27E0FC + index * 0x54) & 0x10004000) == 0x10000000 then
            count = count + 1
        end
    end
    return count
end

local player, tick = 0x0C283794, 0x0C21F880
local refresh, anchor, initial_tick = 0, nil, nil
emu.register_frame_done(function()
    refresh = refresh + 1
    if not playback then
        if refresh == 2400 or refresh == 2408 then set(":PORT_C", "Coin 1", refresh == 2400) end
        if refresh == 2460 or refresh == 2468 then set(":PORT_C", "1 Player Start", refresh == 2460) end
    end

    if not anchor then
        if refresh > 2468 and ram:read_u8(0x0C392B08) == 2 and ram:read_u8(0x0C21CA15) ~= 1 and
                (ram:read_u32(player) & 0x04000000) ~= 0 and count_bullets() > 0 then
            anchor, initial_tick = refresh, ram:read_u32(tick)
            if deadline then deadline.sample("stage1_input_route", 0, 0) end
            if not playback then drive(plan[1]) end
        elseif refresh >= 4200 then
            error("Stage 1 did not reach the first hostile shot")
        end
        return
    end

    local frame = refresh - anchor - 1
    local observed = (~ports[":PORT_D"]:read()) & 63
    local elapsed = ram:read_u32(tick) - initial_tick
    assert(observed == plan[frame + 1], string.format("frame %d observed %d expected %d", frame, observed, plan[frame + 1]))
    output:write(string.format("%d,%d,%d,%d,%d,%d,%d,%d,%d\n", frame, elapsed, observed,
        ram:read_i32(player + 0x10), ram:read_i32(player + 0x14), ram:read_u32(player + 0x270),
        ram:read_u32(0x0C27DFF8), ram:read_u8(player + 0x256), count_bullets()))
    if deadline then deadline.sample("stage1_input_route", frame + 1, elapsed) end
    if frame + 1 == #plan then
        output:close()
        if deadline then deadline.close() end
        machine:exit()
    elseif not playback then
        drive(plan[frame + 2])
    end
end)
