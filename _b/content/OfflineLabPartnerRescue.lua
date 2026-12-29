-- OfflineLabPartnerRescue (2026-12-29). In the five ST402 quests, support hunters no longer stay stuck on the narrow
-- ledges between the arenas. Every other quest keeps what it has. Three parts, each works without the others:
--
-- 1. Arrival distance. Two "ride to the target" actions of the beta stop riding much earlier than in the full game
--    (_Reach 10.0 and 7.5 instead of 3.0, _FixedSpeedLv 5 instead of 3), so a hunter can count as arrived on a ledge
--    below the arena. They get the full game's numbers when the action starts. The action is told by its file name:
--    another action has the same numbers as the second one, and many actions own 3.0 and 3. The objects changed here
--    are remembered and get their old numbers back outside these quests.
-- 2. Failed destination. app.mcNpcNavHelper_Porter keeps the last destination it failed to reach and refuses to start
--    (0x1404d0870) for any new one within 3 m of it. Nothing clears it, and the full game has no such memory.
-- 3. Safety net. A hunter that still stays on a ledge, or stays behind in an arena the fight has left, is put next to
--    the player with the game's own app.NpcPartnerUtil.warpToPlayerNear. The arenas are one way (1 > 2 > 3 > 4).
--    Never moved: a hunter in the arena of the player or of the monster, near the player, in the camp, on a ledge
--    close to the monster (unless it keeps getting on and off the Seikret), and the advisor. Nothing is counted while
--    the player is not in an arena, the monster is between arenas, a cutscene plays or the game is paused.
--
-- Everything is looked at once a second; nothing is called per frame.
local TAG = "[PartnerRescue] "
local QUESTS = {"MISSION_107001", "MISSION_107002", "MISSION_630007", "MISSION_110018", "MISSION_110019"}
local REACH = {                                                        -- file name, beta _Reach
    {"/cbtcmn_target_apporching_porter_streakaction", 10.0},
    {"/hntcmn_movement_porter_streakaction", 7.5},
}
local OLD_SPEED, NEW_REACH, NEW_SPEED, MOVE_TYPE = 5, 3.0, 3, 6
local ZONES = {                                                        -- lowest and highest corner of the floor
    {-569.1, 84.6, 671.9, -490.5, 92.7, 746.0},
    {-408.0, 130.5, 689.0, -312.3, 140.7, 808.1},
    {-342.0, 149.4, 785.9, -244.5, 153.3, 855.8},
    {-304.2, 73.8, 800.0, -211.5, 80.1, 866.0},
    {-634.2, 109.5, 663.2, -608.4, 111.0, 682.4},                      -- camp
}
local CAMP = 5
local STILL = 10.0                                                     -- m, "has not moved on"
local NEAR_PLAYER, NEAR_MONSTER = 25.0, 30.0                           -- m, on the ground
local LEDGE, LEDGE_BLIND, BEHIND, LONG, CLOSE = 15, 30, 20, 60, 25     -- s
local MOUNTS = 3                                                       -- on/off changes that make a close hunter a stuck one
local REST, RETRY, CHECK, TRIES = 20, 5, 2, 5                          -- s, s, s, count

local seen, active, quest = {}, false, nil
local function note(s) log.info(TAG .. s) end
local function once(s) if not seen[s] then seen[s] = true note(s) end end
local function bits(f) return (string.unpack("<I4", string.pack("<f", f))) end
local function type_of(name) return sdk.find_type_definition(name) end
local function method(type_name, name) local td = type_of(type_name) return td and td:get_method(name) end
local function offset(type_name, name)
    local td = type_of(type_name)
    local f = td and td:get_field(name)
    return f and f:get_offset_from_base()
end
local function values(type_name, names)
    local td, out, n = type_of(type_name), {}, 0
    for _, name in ipairs(names) do
        local f = td and td:get_field(name)
        local v = f and f:get_data(nil)
        if v then out[v] = name n = n + 1 end
    end
    return out, n
