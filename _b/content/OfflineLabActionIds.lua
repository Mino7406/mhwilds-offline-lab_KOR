-- Offline lab: action ID constants of ported monsters (Rathalos v28, shared).
--
-- The beta exe's compiled behaviour code reads app.EmXXXX_00Action.SetID static ACTION_ID
-- values, which index the beta's own ActionID rows. A ported monster ships the main-game
-- ActionID file, so each SetID value is moved to the main-game row of the same action.
-- Every pack ships reframework/data/offline_lab_actions/<em>.json (made by action_port.py):
--   {"type": "app.Em0160_00Action.SetID", "rows": 292, "map": [["NAME", beta_index, port_index], ...]}
-- The whole map is validated before anything is written (each value must still be the beta
-- value or already the port value) and rolled back if any write fails.
local TAG = "[OfflineLabAction] "

local function read(td, key)
    local field = assert(td:get_field(key), "missing " .. key)
    local t = field:get_type()
    assert(field:is_static() and t:get_full_name() == "ace.ACTION_ID"
        and t:is_value_type() and t:get_valuetype_size() == 8, "wrong type " .. key)
    local value = assert(field:get_data(nil), "uninitialized " .. key)
    assert(value:get_field("_Category") == 0, "wrong category " .. key)
    return value:get_field("_Index"), value
end

local function put(td, key, index)
    local _, value = read(td, key)
    value:set_field("_Index", index)
    sdk.set_native_field(nil, td, key, value)
    assert(read(td, key) == index, "readback failed " .. key)
end

local function apply(pack)
    local td = assert(sdk.find_type_definition(pack.type), "waiting for " .. pack.type)
    local pending = {}
    for _, row in ipairs(pack.map) do
        local key, old, new = row[1], row[2], row[3]
        local current = read(td, key)
        assert(current == old or current == new, key .. " unexpected index " .. tostring(current))
        if current == old then pending[#pending + 1] = row end
    end
    local started = 0
    local ok, err = pcall(function()
        for i, row in ipairs(pending) do
            started = i
            put(td, row[1], row[3])
        end
        for _, row in ipairs(pack.map) do
            assert(read(td, row[1]) == row[3], "verify failed " .. row[1])
        end
    end)
    if not ok then
        for i = started, 1, -1 do
            local restored, why = pcall(put, td, pending[i][1], pending[i][2])
            if not restored then log.error(TAG .. "rollback " .. tostring(why)) end
        end
        error(err)
    end
    return #pending
end

local packs = {}
for _, file in ipairs(fs.glob([[offline_lab_actions\\em[0-9]+\.json]]) or {}) do
    local ok, data = pcall(json.load_file, file)
    if ok and type(data) == "table" and type(data.type) == "string" and type(data.map) == "table" then
        packs[#packs + 1] = { file = file, type = data.type, map = data.map, ready = false, err = nil }
    else
        log.error(TAG .. "skipped " .. tostring(file))
    end
end

local function check(pack)
    local first = pack.map[1]
    local ok, res = pcall(function()
        if pack.ready then
            local td = sdk.find_type_definition(pack.type)
            if td and read(td, first[1]) == first[3] then return 0 end
        end
        return apply(pack)
    end)
    if ok then
        if not pack.ready or res > 0 then
            log.info(TAG .. pack.type .. " ready verified=" .. #pack.map .. " changed=" .. res)
        end
        pack.ready, pack.err = true, nil
    else
        pack.ready = false
        if tostring(res) ~= pack.err then
            pack.err = tostring(res)
            log.error(TAG .. pack.type .. " " .. pack.err)
        end
    end
end

local function ensure()
    for _, pack in ipairs(packs) do
        if #pack.map == 0 then
            -- Nothing to move (the beta rows already are the port rows, e.g. em0156-em0158): ready once.
            -- It used to index pack.map[1] (nil) on every recheck and log an error every 3 s (2026-12-22).
            if not pack.ready then
                log.info(TAG .. pack.type .. " ready verified=0 changed=0 (no rows to move)")
                pack.ready = true
            end
        else
            check(pack)
        end
    end
end

ensure()
-- Retry delayed class initialisation, and detect a later reset of static values.
local frame = 0
re.on_frame(function()
    frame = frame + 1
    local all = true
    for _, pack in ipairs(packs) do all = all and pack.ready end
    if frame % (all and 300 or 15) == 0 then ensure() end
end)
