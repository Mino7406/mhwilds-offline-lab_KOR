-- Offline lab: a separate "Wounded Hollow" (ST401) row in the quest counter, right under Optional Quests.
--
-- The counter draws its rows from GUI050000.CategoryDispDatas, one entry per CATEGORY, in that order. The beta
-- never shows CATEGORY 5 (DECLARATION_HISTORY): its entry is the default one with a view check that says no, and
-- it has no server call and no special branch. When the quests of FIRST-LAST and MORE are installed, entry 5 becomes a copy of the
-- Optional Quests entry (3) with its own name and icon. The game has no list for category 5, so it is given the
-- Optional Quests list cut down to those quests; they are taken out of Optional Quests only while the new
-- row is really there. On any error the row's work stops and the quests stay in Optional Quests.
--
-- Everything runs when the counter opens, a rank or row is chosen, or the list is sorted. Nothing runs per frame.
--
-- Test without the map: reframework/data/offline_lab_quests/quest_tab_test.json {"tab": [109015, 109011]}
-- puts installed quests in the row by number. Releases ship without this file.
local TAG = "[OfflineLabTab] "
local FREE, TAB, DEFAULT = 3, 5, 4  -- CATEGORY: the row to copy, our row, an entry the beta leaves at its default
local ICON = 14                     -- UVPatternNo; blank in the beta, uvs050000.uvs.8 of the kit points it at the ST401 emblem
local FIRST, LAST = 110000, 110013  -- the quests of this row; any other quest stays in Optional Quests
local MORE = {110017, 104008}       -- tempered Teostra, Proof of a Hero; 110014-110016 are on other maps
local FREEQUEST = 2                 -- MissionTypeList.TYPE, as GUI050000QuestListParts.getQuestViewDataList_Free
local PREV_QUEST = 1                -- PREV_QUEST_ACTION: the counter goes back to the quest list
-- RefEnvironment_0000_0005, 96c9fa8f-0ac2-4351-a636-363fef236722 (the beta has it in every language)
local NAME_LO, NAME_HI = 0x43510ac296c9fa8f, 0x226723ef3f3636a6
local LIST = "<ViewCategory>k__BackingField"

local broken, shown, said = false, false, nil
local mine = {}                     -- MissionIDList.ID -> true: the quests of this row

local function say(s)
    if s ~= said then said = s log.info(TAG .. s) end
end
local function try(what, fn, ...)
    if broken then return end
    local ok, r = pcall(fn, ...)
    if ok then return r end
    broken, shown = true, false
    log.info(TAG .. "stopped in " .. what .. ": " .. tostring(r))
end
local function method(t, n)
    local td = assert(sdk.find_type_definition(t), t)
    return assert(td:get_method(n), t .. "." .. n)
end
local function static(t, n)
    local td = assert(sdk.find_type_definition(t), t)
    return assert(td:get_field(n), t .. "." .. n)
end
local function num(arg) return sdk.to_int64(arg) & 0xffffffff end

local function add(number)
    local field = sdk.find_type_definition("app.MissionIDList.ID"):get_field(string.format("MISSION_%06d", number))
    if field then mine[field:get_data(nil)] = true end
    return field ~= nil
end

-- cActiveQuestData -> does it belong in the row?
local function is_tab(quest)
    return quest ~= nil and mine[quest:get_field("_MissionId")] == true
end

local function any_tab_quest()
    local mm = sdk.get_managed_singleton("app.MissionManager")
    if not mm then return false end
    local pattern = static("app.GUI050000", "CurrentQuestBoardCattegoryPattern"):get_data(nil)
    if pattern ~= 1 and pattern ~= 2 then
        pattern = static("app.GUI050000", "CurrentQuestBoardType"):get_data(nil)
    end
    local list = mm:call("getActiveQuestList(app.MissionTypeList.TYPE, app.QuestDef.RANK)",
        FREEQUEST, pattern == 2 and 3 or 1)
    if not list then return false end
    for i = 0, list:call("get_Count") - 1 do
        if is_tab(list:call("get_Item", i)) then return true end
    end
    return false
end

-- Entry 5 of the row table: ours, or back to the game's default.
local function set_row(rows, on)
    local row = assert(rows:get_element(on and FREE or DEFAULT), "no row")
    if on then
        assert(row:get_field("Category") == FREE, "row 3 is not Optional Quests")
        local name = row:get_field("Name")
        name:write_qword(0, NAME_LO)
        name:write_qword(8, NAME_HI)
        row:set_field("Name", name)
        row:set_field("UVPatternNo", ICON)
        row:set_field("Category", TAB)
    end
    rows[TAB] = row
    if on then
        local now = rows:get_element(TAB)
        local name = now:get_field("Name")
        assert(now:get_field("Category") == TAB and now:get_field("UVPatternNo") == ICON
            and name:read_qword(0) == NAME_LO and name:read_qword(8) == NAME_HI, "row 5 was not written")
        assert(rows:get_element(FREE):get_field("Category") == FREE, "row 3 changed")
    end
end

