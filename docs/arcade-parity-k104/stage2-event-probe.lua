-- Stage 2 opening-event and texture-readiness diagnostic for original Ibara (U4).
-- Run from the K99 checkout with the Phase 53 fixture applied, using MAME -nodrc.
-- BATCH_EFFECTS=1 batches the opening events. BYPASS_TEXTURE=1 forces enemy texture readiness.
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
local function stage2_variant(n)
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
