-- OfflineLabCombatRange (2026-12-29). In the five ST402 quests em0161, em0162 and em0166, and in 104008 em0156, em0157,
-- em0158 and em0160, do not break off a fight only because every hunter is 100 m away. Every other quest and every
-- other enemy keeps the value it has, also these enemies in their other quests.
--
-- Beta exe: cEmAIStateCombat.onUpdate (0x1406b3f50) ends the fight at once and sends the enemy back to the centre
-- when cEmModuleCombat.isOutRangeAll (0x1406b4950) is true: every hunter it fights is _DamageHateDistanceLimit or
-- more away from the enemy itself. The full game has neither this test nor the field; there a fight ends by combat
-- area, return area, safe zone and lost sight, and those are the same here. The field is each enemy's own copy (100,
-- set in cEmModuleCombat.onInitialize) and only this test reads it, so a far limit removes the test for that one enemy.
-- The shared file emcommondata stays as it is.
--
-- One write per enemy start (EnemyCharacter.doStartEnd), nothing per frame. If the value is not the known 100,
-- nothing is written and one line is logged.
local TAG = "[CombatRange] "
local FILE, FAR = 100.0, 1000000.0
local PAIRS = {                                                        -- quests, and the enemies changed in them
    {{"MISSION_107001", "MISSION_107002", "MISSION_630007", "MISSION_110018", "MISSION_110019"},
        {"EM0161_00_0", "EM0162_00_0", "EM0166_00_0"}},
    {{"MISSION_104008"}, {"EM0156_00_0", "EM0157_00_0", "EM0158_00_0", "EM0160_00_0"}},
}
local seen = {}
local function note(s) log.info(TAG .. s) end
local function once(s) if not seen[s] then seen[s] = true note(s) end end
local function need(v, what) if not v then error(what, 0) end return v end
local function bits(f) return (string.unpack("<I4", string.pack("<f", f))) end

local function field(type_name, field_name)
    local td = sdk.find_type_definition(type_name)
    return td and td:get_field(field_name)
end

-- number of one enum name in this game
local function value(type_name, name)
    local f = field(type_name, name)
    return f and f:get_data(nil)
end

local quests, enemies, complete = {}, {}, true                         -- quest -> group, enemy -> {group, name}
for group, pair in ipairs(PAIRS) do
    for _, name in ipairs(pair[1]) do
        local v = value("app.MissionIDList.ID", name)
        if v then quests[v] = group else complete = false end
    end
    for _, name in ipairs(pair[2]) do
        local v = value("app.EnemyDef.ID", name)
        if v then enemies[v] = {group, name} else complete = false end
    end
end
local limit = field("app.cEmModuleCombat", "_DamageHateDistanceLimit")
local LIMIT = limit and limit:get_offset_from_base()
local td = sdk.find_type_definition("app.EnemyCharacter")
local target = td and td:get_method("doStartEnd")

-- the active quest is asked first; the accepted one covers an enemy that starts before the quest is active
local function quest_group()
    local mm = sdk.get_managed_singleton("app.MissionManager")
    if not mm then return nil end
    local qd = mm:get_field("_QuestDirector")
    local id = qd and qd:call("getActiveMissionID")
    if id ~= nil and id ~= -1 then return quests[id] end                -- -1 when there is no quest
    local v = mm:call("get_AcceptedQuestID")
    return v ~= nil and quests[v] or nil
end

local function on_start(em, name)
    local combat = need(em:get_field("Combat"), "no combat module")
    local cur = combat:read_dword(LIMIT) & 0xffffffff
    if cur == bits(FAR) then return end
    need(cur == bits(FILE), string.format("limit is 0x%x", cur))
    combat:write_dword(LIMIT, bits(FAR))
    once("limit removed for " .. name)
end

if not (target and LIMIT and complete) then
    note("not found, nothing changed")
else
    sdk.hook(target, function(args)
        local ok, err = pcall(function()
            local ch = sdk.to_managed_object(args[2])
            local holder = ch and ch:get_field("_Context")
            local em = holder and holder:get_field("_Em")
            local enemy = em and enemies[em:call("get_EmID")]
            if enemy and quest_group() == enemy[1] then on_start(em, enemy[2]) end
        end)
        if not ok then once("left alone: " .. tostring(err)) end
    end)
    note("ready")
end