local function prepare(parts)
    shown = false
    local ui = parts:call("get_QuestCounterUI")
    local rows = ui and ui:call("get_CategoryDispDatas")
    if not rows or rows:get_size() <= TAB then return end
    local ours = rows:get_element(TAB):get_field("Category") == TAB
    local t = os.clock()
    local want = any_tab_quest()
    if want or ours then set_row(rows, want) end
    say(string.format("%s (%.2f ms)", want and "row on" or "row off", (os.clock() - t) * 1000))
end

-- After the game built the visible rows: is ours among them?
local function check(parts)
    local list = parts:get_field("_ActualViewCategory")
    if not list then return end
    local items = list:get_field("_items")
    for i = 0, list:get_field("_size") - 1 do
        if items:get_element(i):get_field("Category") == TAB then shown = true return end
    end
end

-- List<cGUIQuestViewData>: keep only the row's quests, or only the others.
local function filter(list, keep)
    if not list then return end
    local drop = {}
    for i = 0, list:call("get_Count") - 1 do
        local view = list:call("get_Item", i)
        if is_tab(view and view:get_field("<ActiveQuestData>k__BackingField")) ~= keep then drop[#drop + 1] = i end
    end
    for k = #drop, 1, -1 do list:call("RemoveAt", drop[k]) end
end

-- CounterProbe.lua does this for Optional Quests only: the list follows the chosen rank.
local function follow_rank(parts)
    local ui = parts:call("get_QuestCounterUI")
    local flow = ui and ui:call("get_QuestCounterFlowContext")
    if not flow then return end
    local choice = static("app.GUI050000", "CurrentQuestBoardCattegoryPattern"):get_data(nil)
    if (choice == 1 or choice == 2) and flow:get_field("ViewCategoryPattern") == choice
        and static("app.GUI050000", "CurrentQuestBoardType"):get_data(nil) ~= choice then
        ui:call("setQuestBoardType", choice)
    end
end

-- Back at the counter after a quest: the game picks the row from the mission type, which is Optional Quests.
local function back_to_row(ctx)
    if ctx:get_field("PrevQuestAction") == PREV_QUEST and ctx:get_field("QuestCategory") == FREE
        and is_tab(ctx:get_field("PrevQuestData")) then
        ctx:set_field("QuestCategory", TAB)
    end
end

local function install()
    local n = 0
    for number = FIRST, LAST do if add(number) then n = n + 1 end end
    for _, number in ipairs(MORE) do if add(number) then n = n + 1 end end
    assert(n > 0, "no quest numbers")
    local conf = json.load_file("offline_lab_quests/quest_tab_test.json")
    if type(conf) == "table" then
        n = 0
        for _, v in ipairs(type(conf.tab) == "table" and conf.tab or {}) do if add(v) then n = n + 1 end end
        ICON = math.tointeger(conf.icon) or ICON
        log.info(TAG .. "test file: " .. n .. " quests, icon " .. ICON)
    end

    local rows = method("app.GUI050000CategoryParts", "initActualViewCategoryList")
    local init = method("app.GUI050000QuestListParts", "initQuestDataInCategory")
    local list = method("app.GUI050000QuestListParts", "getQuestViewDataList")
    local sort = method("app.GUI050000QuestListParts", "sortQuestDataList")
    local setup = method("app.cGUI050000ViewFlow.cContext", "setup")
    local function hold(args) thread.get_hook_storage().this = sdk.to_managed_object(args[2]) end
    local function held() return thread.get_hook_storage().this end

    -- The list first: with only this hook the row could never appear, and Optional Quests stays whole.
    sdk.hook(list, function(args)
        local category = num(args[3])
        thread.get_hook_storage().category = category
        if category == TAB then args[3] = sdk.to_ptr(FREE) end
    end, function(ret)
        local category = thread.get_hook_storage().category
        if category == TAB or (category == FREE and shown) then
            try("list", function() filter(sdk.to_managed_object(ret), category == TAB) end)
        end
        return ret
    end)
    -- Sorted as Optional Quests: same order, same sort choice, same label.
    sdk.hook(sort, function(args)
        local store = thread.get_hook_storage()
        try("sort", function()
            local parts = sdk.to_managed_object(args[2])
            if parts:get_field(LIST) ~= TAB then return end
            store.parts = parts
            parts:set_field(LIST, FREE)
        end)
    end, function(ret)
        local parts = thread.get_hook_storage().parts
        if parts and not pcall(parts.set_field, parts, LIST, TAB) then
            pcall(parts.call, parts, "set_ViewCategory", TAB)
        end
        return ret
    end)
    sdk.hook(init, function(args)
        if num(args[3]) == TAB then try("rank", follow_rank, sdk.to_managed_object(args[2])) end
    end, function(ret) return ret end)
    sdk.hook(setup, hold, function(ret)
        try("return", back_to_row, held())
        return ret
    end)
    sdk.hook(rows, function(args)
        hold(args)
        try("rows", prepare, held())
    end, function(ret)
        try("check", check, held())
        return ret
    end)
    log.info(TAG .. "ready")
end
try("install", install)
