-- Offline lab: the quest counter lists quests by difficulty, highest star first.
--
-- The game sorts Optional Quests by "recommended and not cleared", then by cActiveQuestData._SortIndex, and keeps the
-- given order for equal values. _SortIndex comes from a table the beta does not have, so every quest gets the same
-- value and the list falls back to the inner mission number. This script fills _SortIndex right before the game's own
-- sort (GUI050000QuestListParts.sortQuestDataList): star (high to low), then quests of one monster together, then the
-- mission number. The star and the monster are read from the quest itself, so new quests need no change here.
--
-- The values are 0 or less on purpose: setSortFree turns only values above 0 around for the reversed order, so the
-- sort button keeps this order too.
--
-- The list itself is never touched: a quest that cannot be read goes to the end, and on an error the game sorts with
-- what it has. Works with or without OfflineLabQuestTab.lua (that row, CATEGORY 5, is sorted as Optional Quests).
-- Runs when a list is opened or the sort button is pressed. Nothing runs per frame.
local TAG = "[OfflineLabOrder] "
local FREE, TAB = 3, 5              -- GUI050000.CATEGORY
local CATEGORY = "<ViewCategory>k__BackingField"
local LIST = "<ViewQuestDataList>k__BackingField"
local QUEST = "<ActiveQuestData>k__BackingField"
local ARRAY_DATA = 0x20             -- first element of a managed array

local seen = {}
local function once(s)
    if not seen[s] then seen[s] = true log.info(TAG .. s) end
end
local function int(v) return type(v) == "number" and math.tointeger(v) or nil end
local function try(fn, ...)
    local ok, r = pcall(fn, ...)
    if ok then return r end
    once("skipped a value: " .. tostring(r))
end

local function star(quest) return int(quest:call("getQuestLv")) end
local function monster(quest)       -- the first target, nil for a quest without one
    local ids = quest:call("getTargetEmId")
    if not ids or ids:get_size() < 1 then return nil end
    return int(ids:get_element(0)) or int(ids:read_dword(ARRAY_DATA))
end

local function fill(parts)
    local category = parts:get_field(CATEGORY)
    if category ~= FREE and category ~= TAB then return end
    local list = parts:get_field(LIST)
    if not list then return end
    local t, rows = os.clock(), {}
    for i = 0, list:call("get_Count") - 1 do
        local view = list:call("get_Item", i)
        local quest = view and view:get_field(QUEST)
        if quest then
            rows[#rows + 1] = {quest = quest, at = i, star = try(star, quest) or -1, em = try(monster, quest),
                id = int(try(quest.get_field, quest, "_MissionId")) or math.maxinteger}
        end
    end
    -- The game's own order first, whatever order the last sort left: the place of a monster is that of its first quest.
    table.sort(rows, function(a, b)
        if a.id ~= b.id then return a.id < b.id end
        return a.at < b.at
    end)
    local first = {}
    for i, r in ipairs(rows) do
        local key = r.em and r.star .. ":" .. r.em
        r.own, r.group = i, key and first[key] or i
        if key and not first[key] then first[key] = i end
    end
    table.sort(rows, function(a, b)
        if a.star ~= b.star then return a.star > b.star end
        if a.group ~= b.group then return a.group < b.group end
        return a.own < b.own
    end)
    for i, r in ipairs(rows) do try(r.quest.set_field, r.quest, "_SortIndex", i - #rows) end
    local key = category .. ":" .. #rows
    if #rows > 0 and not seen[key] then
        seen[key] = true
        log.info(TAG .. string.format("row %d: %d quests, star %d to %d (%.2f ms)", category, #rows, rows[1].star,
            rows[#rows].star, (os.clock() - t) * 1000))
    end
end

local td = sdk.find_type_definition("app.GUI050000QuestListParts")
local sort = td and td:get_method("sortQuestDataList")
if sort then
    sdk.hook(sort, function(args)
        local ok, err = pcall(function() fill(sdk.to_managed_object(args[2])) end)
        if not ok then once("left as it was: " .. tostring(err)) end
    end, function(ret) return ret end)
    log.info(TAG .. "ready")
else
    log.info(TAG .. "no sortQuestDataList, nothing to do")
end
