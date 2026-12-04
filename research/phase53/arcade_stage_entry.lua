-- Test-only later-stage start for the original Ibara set. State files are produced
-- by export_stage.py from the first PS2 update of that stage.
local entry = {}
local INTRO = 0x0C1EEEC6
local BOOT_SCRIPT = 0x0C28599C
local PODS = 0x0C27DC84
local ENEMIES = 0x0C26CD40
local CAMERA = 0x0C3929E0  -- the camera scroll (PS2 0x00338DD4)
local DROP_COUNT = 0x0C27DFF4  -- the kills toward the next item drop (PS2 0x00338E58)
local DROP_KIND = 0x0C275DC8  -- the dropped item's place in its kind sequence (PS2 0x00338E54)
local ITEM_LEVEL = 0x0C392D78  -- the kind-3 item level (PS2 0x00338E5C): 0x0C06BA60 raises it, new kind-3 items take it

local function fields(path)
    local cfg = {}
    for line in io.lines(path) do
        local name, values = line:match("^(%S+)%s+(.+)$")
        assert(name and not cfg[name], "invalid or duplicate stage state field")
        local words = {}
        for value in values:gmatch("%S+") do
            words[#words+1] = assert(math.tointeger(tonumber(value)), "invalid stage state number")
        end
        cfg[name] = words
    end
    return cfg
end

function entry.open(space, number, path, addr)
    local state = fields(path)
    assert(state.stage[1] == number, "stage state does not match START_STAGE")
    assert(state.side[1] == 1 or state.side[1] == 2, "expected a single player at stage entry")
    local side = state.side[1]
    local player = addr.p1 + (side-1) * addr.stride
    local setup = {side=side, tick=state.tick[1]}
    local wait = os.getenv("MATCH_STAGE_LOADER") == "1"
    local ready_command
    local release
    if wait then
        assert(state.scroll_command and state.scroll_command[1] >= 4,
            "loader alignment requires a trace with the opening FF06 command")
        release = state.scroll_command[1] - 3
    end

    function setup.loader(update)
        if not wait then return end
        if update == 1 then
            ready_command = space:read_u32(addr.script)
            assert(space:read_u16(ready_command+2) == 0xFF08 and
                space:read_u16(ready_command+6) == 0xFF05 and
                space:read_u16(ready_command+12) == 0xFF09 and
                space:read_u16(ready_command+18) == 0xFF06,
                "unexpected arcade opening background-command sequence")
            assert(space:read_u16(ready_command) == 0, "unexpected background command time")
            space:write_u16(ready_command,0x7FFF)
        elseif update == release then
            assert(space:read_u32(addr.script) == ready_command and space:read_u16(ready_command) == 0x7FFF,
                "the Stage 2 background wait did not persist")
            space:write_u16(ready_command,0)
            emu.print_info(string.format("Stage %d FF08: restored at update %d to match PS2 FF06 at %d",
                number, release, state.scroll_command[1]))
        end
    end

    function setup.warp()
        if space:read_u8(BOOT_SCRIPT) == 0 or space:read_u32(addr.logic) ~= 0
            or space:read_u32(addr.script) ~= INTRO then
            return false
        end
        -- The argument is a level-data ID. Normal order is 1, 3, 4, 2, 5, 6.
        -- Select by position in the command stream to preserve that order.
        local cursor = INTRO + number * 6
        assert(space:read_u16(cursor+2) == 0xFF02, "expected a Normal arcade stage command")
        local content = space:read_u16(cursor+4)
        assert(content >= 1 and content <= 6, "invalid Arcade level-data ID")
        space:write_u32(addr.script,cursor)
        space:write_u8(addr.scene,number)
        emu.print_info(string.format("Stage %d selects Normal level data %d", number, content))
        return true
    end

    function setup.inject()
        local script = space:read_u32(addr.script)
        if state.layers and space:read_u16(script+2) == 0xFF0F then
            local first, second = space:read_u16(script+4),space:read_u16(script+6)
            emu.print_info(string.format("Stage %d background IDs: PS2 %d/%d, arcade %d/%d",
                number, state.layers[1], state.layers[2], first, second))
        end
        space:write_u32(addr.seed,state.seed[1])
        space:write_u32(addr.rank,state.rank[1])
        if state.camera then
            emu.print_info(string.format("Stage %d camera: PS2 %08x, arcade %08x", number, state.camera[1],
                space:read_u32(CAMERA)))
            space:write_u32(CAMERA,state.camera[1])
        end
        for name, base in pairs({drop_count=DROP_COUNT, drop_kind=DROP_KIND, item_level=ITEM_LEVEL}) do
            for i, value in ipairs(state[name] or {}) do
                emu.print_info(string.format("Stage %d %s %d: PS2 %d, arcade %d", number, name, i-1, value,
                    space:read_u8(base+i-1)))
                space:write_u8(base+i-1,value)
            end
        end
        -- the absent player's record as the PS2 has it: all zero (arcade_sync.lua CLEAR_P2 at Stage 1). The
        -- arcade keeps the attract demo's ship there, and the turrets that alternate their aim between the
        -- players (0x0C057430) turn toward it (M1 Stage 2 update 1541: slot 19 aims down, the PS2 up; at 1621
        -- its bullet spawns on screen on the arcade and above it on the PS2).
        local absent = addr.p1 + (2-side) * addr.stride
        for o = 0, addr.stride-4, 4 do space:write_u32(absent+o,0) end
        space:write_u32(player+0x10,state.xy[1])
        space:write_u32(player+0x14,state.xy[2])
        space:write_u32(player+0x270,state.score[1])
        for i, value in ipairs(state.fighter) do
            space:write_u32(player+i*4,value)
        end
        space:write_u8(player+0x269,state.invincible[1])
        space:write_u8(player+0x26A,state.pod_count[1])
        -- the spawn count (PS2 +0x27C): a death drops count / 3 + 1 item sets (0x0C064A98), each with its draws. MAME's
        -- own count is its loader's; N1 Stage 6 update 3239 dropped one set on the arcade and two on the PS2.
        if state.spawns then space:write_u8(player+0x26B,state.spawns[1]) end
        for i, value in ipairs(state.weapon) do
            space:write_u8(player+0x264+i,value)
        end
        -- each pod's formation code (PS2 +0x26A + pod, arcade +0x262 + pod; the pod handlers 0x00134250 and
        -- 0x0C066A20): code 2 holds a pod at a fixed angle. Without it, N1 Stage 6's middle pod followed the stick on
        -- the arcade and stayed at 0x30 on the PS2, and its list-B shots left at angle 8 instead of 6 (update 788).
        for i, value in ipairs(state.pod_code or {}) do
            space:write_u8(player+0x261+i,value)
        end
        for index=0,2 do
            local record = state["pod"..index]
            local target = PODS + (side-1)*0x90 + index*0x30
            for i=1,9 do
                space:write_u32(target+(i-1)*4,record[i])
            end
            for i=10,13 do
                space:write_u16(target+36+(i-10)*2,record[i])
            end
            for i=0,3 do
                space:write_u8(target+44+i,(record[14]>>(8*i))&0xFF)
            end
        end
        -- the enemy slots' leftover counters (export_stage.py counter, counter2)
        for k, value in ipairs(state.counter or {}) do space:write_u8(ENEMIES + (k-1)*0xB4 + 0x9B, value) end
        for k, value in ipairs(state.counter2 or {}) do space:write_u8(ENEMIES + (k-1)*0xB4 + 0x9E, value) end
        for k, value in ipairs(state.counter3 or {}) do space:write_u8(ENEMIES + (k-1)*0xB4 + 0x98, value) end
        for k, value in ipairs(state.aim or {}) do space:write_u16(ENEMIES + (k-1)*0xB4 + 0x86, value) end
        for k, value in ipairs(state.word50 or {}) do space:write_u32(ENEMIES + (k-1)*0xB4 + 0x50, value) end
        for i, value in ipairs(state.stock) do
            space:write_u8(player+0x252+i,value)
        end
        for i, value in ipairs(state.fire) do
            space:write_u8(player+0x257+i,value)
        end
        emu.print_info(string.format("Stage %d entry: P%d, PS2 update %d/tick %d, arcade tick %d",
            number, side, state.update[1], state.tick[1], space:read_u32(addr.logic)))
    end
    return setup
end

return entry