end

local quests, quest_count = values("app.MissionIDList.ID", QUESTS)
local kinds, kind_count = values("app.NpcPartnerDef.PARTNER_TYPE", {"RESCURE", "EXTRA", "GUEST"})
local function active_quest()
    local mm = sdk.get_managed_singleton("app.MissionManager")
    local qd = mm and mm:get_field("_QuestDirector")
    local id = qd and qd:call("getActiveMissionID")
    return id ~= nil and quests[id] or nil
end

-- 1. arrival distance -------------------------------------------------------------------------------------------------
local PARAM = "app.NpcStreakEffects.cSetScoringPoint_LStickParam"
local AT_REACH = offset("app.NpcStreakEffects.cNaviParamBase", "_Reach")
local AT_SPEED = offset("app.NpcStreakEffects.cAIMoveParamBase", "_FixedSpeedLv")
local AT_MOVE = offset("app.NpcStreakEffects.cAIMoveParamBase", "_MoveType")
local setup = method("app.mcNpcStreakUpdater.cNpcStreakEffectUpdater", "setup")
local changed = {}                                                     -- {object, old _Reach}

local function holds(p, reach, speed)
    return p:read_dword(AT_REACH) & 0xffffffff == bits(reach) and p:read_dword(AT_SPEED) & 0xffffffff == speed
end
local function put(p, reach, speed) p:write_dword(AT_REACH, bits(reach)) p:write_dword(AT_SPEED, speed) end

