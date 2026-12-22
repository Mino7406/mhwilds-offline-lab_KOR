-- OfflineLabSizeSeed (15c, 2026-12-22). Gives the monster size roll a fresh seed on the kit's own missions;
-- beta missions, the size tables (retail) and every other random value are left alone.
--
-- Beta exe: EnemyManager.setupNetSyncRandomValue -> <setupNetSyncRandomValue>g__setupModelRandomSize|292_2
-- (static, (Int32 seed, ref DisplayClass)) seeds a cRandomHolder with the enemy's NetSyncRandomValue and rolls
-- the retail size table of the quest's difficulty rank. For a quest boss that seed is
-- EnemyManager._NetSyncRandomValueByQuest + UniqueIndex, and _NetSyncRandomValueByQuest is only set while it is
-- empty, so the same boss can get the same seed, and the same size, hunt after hunt. The pre-hook replaces
-- only that Int32 argument, only while the active mission is one listed in
-- reframework/data/offline_lab_quests/*.json. Force/restore sizes are checked before the roll and still win.
-- Log (re2_framework_log.txt, [SizeSeed]): the seed before and after, then each enemy's rolled size.
local TAG = "[SizeSeed] "
local MAX_SEED_LINES = 12              -- seed lines per quest (small monsters roll too)
local seen = {}
local function note(s) log.info(TAG .. s) end
local function once(s) if not seen[s] then seen[s] = true note(s) end end
local function try(f, ...) local ok, v = pcall(f, ...) if ok then return v end return nil end
local function field(o, k) if not o then return nil end return try(function() return o:get_field(k) end) end
local function call(o, m) if not o then return nil end return try(function() return o:call(m) end) end

math.randomseed(os.time(), math.floor(((os.clock and os.clock()) or 0) * 1000000))

local function load_missions()
    local out = {}
    local ids = sdk.find_type_definition("app.MissionIDList.ID")
    if not ids then once("no type app.MissionIDList.ID") return out end
    local files = fs.glob([[offline_lab_quests\\[a-z0-9_]+\.json]]) or {}
    for _, file in ipairs(files) do
        local ok, data = pcall(json.load_file, file)
        local list = ok and type(data) == "table" and data.missions
        if type(list) == "table" then
            for _, value in ipairs(list) do
                local n = math.tointeger(value)
                local f = n and ids:get_field(string.format("MISSION_%06d", n))
                if f then out[f:get_data(nil)] = n end
            end
        end
    end
    return out
end

local ours = load_missions()

local function active_mission()
    local mm = sdk.get_managed_singleton("app.MissionManager")
    if not mm then return nil end
    local id = call(field(mm, "_QuestDirector"), "getActiveMissionID")
    if id == nil or ours[id] == nil then id = call(mm, "get_AcceptedQuestID") end
    return id
end

-- one "quest" = hook calls less than 30 s apart; a new one resets the line budget and the size log
local clock = function() return os.time() end   -- wall seconds (os.clock is CPU time)
local quest = {num = nil, last = -1000, lines = 0, logged = {}, pending = false}

local target
local td = sdk.find_type_definition("app.EnemyManager")
for _, m in ipairs(td and td:get_methods() or {}) do
    if m:get_name():find("setupModelRandomSize", 1, true) then target = m end
end

if not target then
    note("setupModelRandomSize not found; size seed left as is")
else
    sdk.hook(target, function(args)
        local ok, err = pcall(function()
            local num = ours[active_mission()]
            if not num then return end
            local now = clock()
            if quest.num ~= num or now - quest.last > 30 then
                quest.num, quest.lines, quest.logged = num, 0, {}
            end
            quest.last, quest.pending = now, true
            local old = sdk.to_int64(args[2]) & 0xffffffff
            local new = math.random(1, 0x7fffffff)
            args[2] = sdk.to_ptr(new)
            quest.lines = quest.lines + 1
            if quest.lines <= MAX_SEED_LINES then
                note(string.format("mission %d seed %d -> %d", num, old, new))
            end
        end)
        if not ok then once("hook error " .. tostring(err)) end
    end)
    local n = 0
    for _ in pairs(ours) do n = n + 1 end
    note(string.format("ready, %d missions", n))
end

-- rolled sizes: after a seed change, each enemy's ModelRandomSize, once per slot and value. A pass over the list starts
-- every 0.5 s and reads STEP slots a frame: all ~340 in one frame took 2-4 ms of that frame (2026-12-22).
local STEP = 12
local frames, pos, found = 0, nil, 0   -- pos: next slot of the running pass, nil between passes
re.on_frame(function()
    frames = frames + 1
    if not pos then
        if not quest.pending or frames % 30 ~= 0 then return end
        pos, found = 0, 0
    end
    local ok, err = pcall(function()
        local mgr = sdk.get_managed_singleton("app.EnemyManager")
        local list = field(mgr, "_EnemyList")
        local arr = field(list, "_RawArray") or field(list, "_items") or field(list, "_Array")
        local size = arr and arr:get_size() or 0
        local stop = math.min(pos + STEP, size)
        for i = pos, stop - 1 do
            local em = call(call(arr:get_element(i), "get_Context"), "get_Em")
            local id, size = call(em, "get_EmID"), field(em, "ModelRandomSize")
            if id and size then
                found = found + 1
                local key = i .. ":" .. tostring(id) .. ":" .. tostring(size)
                if not quest.logged[key] then
                    quest.logged[key] = true
                    note(string.format("mission %s enemy[%d] em %s size=%s", tostring(quest.num), i, tostring(id), tostring(size)))
                end
            end
        end
        pos = stop < size and stop or nil
        if not pos and found > 0 and clock() - quest.last > 10 then quest.pending = false end
    end)
    if not ok then pos = nil once("frame error " .. tostring(err)) end
end)
