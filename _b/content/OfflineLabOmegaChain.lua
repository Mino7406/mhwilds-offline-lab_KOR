-- OfflineLabOmegaChain (2026-12-27). More repeats of one attack inside an em0166 chain, only in the custom quest 107001.
--
-- A chain is one compiled function per behaviour table (app.Em0166_00_BTable_CommonAttack_Export.table_<guid>). It is
-- called when the enemy needs its next attack, reads its row from cOperatorWork + 0xa8, requests the attack of that row
-- and stores the next row. When it comes back for the last of a run of equal attacks, the row is set to the one before,
-- so the table itself asks for the middle attack once more and then returns to the last one. Nothing else is changed:
--   8a1f206f  rows 0,2,3 = cUpperLaser x3; rows 7,8,9 = cRushAttackTriple, Two, Three
--   73e76f2c  rows 0,1,3 = cUpperLaser x3 (row 3 is reached only when there are three)
--   1155501f  rows 0,1,2 = cRushAttackTriple, Two, Three
--   12d16e48  row 0 = cBlaster (the table starts its timers, the caller is the one that waits on them), row 5 = end
--   994ef5b9, 0151c9c5  row 0 = two flames (cFlameThrowerDouble, cFlameThrowerCrossDouble) or three (another table,
--             row 3), row 5 = end. Two flames are done twice, so a run has three or four
-- Equal neighbours are the game's own: row 0 -> 2 of 8a1f206f is this laser twice, and rush Two and Three start with the
-- same motion set.
--
-- The quest is looked up once, when a chain starts; in any other quest the hook returns at its first test. The number
-- of repeats is capped per chain. If the attack that just ended is not the repeated one (flinch, trap, story table) or
-- a rampage start/end is waiting, the count is dropped and the rest of the chain is the game's own. A chain that starts
-- within GAPS seconds of the last laser (or blaster) of a lengthened run adds none, so two runs never join into ten.
-- After LONG seconds without the blaster, and for the first one of a fight, its run is one longer (three).
-- Counts and clocks are cleared when an em0166 starts (new quest, retry).
local TAG = "[OmegaChain] "
local QUEST = "MISSION_107001"
local EXPORT = "app.Em0166_00_BTable_CommonAttack_Export"
local ACTION = "app.Em0166_00Action."
local LASER, RUSH, BLASTER = ACTION .. "cUpperLaser", ACTION .. "cRushAttackTripleTwo", ACTION .. "cBlaster"
local FLAME, FLAME_CROSS = ACTION .. "cFlameThrowerDouble", ACTION .. "cFlameThrowerCrossDouble"
local GAPS = {[LASER] = 20, [BLASTER] = 25}
local LONG = {[BLASTER] = 60}
-- [row of the last attack] = {row to go back to, attack that must have just ended, extra times, extra times in rampage}
local CHAINS = {
    ["table_8a1f206f_c8c8_4fa6_bbf2_cf5ecbe7220b"] = {[3] = {2, LASER, 1, 2}, [9] = {8, RUSH, 1, 1}},
    ["table_73e76f2c_1a4b_48c0_8527_f2d677ba7029"] = {[3] = {1, LASER, 1, 2}},
    ["table_1155501f_7fd5_468b_bd93_0c4d6ef28f5a"] = {[2] = {1, RUSH, 1, 1}},
    ["table_12d16e48_75c3_47b1_8f77_ae43dfadc529"] = {[5] = {0, BLASTER, 1, 1}},
    ["table_994ef5b9_8c16_4c0b_9e93_a656f02931a4"] = {[5] = {0, FLAME, 1, 1}},
    ["table_0151c9c5_f9ba_45f8_b99e_78bca51c936b"] = {[5] = {0, FLAME_CROSS, 1, 1}},
}
local seen = {}
local function note(s) log.info(TAG .. s) end
local function once(key, s) if not seen[key] then seen[key] = true note(s) end end
local function need(v, what) if v == nil then error(what, 0) end return v end

local function offset(type_name, field_name)
    local td = sdk.find_type_definition(type_name)
    local f = td and td:get_field(field_name)
    return f and f:get_offset_from_base()
end
local function enum(type_name, field_name)
    local td = sdk.find_type_definition(type_name)
    local f = td and td:get_field(field_name)
    return f and f:get_data(nil)
end

