-- Offline lab: show ported main-game quests at the quest counter.
--
-- The counter lists a quest only if the current hunter's save has its "quest active" bit:
--   MissionManager.getActiveQuestList -> cSaveDataHelper_MissionParam.checkQuestActiveFlag(id, -1)
-- The main game sets that bit through story or HR unlocks, which never run for ported missions.
-- This script sets it with the game's own setter (MissionManager.setQuestActiveFlag, which is
-- what story scripts call), and only when it is still off, because each call raises the
-- "quest opened" event again.
--
-- Every installed pack ships reframework/data/offline_lab_quests/<pack>.json:
--   {"missions": [109015]}
-- so new monsters need no change here. Removing a pack removes its file.
local TAG = "[OfflineLabQuest] "
local PERIOD = 60 -- frames between checks

local seen = {}
local function note(s)
    if not seen[s] then seen[s] = true log.info(TAG .. s) end
end

local function load_missions()
    local out, dup = {}, {}
    local ids = sdk.find_type_definition("app.MissionIDList.ID")
    if not ids then note("no type app.MissionIDList.ID") return out end
    local files = fs.glob([[offline_lab_quests\\[a-z0-9_]+\.json]]) or {}
    table.sort(files)
    for _, file in ipairs(files) do
        local ok, data = pcall(json.load_file, file)
        local list = ok and type(data) == "table" and data.missions
        if type(list) ~= "table" then
            note("skipped " .. tostring(file))
        else
            for _, value in ipairs(list) do
                local n = math.tointeger(value)
                if n and n >= 100000 and n <= 999999 and not dup[n] then
                    dup[n] = true
                    local field = ids:get_field(string.format("MISSION_%06d", n))
                    if field then
                        out[#out + 1] = { num = n, id = field:get_data(nil) }
                    else
                        note("unknown mission " .. n)
                    end
                end
            end
        end
    end
    return out
end

local missions = load_missions()
local names = {}
for _, m in ipairs(missions) do names[#names + 1] = tostring(m.num) end
note("ready missions=" .. (#names > 0 and table.concat(names, ",") or "none"))

local CHECK = "checkQuestActiveFlag(app.MissionIDList.ID, System.Int32)"
local SET = "setQuestActiveFlag(app.MissionIDList.ID)"

local function ensure()
    local sdm = sdk.get_managed_singleton("app.SaveDataManager")
    local mm = sdk.get_managed_singleton("app.MissionManager")
    if not sdm or not mm then return end
    -- No hunter loaded yet (title screen): the game's own setter would do nothing either.
    local slot = sdm:get_field("_CurrentUserDataIndex")
    if type(slot) ~= "number" or slot < 0 then return end
    local helper = sdm:get_field("_Helper")
    local param = helper and helper:get_field("_MissionParam")
    if not param then return end
    for _, m in ipairs(missions) do
        if not param:call(CHECK, m.id, -1) then
            mm:call(SET, m.id)
            local now = param:call(CHECK, m.id, -1)
            log.info(TAG .. string.format("opened %d slot=%d %s", m.num, slot, now and "ok" or "failed"))
        end
    end
end

if #missions > 0 then
    local frames = 0
    re.on_frame(function()
        frames = frames + 1
        if frames < PERIOD then return end
        frames = 0
        local ok, err = pcall(ensure)
        if not ok then note("error " .. tostring(err)) end
    end)
end
