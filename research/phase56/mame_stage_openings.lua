-- Each stage's opening on the arcade: which images its loader uploads (the residency table 0x0C38BC64 going to
-- 0x4000 | id) and when the stage script's cursor (0x0C2859A0) moves, for the first 120 updates (research/phase56).
-- WARP=0 plays Stage 1 from a coin at refresh 2400; WARP=2..6 starts that stage through the intro script, as
-- research/phase53/arcade_stage_entry.lua's warp (the queue then still holds Stage 1's 25a and 30b first).
-- Prints "STAGE n update:image ... cur<address>@update ...". Writes nothing but the warp.
--   WARP=4 mame ibara -nvram_directory NV -cfg_directory EMPTY -noreadconfig -video none -sound none -nothrottle \
--     -autoboot_delay 0 -autoboot_script research/phase56/mame_stage_openings.lua
local sp=manager.machine.devices[":maincpu"].spaces["program"]
local C=manager.machine.ioport.ports[":PORT_C"]
local coin, start = C.fields["Coin 1"], C.fields["1 Player Start"] or C.fields["P1 Start"]
local N=tonumber(os.getenv('WARP'))
local INTRO, BOOT_SCRIPT, SCRIPT, SCENE, LOGIC = 0x0C1EEEC6, 0x0C28599C, 0x0C2859A0, 0x0C392B08, 0x0C21F880
local n, warped, t0, pc, out = 0, false, nil, nil, {}
local prev={}
emu.register_frame_done(function()
  n=n+1
  if n==2400 then coin:set_value(1) elseif n==2408 then coin:clear_value() end
  if n==2460 then start:set_value(1) elseif n==2468 then start:clear_value() end
  if not warped and n>2460 and sp:read_u8(BOOT_SCRIPT)~=0 and sp:read_u32(LOGIC)==0 and sp:read_u32(SCRIPT)==INTRO then
    if N > 0 then sp:write_u32(SCRIPT, INTRO + N*6); sp:write_u8(SCENE, N) end
    warped=true
  end
  if warped and sp:read_u8(SCENE)==math.max(N,1)+1 then
    local t=sp:read_u32(LOGIC)
    if not t0 then t0=t end
    local ups={}
    for i=0,511 do local v=sp:read_u16(0x0C38BC64+2*i); if v~=prev[i] and v&0xC000==0x4000 then ups[#ups+1]=string.format("%x",v&0x3fff) end; prev[i]=v end
    local cur=sp:read_u32(SCRIPT)
    if #ups>0 then out[#out+1]=string.format("%d:%s",t-t0,table.concat(ups,",")) end
    if pc and cur~=pc then out[#out+1]=string.format("cur%08x@%d",cur,t-t0) end
    pc=cur
    if t-t0>120 then print("STAGE",N,table.concat(out," ")); manager.machine:exit() end
  else
    for i=0,511 do prev[i]=sp:read_u16(0x0C38BC64+2*i) end
  end
  if n>9000 then print("timeout scene",sp:read_u8(SCENE)); manager.machine:exit() end
end)