local OP = "ace.btable.cOperatorWork"
local pos = offset(OP, "_CurrentPosition")
local row_in = offset("ace.btable.BTableDef.POSITION", "RowIndex")       -- counted from a boxed object: header 0x10
local JUMP = offset(OP, "<IsExportTableJump>k__BackingField")            -- set: the table starts at row 0
local ROW = pos and row_in and pos + row_in - 0x10
local quest = enum("app.MissionIDList.ID", QUEST)

local function in_quest()
    local mm = sdk.get_managed_singleton("app.MissionManager")
    local qd = mm and mm:get_field("_QuestDirector")
    return qd ~= nil and qd:call("getActiveMissionID") == quest           -- -1 when there is no quest
end

-- the attack that just ended: the table is read while it is still the current action
local function last_action(work)
    local ch = need(work:call("get_Character"), "no character")
    local ctrl = need(need(ch:call("get_ActionController"), "no controllers"):get_element(0), "no controller")
    need(ctrl:get_field("_ActionList"), "no action list")
    local act = ctrl:call("get_CurrentAction")
    return act and act:get_type_definition():get_full_name()
end

-- extra times allowed now, or nil when the chain must go on as it is
local function allowed(work, rule)
    if last_action(work) ~= rule[2] then return nil end
    local ex = need(need(work:call("get_Extend"), "no extend holder"):get_field("<Base>k__BackingField"), "no extend")
    if ex:call("get_IsRequestRampageStart") or ex:call("get_IsRequestRampageEnd") then return nil end
    return ex:call("get_IsRampageMode") and rule[4] or rule[3]
end

local counts = {}                   -- table name -> {[row] = extra times so far}; nil: this chain is left to the game
local ended_at = {}                 -- attack in GAPS -> os.clock() of the latest one of a lengthened run

local function begin(name)
    counts[name] = nil
    if not in_quest() then ended_at = {} return end
    local near, late = {}, {}
    for attack, gap in pairs(GAPS) do near[attack] = ended_at[attack] ~= nil and os.clock() - ended_at[attack] < gap end
    for attack, gap in pairs(LONG) do late[attack] = ended_at[attack] == nil or os.clock() - ended_at[attack] >= gap end
    counts[name] = {near = near, late = late}
end

local function hook(name, method, rules)
    sdk.hook(method, function(args)
        local ok, err = pcall(function()
            local op = sdk.to_managed_object(args[4])
            if op:read_byte(JUMP) ~= 0 then begin(name) return end
            local count = counts[name]
            if not count then return end
            local row = op:read_dword(ROW)
            local rule = rules[row]
            if not rule or count.near[rule[2]] then return end
            local n, max = count[row] or 0, allowed(sdk.to_managed_object(args[3]), rule)
            if not max then counts[name] = nil return end
            if count.late[rule[2]] then max = max + 1 end
            local more = n < max
            if more then
                count[row] = n + 1
                op:write_dword(ROW, rule[1])
                once(rule[2], QUEST .. ": repeated " .. rule[2]:sub(#ACTION + 1))
            end
            if GAPS[rule[2]] and (more or n > 0) then ended_at[rule[2]] = os.clock() end
        end)
        if not ok then counts[name] = nil once("error", "left alone: " .. tostring(err)) end
    end)
end

local td = sdk.find_type_definition(EXPORT)
local found, total = {}, 0
for name in pairs(CHAINS) do
    total = total + 1
    local m = td and td:get_method(name)
    if m then found[#found + 1] = {name, m, CHAINS[name]} end
end
local em0166 = enum("app.EnemyDef.ID", "EM0166_00_0")
local ch_td = sdk.find_type_definition("app.EnemyCharacter")
local start = ch_td and ch_td:get_method("doStartEnd")
if #found ~= total or not (quest and ROW and JUMP and em0166 and start) then
    note("not found, nothing changed")
else
    for _, f in ipairs(found) do hook(f[1], f[2], f[3]) end
    sdk.hook(start, function(args)
        local ok, err = pcall(function()
            local ch = sdk.to_managed_object(args[2])
            local holder = ch and ch:get_field("_Context")
            local em = holder and holder:get_field("_Em")
            if em and em:call("get_EmID") == em0166 then counts, ended_at = {}, {} end
        end)
        if not ok then counts, ended_at = {}, {} once("error", "left alone: " .. tostring(err)) end
    end)
    note("ready")
end
