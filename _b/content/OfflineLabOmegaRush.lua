-- OfflineLabOmegaRush (2026-12-27). em0166 uses its late attack tables from the first second, only in 107001.
--
-- The attack tables pick a set by asking a few questions. Here some answers are changed; no game value is written, so
-- moving to the next area (92, 57, 35 % health), the rampage itself, the summons and the big attack (47 %, real phase 3)
-- keep their own time.
--   cCheckBattlePhase      phases 1 and 2 (numbers 0 and 1) are answered as phase 3 (number 2), the hardest set
--   cIsSpAtkAllEnd         "is the big attack over?" is yes while it has not been asked for yet. In the two flame tables
--                          this question picks three flames (yes) or two (no); one is drawn each time the table starts.
--                          Two are done twice by OfflineLabOmegaChain, so a run has three or four
--   cIsRampageMode         one answer per decision of the top table. The normal set has the blaster (the max health
--                          debuff) and the twin spin laser, the rampage set the long chain, the missile storm and the
--                          rampage stamp. The rampage set is used for one decision, FIRST seconds after the first one or
--                          later, GAP seconds after the last rampage set (GAP_RAGE in a real rampage), and only once the
--                          blaster has come in between (or after LATE seconds). All other decisions use the normal set
--   cCheckRampageModeNum   every other rampage set is answered as the third rampage, which opens with the long chain
--
-- The area move table asks for the phase too, to pick its route action. While it runs nothing is changed.
-- The quest is looked up at the first question after an em0166 starts; in any other quest every hook returns at once.
-- The questions are asked only when the enemy picks its next attack. If anything cannot be read, every answer is the
-- game's own until the next em0166 starts, and one line is logged.
local TAG = "[OmegaRush] "
local QUEST = "MISSION_107001"
local COMMAND = "app.btable.Em0166_00BTableCommand."
local COMBAT = "app.Em0166_00_BTable_Combat_Export"
local ATTACK = "app.Em0166_00_BTable_CommonAttack_Export"
local AS_PHASE = 2                                                          -- PHASE_3
local FIRST, GAP, GAP_RAGE, LATE = 30, 25, 10, 90                           -- seconds
local seen = {}
local function note(s) log.info(TAG .. s) end
local function once(s) if not seen[s] then seen[s] = true note(s) end end
local function need(v, what) if v == nil then error(what, 0) end return v end

local function field(type_name, field_name)
    local td = sdk.find_type_definition(type_name)
    return td and td:get_field(field_name)
end
local function offset(type_name, field_name)
    local f = field(type_name, field_name)
    return f and f:get_offset_from_base()
end
local function enum(type_name, field_name)
    local f = field(type_name, field_name)
    return f and f:get_data(nil)
end
local function method(type_name, method_name)
    local td = sdk.find_type_definition(type_name)
    return td and td:get_method(method_name)
end

local PHASE = offset("app.cEm0166_00Extend", "_CurrentPhase")
local STATE = offset("app.cEm0166_00Extend", "_SpAtkState")
local JUMP = offset("ace.btable.cOperatorWork", "<IsExportTableJump>k__BackingField")      -- set: the table starts
local VALUE = 0x10                          -- cEditFieldEnum's value, as cCheckBattlePhase.onExecute (0x149d8e930) reads it
local quest = enum("app.MissionIDList.ID", QUEST)
local em0166 = enum("app.EnemyDef.ID", "EM0166_00_0")

local function in_quest()
    local mm = sdk.get_managed_singleton("app.MissionManager")
    local qd = mm and mm:get_field("_QuestDirector")
    return qd ~= nil and qd:call("getActiveMissionID") == quest           -- -1 when there is no quest
end

local on, moving, flame, two                -- on: nil until looked up; moving, flame: that table is running
local first, last, shot, rage_set, long     -- see pick_set
local function reset(value)
    on, moving, flame, two = value, false, false, false
    first, last, shot, rage_set, long = nil, nil, false, false, false
end
reset(nil)

-- runs f only in the quest; after an error the whole fight is the game's own, one line is logged
local function guard(f, ...)
    if on == false then return nil end
    local ok, res = pcall(function(...)
        if on == nil then
            on = in_quest()
            if on then once(QUEST .. ": late attacks from the start") end
        end
        if on then return f(...) end
    end, ...)
    if ok then return res end
    on = false                                                            -- all answers are the game's until the next start
    once("left alone: " .. tostring(res))
    return nil