local function on_action(data)
    local holder = data and data:get_field("_LStickEffectParam")
    local p = holder and holder:get_field("_Param")
    if not p or p:get_type_definition():get_full_name() ~= PARAM or p:read_dword(AT_MOVE) ~= MOVE_TYPE then return end
    for _, r in ipairs(REACH) do
        if holds(p, r[2], OLD_SPEED) then
            local path = data:call("get_Path")
            if path and tostring(path):lower():find(r[1], 1, true) then
                p:add_ref()
                changed[#changed + 1] = {p, r[2]}
                put(p, NEW_REACH, NEW_SPEED)
                once(string.format("arrival %.1f -> %.1f m: %s", r[2], NEW_REACH, r[1]:sub(2)))
                return
            end
        end
    end
end

local function put_back()
    for _, c in ipairs(changed) do
        if holds(c[1], NEW_REACH, NEW_SPEED) then put(c[1], c[2], OLD_SPEED) end
        c[1]:release()
    end
    changed = {}
end

-- hunters -------------------------------------------------------------------------------------------------------------
local AT_FAILED = offset("app.mcNpcNavHelper_Porter", "_LatestFailedDestination")
local warp = method("app.NpcPartnerUtil", "warpToPlayerNear(app.NpcAccessor)")
local cutscene = method("app.GA", "get_IsEventPlaying")

local function place(ch)
    local go = ch and ch:call("get_GameObject")
    local tr = go and go:call("get_Transform")
    local p = tr and tr:call("get_Position")
    return p and {p.x, p.y, p.z}
end
local function ground(a, b) return math.sqrt((a[1] - b[1]) ^ 2 + (a[3] - b[3]) ^ 2) end
local function inside(z, p, side, down, up)
    return p[1] >= z[1] - side and p[1] <= z[4] + side and p[3] >= z[3] - side and p[3] <= z[6] + side
        and p[2] >= z[2] - down and p[2] <= z[5] + up
end
local function zone(p)
    for i, z in ipairs(ZONES) do if inside(z, p, 1.5, 3, 3) then return i end end
end
-- the arenas a monster can be in: wide and high, because it is big and can fly
local function monster_zones(p)
    local out, n = {}, 0
    for i = 1, CAMP - 1 do if inside(ZONES[i], p, 3, 5, 25) then out[i] = true n = n + 1 end end
    return out, n
end

local function helper_of(accessor)
    local c = accessor:call("get_Controller")
    local e = c and c:call("get_ControllerEntity")
    local n = e and e:call("get_NaviController")
    return n and n:call("get_NavHelper_Porter")
end
local function target_of(accessor)
    local pc = accessor:call("get_PartnerController")
    local t = pc and pc:call("get_TargetHolder")
    if not (t and t:call("get_Valid")) then return nil end
    local j = t:call("getTargetJoint()")
    local tr = j and j:call("get_Owner")
    local p = tr and tr:call("get_Position")
    return p and {p.x, p.y, p.z}
end
local function action_of(accessor)
    local pc = accessor:call("get_PartnerController")
    local s = pc and pc:call("get_StreakUpdater")
    local e = s and s:get_field("_EffectUpdater")
    local d = e and e:get_field("_StreakActionData")
    local path = d and d:call("get_Path")
    return path and tostring(path):match("([^/]+)$") or "none"
end

local clock, hunters = 0, {}                                           -- counted seconds; one record per member index

local function describe(h, s, monster)
    local ok, action = pcall(action_of, h.accessor)
    return string.format("%s #%d at (%.0f, %.0f, %.0f) %s, riding %s, monster %s, action %s", h.kind, h.index,
        h.pos[1], h.pos[2], h.pos[3], s.zone and "arena " .. s.zone or "ledge", tostring(h.riding),
        monster and string.format("%.0f m", ground(h.pos, monster)) or "unknown", ok and action or "?")
end

local function forget(s) s.still, s.total, s.mounts, s.anchor, s.told, s.close = 0, 0, 0, nil, false, nil end

local function settle(h, s, player)                                    -- did the last move work?
    if not s.check or clock < s.check then return end
    s.check = nil
    if ground(h.pos, player) <= NEAR_PLAYER then s.tries = 0 forget(s) return end
    s.tries, s.wait = s.tries + 1, clock + RETRY
    if s.tries >= TRIES then note(string.format("gave up on %s #%d", h.kind, h.index)) end
end

local function judge(h, s, dt, player, player_zone, monster, fought)
    settle(h, s, player)
    local last = s.last
    if s.riding ~= nil and s.riding ~= h.riding then s.mounts = s.mounts + 1 end
    s.riding, s.last, s.zone = h.riding, h.pos, zone(h.pos)
    if s.zone and (fought[s.zone] or s.zone >= player_zone) then return forget(s) end   -- the camp counts as the last
    if ground(h.pos, player) <= NEAR_PLAYER and math.abs(h.pos[2] - player[2]) <= NEAR_PLAYER then return forget(s) end
    local close, where, count = false, nil, 0
    if monster then
        where, count = monster_zones(monster)
        if count == 0 or not where[player_zone] then return end        -- between arenas, or the player is not there yet
        close = ground(h.pos, monster) <= NEAR_MONSTER
    elseif s.zone then
        return                                                         -- the monster may be in this very arena
    end
    if close and s.zone then return forget(s) end
    if s.close ~= close then forget(s) s.close = close end
    if not s.anchor or ground(h.pos, s.anchor) > STILL then s.anchor, s.still = h.pos, 0 end
    s.still, s.total = s.still + dt, s.total + dt
    if s.still >= 5 and not s.told then s.told = true note("waiting: " .. describe(h, s, monster)) end
    local stuck
    if close then
        stuck = s.still >= CLOSE and s.mounts >= MOUNTS
    else
        local limit = s.zone and BEHIND or monster and LEDGE or LEDGE_BLIND
        stuck = s.still >= limit or s.total >= LONG
    end
    if not stuck or s.check or s.tries >= TRIES or clock < s.wait then return end
    if last and math.abs(last[2] - h.pos[2]) > 2 then return end       -- in the middle of a jump
    note(string.format("moved to the player after %.0f s: %s", s.still, describe(h, s, monster)))
    s.check, s.wait = clock + CHECK, clock + REST
    warp:call(nil, h.accessor)
end

local function members(each)
    local nm = sdk.get_managed_singleton("app.NpcManager")
    local pm = nm and nm:call("get_PartnerManager")
    local list = pm and pm:get_field("_PartnerList")
    if not list then return end
    for i = 0, list:get_size() - 1 do
        local ok, err = pcall(function()
            local c = list:get_element(i)
            local kind = c and c:call("get_Valid") and kinds[c:call("get_PartnerType")]
            if not kind then return end
            local info = pm:call("getQuestMember(System.Int32)", i)
            local accessor = info and info:call("get_CharacterValid") and info:call("get_NpcAccessor")
            if accessor then each(i, kind, accessor) end
        end)
        if not ok then once("Error, left alone: " .. tostring(err)) end
    end
end

local rescue = warp and cutscene and kind_count == 3
local odd = false
local function every_second(dt)
    odd = not odd
    local wipe = AT_FAILED and odd
    if rescue and cutscene:call(nil) then hunters = {} return end
    local pm = sdk.get_managed_singleton("app.PlayerManager")
    local me = pm and pm:call("getMasterPlayer")
    local ch = me and me:call("get_Character")
    local player = place(ch)
    if not player or (ch:call("get_DeltaTime") or 0) <= 0 then return end
    local here = rescue and zone(player)
    if here == CAMP then here = nil end
    if not (wipe or here) then return end
    clock = clock + dt
    local list, any, fought = {}, nil, {}
    members(function(index, kind, accessor)
        if wipe then
            local helper = helper_of(accessor)
            if helper and helper:read_byte(AT_FAILED) ~= 0 then
                helper:write_byte(AT_FAILED, 0)
                once("a failed destination was cleared")
            end
        end
        if not here then return end
        local body = accessor:call("get_Character")
        local pos = place(body)
        if not pos then return end
        local h = {index = index, kind = kind, accessor = accessor, pos = pos, riding = body:call("get_IsPorterRiding"),
            target = target_of(accessor)}
        if h.target and ground(h.target, player) < 1 then h.target = nil end   -- it follows or helps the player
        if h.target then                                               -- arenas a monster is in, seen by any hunter
            any = any or h.target
            for i in pairs((monster_zones(h.target))) do fought[i] = true end
        end
        list[#list + 1] = h
    end)
    for _, h in ipairs(list) do
        local key, s = h.accessor:get_address(), hunters[h.index]
        if not s or s.key ~= key then
            s = {key = key, tries = 0, wait = 0}
            forget(s)
            hunters[h.index] = s
        end
        judge(h, s, dt, player, here, h.target or any, fought)
    end
end

local function guard(f, ...)
    local ok, err = pcall(f, ...)
    if not ok then once("Error, left alone: " .. tostring(err)) end
end

local reach = setup and AT_REACH and AT_SPEED and AT_MOVE and type_of(PARAM)
    and type_of("app.user_data.NpcStreakActionData") and true
if quest_count ~= #QUESTS or not (reach or AT_FAILED or rescue) then
    note("not found, nothing changed")
    return
end
if not reach then note("arrival distance is off") end
if not AT_FAILED then note("failed destination is off") end
if not rescue then note("moving is off") end
if reach then
    sdk.hook(setup, function(args)
        if active then guard(function() on_action(sdk.to_managed_object(args[4])) end) end
    end)
end
local last = os.clock()
re.on_pre_application_entry("UpdateBehavior", function()
    local now = os.clock()
    local dt = now - last
    if dt >= 0 and dt < 1 then return end
    last = now
    guard(function()
        local q = active_quest()
        if q ~= quest then
            quest, active, hunters, clock = q, q ~= nil, {}, 0
            if active then note("on: " .. q) else put_back() end
        end
        if active and (AT_FAILED or rescue) then every_second(math.min(math.max(dt, 0), 1.5)) end
    end)
end)
re.on_script_reset(function() guard(put_back) end)
note("ready")
