-- Stage 2 opening-event and texture-readiness diagnostic for original Ibara (U4).
-- Run from the repository root with START_STAGE=2 and MAME -nodrc.
-- BATCH_EFFECTS=1 batches the opening events. BYPASS_TEXTURE=1 forces enemy texture readiness.
assert(os.getenv("START_STAGE") == "2", "the probe only supports Stage 2")
local program = manager.machine.devices[":maincpu"].spaces.program
local batch = os.getenv("BATCH_EFFECTS") == "1"
local bypass = os.getenv("BYPASS_TEXTURE") == "1"
local extend = os.getenv("EXTEND_BATCH") == "1"
assert(not extend or batch, "EXTEND_BATCH requires BATCH_EFFECTS")

local function checked(address, old, new)
    assert(program:read_u16(address)==old,string.format("unexpected word at %08x",address))
    program:write_u16(address,new)
end
local scroll_command
for line in io.lines(assert(os.getenv("STAGE_STATE"))) do
    local value = line:match("^scroll_command (%d+)$")
    if value then scroll_command = tonumber(value) end
end
assert(scroll_command)

-- FF00 retries while the first type-76 group's textures are unavailable.
-- Apply the recorded PS2 wait to this one command, preserving the stage clock.
local wave = {cursor = 0x0c1efee4}
local gates = os.getenv("MATCH_WAVE_GATES")
if gates then
    for line in io.lines(gates) do
        local n, ready = line:match("^(%d+)%s+0%s+76%s+([01])$")
        if ready == "0" then
            wave.first = wave.first or tonumber(n)
        elseif ready == "1" and wave.first then
            wave.release = tonumber(n)
            break
        end
    end
    assert(wave.first and wave.release and wave.release > wave.first, "missing a completed Stage 2 type-76 wait")
end

-- A type-6 spawn consumes the command when its texture is unavailable.
-- Keep the script moving and suppress only the failed factory attempts.
local skip_type6, type6_held = {}, false
if os.getenv("MATCH_TYPE6") == "1" then
    assert(gates, "MATCH_TYPE6 requires MATCH_WAVE_GATES")
    local accepted
    for line in io.lines(gates) do
        local n, ready = line:match("^(%d+)%s+0%s+6%s+([01])$")
        n = tonumber(n)
        if n and n > wave.release then
            if ready == "1" then
                accepted = n
                break
            end
            skip_type6[n] = true
        end
    end
    assert(accepted, "missing the first successful Stage 2 type-6 request")
end

local function stage2_variant(n)
    if type6_held then
        checked(0x0c07a682, 0xe000, 0x480b)
        type6_held = false
    end
    if skip_type6[n] then
        assert(program:read_u32(0x0c2859a0) == 0x0c1efeee,
            "expected the first Stage 2 type-6 command")
        checked(0x0c07a682, 0x480b, 0xe000)
        type6_held = true
    end
    if n == wave.first or n == wave.release then
        assert(program:read_u32(0x0c2859a0) == wave.cursor and program:read_u16(wave.cursor+2) == 0xff00,
            "expected the Stage 2 FF00 type-76 command")
        if n == wave.first then
            checked(wave.cursor, 0, 0x7fff)
        else
            checked(wave.cursor, 0x7fff, 0)
        end
    end
    if bypass then
        if n==1 then checked(0x0c0a3494,0x480b,0xe001) end
        if n==500 then checked(0x0c0a3494,0xe001,0x480b) end
    end
    if not batch then return end
    local restore_update = scroll_command + (extend and 6 or 5)
    -- Repeat the current layer after a successful dispatch during the opening.
    -- Keep the failure branch on its original path so an unavailable event can wait.
    if n==scroll_command+3 then
        checked(0x0c060f28,0x8901,0x8903)
        checked(0x0c060f2e,0xaf72,0xaf5f)
        checked(0x0c060f30,0x7901,0x0009)
        checked(0x0c060f32,0x0009,0xaf6f)
        checked(0x0c1f021c,1,2)
    elseif n==scroll_command+4 then
        checked(0x0c1f021c,2,1)
        checked(0x0c1f022e,1,2)
    elseif n==scroll_command+5 then
        checked(0x0c1f022e,2,1)
    end
    if n == restore_update then
        checked(0x0c060f28,0x8903,0x8901)
        checked(0x0c060f2e,0xaf5f,0xaf72)
        checked(0x0c060f30,0x0009,0x7901)
        checked(0x0c060f32,0xaf6f,0x0009)
    end
end

local file = assert(io.open("tools/arcade_sync.lua", "r"))
local fixture = file:read("*a")
file:close()
local replacements
fixture, replacements = fixture:gsub("local function row%(n%)\n",
    "local function row(n)\n    stage2_variant(n)\n", 1)
assert(replacements == 1, "expected the Phase 53 arcade_sync.lua row hook")
local env = setmetatable({stage2_variant = stage2_variant}, {__index = _ENV})
assert(load(fixture, "@tools/arcade_sync.lua", "t", env))()