end

local function extend(work)
    return need(need(work:call("get_Extend"), "no extend holder"):get_field("<Base>k__BackingField"), "no extend")
end

-- questions: decide() returns true, false or nil (the game's own answer)
local function hook_question(m, decide)
    local answer = nil
    sdk.hook(m, function(args)
        answer = nil
        if not moving then answer = guard(decide, args) end
    end, function(retval)
        local a = answer
        answer = nil
        if a == nil then return retval end
        return sdk.to_ptr(a and 1 or 0)
    end)
end

local function phase_answer(args)
    if extend(sdk.to_managed_object(args[3])):read_dword(PHASE) >= AS_PHASE then return nil end
    local asked = need(sdk.to_managed_object(args[4]):get_field("_EditArg"), "no phase to compare")
    return asked:read_dword(VALUE) == AS_PHASE
end

local function over_answer(args)
    if flame then return not two end
    if extend(sdk.to_managed_object(args[3])):read_dword(STATE) ~= 0 then return nil end   -- asked for, running, over
    return true
end

local function rage_answer()
    if first == nil then return nil end                                   -- no decision of the top table yet
    return rage_set
end

local function rage_num_answer()
    if rage_set and long then return true end
    return nil
end

-- tables: started(args) runs when the table starts at its first row
local function hook_table(m, started, before, after)
    sdk.hook(m, function(args)
        if before then before() end
        guard(function()
            if sdk.to_managed_object(args[4]):read_byte(JUMP) ~= 0 then started(args) end
        end)
    end, function(retval)
        if after then after() end
        return retval
    end)
end

local function pick_set(args)
    local now = os.clock()
    if first == nil then first, last = now, now end
    if rage_set then last, shot = now, false end                          -- the decision that just ended
    local raging = extend(sdk.to_managed_object(args[3])):call("get_IsRampageMode")
    local wait = now - last
    rage_set = now - first >= FIRST and wait >= (raging and GAP_RAGE or GAP) and (shot or wait >= LATE)
    if rage_set then
        long = not long
        once(QUEST .. ": rampage set mixed in")
    end
end

local QUESTIONS = {
    {method(COMMAND .. "cCheckBattlePhase", "onExecute"), phase_answer},
    {method(COMMAND .. "cIsSpAtkAllEnd", "onExecute"), over_answer},
    {method(COMMAND .. "cIsRampageMode", "onExecute"), rage_answer},
    {method(COMMAND .. "cCheckRampageModeNum", "onExecute"), rage_num_answer},
}
local top = method(COMBAT, "table_c4e15fec_1605_4917_84b5_f60f9818ddd2")
local blaster = method(ATTACK, "table_12d16e48_75c3_47b1_8f77_ae43dfadc529")
local flame_a = method(ATTACK, "table_994ef5b9_8c16_4c0b_9e93_a656f02931a4")
local flame_b = method(ATTACK, "table_0151c9c5_f9ba_45f8_b99e_78bca51c936b")
local move = method("app.Em0166_00_BTable_AreaMove_Export", "table_dd7351e4_4f87_41f3_85bf_41cd94160428")
local start = method("app.EnemyCharacter", "doStartEnd")
local questions = 0
for i = 1, 4 do if QUESTIONS[i][1] then questions = questions + 1 end end
if not (questions == 4 and top and blaster and flame_a and flame_b and move and start and PHASE and STATE and JUMP
        and quest and em0166) then
    note("not found, nothing changed")
else
    sdk.hook(move, function() moving = true end, function(retval) moving = false return retval end)
    for i = 1, 4 do hook_question(QUESTIONS[i][1], QUESTIONS[i][2]) end
    hook_table(top, pick_set)
    hook_table(blaster, function() shot = true end)
    for _, m in ipairs({flame_a, flame_b}) do
        hook_table(m, function() two = math.random(2) == 1 end, function() flame = true end, function() flame = false end)
    end
    sdk.hook(start, function(args)
        local ok, err = pcall(function()
            local ch = sdk.to_managed_object(args[2])
            local holder = ch and ch:get_field("_Context")
            local em = holder and holder:get_field("_Em")
            if em and em:call("get_EmID") == em0166 then reset(nil) end
        end)
        if not ok then reset(false) once("left alone: " .. tostring(err)) end
    end)
    note("ready")
end
