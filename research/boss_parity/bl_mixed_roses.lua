-- Run from the repository root in MAME 0.276 with ibarablk and -nodrc.
-- OUT is the auxiliary bl_cancel_log.lua output. The merge results go to stdout.
assert(emu.romname() == "ibarablk", "use the original Black Label set")
local machine = manager.machine
local space = machine.devices[":maincpu"].spaces.program
local input = machine.ioport.ports[":PORT_D"].fields
local items, item_stride = 0x0C3BC7CC, 0x60
local bullets, bullet_stride = 0x0C297B40, 0x54
local player = 0x0C29D1D8
local rank, boss_cancel = 0x0C297A3C, 0x0C2B07FC
local frame, bomb_frame, clear_frame = 0, nil, nil
local ordinary, boss, trial
local pair = {100, 101}

local function trace(...)
    print(...)
    io.stdout:flush()
end

local function read_record(base, stride)
    local record = {}
    for offset = 0, stride - 4, 4 do
        record[offset] = space:read_u32(base + offset)
    end
    return record
end

local function find_rose(component, delay)
    for slot = 0, 255 do
        local rose = items + slot * item_stride
        if space:read_u32(rose) & 0x80000000 ~= 0 and space:read_u32(rose + 4) == 7 and
            space:read_u32(rose + 8) == 0 and space:read_u32(rose + 0x54) == component and
            space:read_u32(rose + 0x5C) == delay then
            return read_record(rose, item_stride)
        end
    end
end

local function begin_trial(first, second, order)
    for slot = 0, 255 do space:write_u32(items + slot * item_stride, 0) end
    for i, record in ipairs({first, second}) do
        local rose = items + pair[i] * item_stride
        for offset, value in pairs(record) do space:write_u32(rose + offset, value) end
        space:write_u32(rose + 0x28, 96 << 16)
        space:write_u32(rose + 0x2C, 80 << 16)
    end
    trace("merge input", order, first[0x54], second[0x54], first[0x58], second[0x58])
    trial = {frame = frame, order = order, rank = first[0x54] + second[0x54], xtc = first[0x58] + second[0x58]}
end

local function run_trial()
    local survivors = {}
    for _, slot in ipairs(pair) do
        local rose = items + slot * item_stride
        if space:read_u32(rose) ~= 0 then survivors[#survivors + 1] = rose end
    end
    if #survivors ~= 1 then
        assert(frame < trial.frame + 30, "the two live roses did not merge")
        return
    end
    local rose = read_record(survivors[1], item_stride)
    assert(rose[4] == 7 and rose[8] == 1 and rose[0x54] == trial.rank and rose[0x58] == trial.xtc)
    trace("merge result", trial.order, "level", rose[8], "rank component", rose[0x54], "XTC component", rose[0x58])
    if trial.order == "ordinary in lower slot" then
        begin_trial(boss, ordinary, "boss in lower slot")
    else
        machine:exit()
    end
end

local function live_bullet()
    for slot = 0, 255 do
        local bullet = bullets + slot * bullet_stride
        if space:read_u32(bullet) & 0x10004000 == 0x10000000 then
            return read_record(bullet, bullet_stride)
        end
    end
end

local function place_bullet(slot, record, x, y)
    local bullet = bullets + slot * bullet_stride
    for offset, value in pairs(record) do space:write_u32(bullet + offset, value) end
    space:write_u32(bullet + 0x28, x)
    space:write_u32(bullet + 0x2C, y)
end

local function arm_bomb()
    local record = live_bullet()
    if not record then return end
    local x, y = space:read_u32(player + 0x10), space:read_u32(player + 0x14)
    for i = 1, 12 do
        place_bullet(255 - i, record, x + ((i % 4) * 32 + 16) * 65536, y + ((i // 4) * 32 - 32) * 65536)
    end
    input["P1 Button 1"]:clear_value()
    input["P1 Button 2"]:set_value(1)
    space:write_u8(player + 0x25D, 3)
    bomb_frame = frame
end

dofile("tools/stage_compare/bl_cancel_log.lua")
emu.register_frame_done(function()
    frame = frame + 1
    if frame == 4100 then
        machine:exit()
        error("controlled mixed merge did not finish")
    end
    if trial then
        run_trial()
    elseif clear_frame then
        boss = find_rose(112, 2) -- First boss-clear rose. A normal bomb rose starts with delay 1.
        if boss then
            assert(boss[0x58] == 22 and space:read_u32(boss_cancel) == 0, "boss clear did not capture the seeded XTC")
            trace("boss clear rose", frame, boss[0x54], boss[0x58], boss[0x5C])
            begin_trial(ordinary, boss, "ordinary in lower slot")
        end
    elseif bomb_frame then
        if frame == bomb_frame + 6 then input["P1 Button 2"]:clear_value() end
        ordinary = find_rose(128, 1)
        if ordinary then
            assert(space:read_u8(player + 0x25D) == 2 and space:read_u32(boss_cancel) == 0)
            trace("normal bomb rose", frame, ordinary[0x54], ordinary[0x58], ordinary[0x5C])
            space:write_u32(rank, 0x900000)
            space:write_u32(player + 0x280, 176)
            space:write_u16(player + 0x284, 128)
            space:write_u32(boss_cancel, 1)
            clear_frame = frame
        end
    elseif frame >= 3110 and space:read_u8(0x0C3C4170) == 2 then
        arm_bomb()
    end
end)
