-- MAME 0.276 with -nodrc. Run from the repository root.
-- OUT and END configure the underlying boss trigger log (bl_cancel_log.lua).
-- ROSES_OUT records successful boss-clear rose constructions.
-- TRIALS_OUT additionally runs controlled Stage 1 cases and reports the observed items.
local machine = manager.machine
local cpu = machine.devices[":maincpu"]
local ram = cpu.spaces["program"]
local item_base, item_stride, item_count = 0x0C3BC7CC, 0x60, 256
local bullet_base, bullet_stride, bullet_count = 0x0C297B40, 0x54, 256
local ordinal_address, previous_count = 0x0C239484, 0x0C2974C6
local frame = -3100 -- the same offset as the boss trigger fixture
local roses = assert(io.open(assert(os.getenv("ROSES_OUT")), "w"))
roses:write("frame,stage,ordinal,previous_bullet_count,slot,x,y\n")

local function stage()
    return ram:read_u8(0x0C3C4170) - 1
end

-- At the constructor's flags write, its saved return address still
-- identifies the boss-clear caller. The item can be collected in this update.
local start = item_base & ~7
local last = (item_base + item_count * item_stride - 1) | 7
boss_rose_tap = ram:install_write_tap(start, last, "boss-clear roses", function(offset, data, mask)
    if cpu.state["PC"].value ~= 0x0C07CDD4 or (mask & 0xFFFFFFFF) == 0 then return end
    local relative = offset + 4 - item_base -- the low dword occupies the second lane
    if relative < 0 or relative >= item_stride * item_count or relative % item_stride ~= 0 then return end
    if ram:read_u32(cpu.state["R14"].value) ~= 0x0C0BC3B8 then return end
    roses:write(string.format("%d,%d,%d,%d,%d,%d,%d\n", frame, stage(), ram:read_u32(ordinal_address),
        ram:read_u16(previous_count), relative // item_stride,
        cpu.state["R10"].value, cpu.state["R11"].value))
    roses:flush()
end)

emu.register_frame_done(function()
    frame = frame + 1
end)
dofile("tools/stage_compare/bl_cancel_log.lua")

local trials_path = os.getenv("TRIALS_OUT")
if not trials_path then return end

local trials = {
    {0, 1}, {0, 4}, {0, 16}, {32, 4}, {64, 16}, {127, 16}, {256, 32}, {64, 0},
    {32, 1, "linked"}, {32, 1, "stale"}, {256, 200},
}
local report = assert(io.open(trials_path, "w"))
report:write("trial,frame,requested_previous_count,previous_bullet_count,seeded_roots,segment,clear_count,roses,subtypes,delays\n")
local template, trial, trial_frame = nil, 0, -100
emu.register_frame_done(function()
    if stage() ~= 1 or frame < 0 then return end
    if not template then
        for index = 0, bullet_count - 1 do
            local address = bullet_base + index * bullet_stride
            if (ram:read_u32(address) & 0x10004000) == 0x10000000 then
                template = {}
                for offset = 0, bullet_stride - 4, 4 do
                    template[offset] = ram:read_u32(address + offset)
                end
                break
            end
        end
    end
    if frame == trial_frame + 1 then
        local subtypes, values = {}, {}
        for slot = 0, item_count - 1 do
            local address = item_base + slot * item_stride
            if ram:read_u32(address) & 0x80000000 ~= 0 and ram:read_u32(address + 4) == 7 then
                subtypes[#subtypes + 1] = ram:read_u32(address + 8)
                values[#values + 1] = ram:read_u32(address + 0x5C)
            end
        end
        local raw, count, segment = table.unpack(trials[trial])
        report:write(string.format("%d,%d,%d,%d,%d,%s,%d,%d,%s,%s\n", trial, trial_frame, raw,
            ram:read_u16(previous_count), count, segment or "none", ram:read_u32(ordinal_address),
            #values, table.concat(subtypes, ";"), table.concat(values, ";")))
        report:flush()
        assert(#values == count, "the seeded roots did not produce one rose each")
        local extra = segment == "stale" and 1 or 0
        assert(ram:read_u32(ordinal_address) == count + extra, "unexpected clear ordinal")
        local observed = ram:read_u16(previous_count)
        assert(observed == raw, "could not seed the preceding occupancy")
        local divisor = (observed // 16) | 1
        for index, value in ipairs(values) do
            assert(subtypes[index] == 0, "boss clear made a different pickup tier")
            assert(value == 1 + (index + extra) // divisor, "unexpected score-popup delay")
        end
    end
    if not template or frame < trial_frame + 60 then return end
    trial = trial + 1
    if not trials[trial] then
        roses:close()
        report:close()
        machine:exit()
        return
    end

    trial_frame = frame
    local raw, count, segment = table.unpack(trials[trial])
    for index = 0, bullet_count - 1 do ram:write_u32(bullet_base + index * bullet_stride, 0) end
    for index = 0, item_count - 1 do ram:write_u32(item_base + index * item_stride, 0) end
    for index = 0, count - 1 do
        local address = bullet_base + (bullet_count - 1 - index) * bullet_stride
        for offset = 0, bullet_stride - 4, 4 do
            ram:write_u32(address + offset, template[offset])
        end
        ram:write_u32(address + 0x28, (24 + (index % 20) * 8) << 16)
        ram:write_u32(address + 0x2C, (80 + (index // 20) * 8) << 16)
    end
    if segment then
        -- Swap the root into the next slot so the clear sees the segment first.
        local child = bullet_base + 255 * bullet_stride
        local parent = child - bullet_stride
        for offset = 0, bullet_stride - 4, 4 do
            ram:write_u32(parent + offset, ram:read_u32(child + offset))
        end
        ram:write_u32(child, ram:read_u32(child) | 0x4000)
        ram:write_u32(child + 0x28, 200 << 16)
        ram:write_u16(child + 0x4C, 254)
        if segment == "stale" then
            ram:write_u16(child + 0x4E, ram:read_u16(parent + 0x4E) ~ 1)
        end
    end
    -- The native bullet pass transfers this running occupancy to previous_count.
    ram:write_u16(0x0C2B1A4A, raw)
    ram:write_u16(previous_count, raw)
    ram:write_u32(0x0C2B07FC, 1)
end)
