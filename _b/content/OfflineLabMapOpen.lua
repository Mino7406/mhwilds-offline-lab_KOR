-- Offline lab: the map of Wounded Hollow (ST401) and Rimechain Peak (ST402) is drawn from the first quest on.
--
-- The game draws an area of a map only when the hunter's save says the area has been visited (app.GUIUtilApp.MapUtil.isOpenArea, one bit
-- for each area in cMapStageParam._AreaRelease). So the screen for the starting point of the first quest there showed camp icons on
-- nothing. The beta opens its own maps when a hunter is created (MissionUtil.setupNewGameSaveDataForShowOBT). This script does the
-- same for the two maps that came with the kit, and only for a map whose quests are installed.
--
-- It sets the very bits the game sets when the hunter walks into the area (MapUtil.onOpenArea), only those that are still off. Nothing
-- else in the save is touched. The check runs once a second: the hunter can be changed or loaded again without a restart.
local TAG = "[OfflineLabMap] "
local PERIOD = 60 -- frames between checks
-- index: app.FieldDef.STAGE of the beta, the place in cMapParam._MapStageParams
-- areas: the numbers in the map's own model list (st401_mapstagemodeldata, st402_mapstagemodeldata); 50 is the camp
local MAPS = {
    {stage = "ST401", index = 9, areas = {1, 50}, packs = {arena_quests = true, teostra_tempered = true}},
    {stage = "ST402", index = 10, areas = {1, 2, 3, 4, 50}, packs = {jin_dahaad = true, omega = true, omega_custom = true}},
}

local seen = {}
local function note(s)
    if not seen[s] then seen[s] = true log.info(TAG .. s) end
end

local wanted, taken = {}, {}
for _, file in ipairs(fs.glob([[offline_lab_quests\\[a-z0-9_]+\.json]]) or {}) do
    local pack = file:match("([a-z0-9_]+)%.json$")
    for _, m in ipairs(MAPS) do
        if pack and m.packs[pack] and not taken[m] then
            taken[m] = true
            wanted[#wanted + 1] = m
        end
    end
end

local function ensure()
    local sdm = sdk.get_managed_singleton("app.SaveDataManager")
    local slot = sdm and sdm:get_field("_CurrentUserDataIndex")
    if type(slot) ~= "number" or slot < 0 then return end -- title screen: no hunter loaded
    local all = sdm:get_field("_UserSaveData")
    local users = all and all:get_field("_Data")
    local user = users and slot < users:get_size() and users:get_element(slot)
    if not user or user:get_field("Active") == 0 then return end
    local map = user:get_field("_Map")
    local stages = map and map:get_field("_MapStageParams")
    if not stages then return end
    for _, m in ipairs(wanted) do
        local one = m.index < stages:get_size() and stages:get_element(m.index)
        local bits = one and one:get_field("_AreaRelease")
        if bits then
            local opened = {}
            for _, area in ipairs(m.areas) do
                if not bits:call("isOn(System.Int32)", area - 1) then
                    bits:call("on(System.Int32)", area - 1)
                    opened[#opened + 1] = tostring(area) .. (bits:call("isOn(System.Int32)", area - 1) and "" or " failed")
                end
            end
            if #opened > 0 then log.info(TAG .. "opened " .. m.stage .. " " .. table.concat(opened, ",") .. " slot=" .. slot) end
        end
    end
end

if #wanted > 0 then
    local names = {}
    for _, m in ipairs(wanted) do names[#names + 1] = m.stage end
    note("ready " .. table.concat(names, ","))
    local frames = 0
    re.on_frame(function()
        frames = frames + 1
        if frames < PERIOD then return end
        frames = 0
        local ok, err = pcall(ensure)
        if not ok then note("error " .. tostring(err)) end
    end)
end
