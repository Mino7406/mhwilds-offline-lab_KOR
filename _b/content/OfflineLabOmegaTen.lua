-- OfflineLabOmegaTen (2026-12-27). Shorter gaps between some em0166 attacks, only in the custom quest 107001.
--
-- The behaviour table waits on named timers. Their lengths are _DefaultValue in em0166_00_btablevariable, a file the
-- other omega quests (107002, 630007) read too, so the file stays as it is and the value is changed in memory.
-- Beta exe: cSetTimerValue.onExecute (0x140e22b30) -> cVariableStorage.setValueTimer (0x140e22c10) copies
-- _DefaultValue into the enemy's own timer each time the timer is started, so a change counts from the next start.
--
-- Work is done once per em0166 start (EnemyCharacter.doStartEnd), never per frame. In 107001 the values below are set
-- to the short ones; when an em0166 starts in any other quest they are set back. All are checked first: if one is
-- missing or is neither of its two known values, nothing is written and one line is logged.
local TAG = "[OmegaTen] "
local QUEST = "MISSION_107001"
local TIMERS = {                       -- InstanceGUID as four dwords, seconds in the file, seconds in 107001
    {"rush", {0x14476800, 0x4aa588a7, 0xb197a99b, 0x9c26e4d0}, 40, 20},
    {"rush combo", {0x4dbd7b56, 0x4ca97ce6, 0x52200898, 0x1566df0e}, 15, 5},
    {"jet landing", {0xc32d1b8c, 0x431f2c6a, 0x00a29d80, 0xb49fc925}, 40, 30},
    {"flame", {0xb861d6e2, 0x4292bbeb, 0xfa7533ac, 0x95e8d456}, 60, 25},
    {"flame combo", {0x4fb2fb6a, 0x4d4d8f0a, 0x3b0853b4, 0x2d8d9b23}, 60, 25},
    {"laser cannon", {0x1602ffa1, 0x49e90a50, 0x3bbd1591, 0xf27beb30}, 60, 35},
    {"long chain", {0x8df72185, 0x4366527a, 0xa785af9d, 0x18453f23}, 90, 70},
    {"rocket punch", {0x26b420f8, 0x46dac3d0, 0x50ed82a8, 0x5633e74f}, 90, 50},
    {"spin laser", {0xd19ea3e9, 0x44a18375, 0x31a0b293, 0xb67a6e30}, 90, 50},
    {"spin laser, hostile", {0xda59186a, 0x455115bf, 0xe62d56ba, 0xa2d6ac15}, 120, 60},
    {"blaster 1", {0x5d7d2401, 0x4bfe7fb0, 0x21bf1b9b, 0x091b629e}, 30, 12},
    {"blaster 2", {0x9de811dc, 0x408b41b0, 0x9da7dfaa, 0x481b9f15}, 25, 12},
    {"blaster 3", {0x65635ebb, 0x4c16d2ba, 0xb7b7fb9a, 0x7c78af3e}, 20, 12},
    {"blaster 4", {0x42f6bee9, 0x437cf10c, 0xf4cbc6bf, 0xefbc49bd}, 15, 12},
}
local seen = {}
local function note(s) log.info(TAG .. s) end
local function once(s) if not seen[s] then seen[s] = true note(s) end end
local function need(v, what) if not v then error(what, 0) end return v end
local function bits(f) return (string.unpack("<I4", string.pack("<f", f))) end

local function enum(type_name, field_name)
    local td = sdk.find_type_definition(type_name)
    local f = td and td:get_field(field_name)
    return f and f:get_data(nil)
end

local info_td = sdk.find_type_definition("ace.btable.user_data.BTableVariable.TimerValueInfo")
local base_td = sdk.find_type_definition("ace.btable.user_data.BTableVariable.VariableInfoBase")
local value_f = info_td and info_td:get_field("_DefaultValue")
local guid_f = base_td and base_td:get_field("InstanceGUID")
local VALUE = value_f and value_f:get_offset_from_base()
local GUID = guid_f and guid_f:get_offset_from_base()

local quest = enum("app.MissionIDList.ID", QUEST)
local function in_quest()
    local mm = sdk.get_managed_singleton("app.MissionManager")
    local qd = mm and mm:get_field("_QuestDirector")
    return qd ~= nil and qd:call("getActiveMissionID") == quest      -- -1 when there is no quest
end

local function same(info, guid)
    for i = 1, 4 do
        if (info:read_dword(GUID + 4 * (i - 1)) & 0xffffffff) ~= guid[i] then return false end
    end
    return true
end

-- every timer of the enemy's variable files, found by guid: index in TIMERS -> info object
local function find(ch)
    local param = need(ch:call("get_ParamHolder"), "no ParamHolder")
    local list = need(param:call("get_BTableVariableList"), "no variable list"):get_field("_VariableList")
    need(list, "variable list is empty")
    local found = {}
    for i = 0, list:get_size() - 1 do
        local item = list:get_element(i)
        local file = item and item:get_field("_Variable")
        local infos = file and file:get_field("TimerValueInfoList")
        if infos then
            for k = 0, infos:call("get_Count") - 1 do
                local info = infos:call("get_Item", k)
                for t, timer in ipairs(TIMERS) do
                    if same(info, timer[2]) then
                        need(not found[t], timer[1] .. " is there twice")
                        found[t] = info
                    end
                end
            end
        end
    end
    return found
end

local function on_start(ch)
    local short = in_quest()
    local found = find(ch)
    local writes = {}
    for t, timer in ipairs(TIMERS) do
        local info = need(found[t], timer[1] .. " not found")
        local cur = info:read_dword(VALUE) & 0xffffffff
        local file, fast = bits(timer[3]), bits(timer[4])
        need(cur == file or cur == fast, string.format("%s is 0x%x", timer[1], cur))
        local new = short and fast or file
        if cur ~= new then writes[#writes + 1] = {info, new} end
    end
    for _, w in ipairs(writes) do w[1]:write_dword(VALUE, w[2]) end
    if short or #writes > 0 then note((short and QUEST or "other quest") .. ": timers=" .. #writes) end
end

local em0166 = enum("app.EnemyDef.ID", "EM0166_00_0")
local td = sdk.find_type_definition("app.EnemyCharacter")
local target = td and td:get_method("doStartEnd")
if not (target and em0166 and quest and VALUE and GUID) then
    note("not found, nothing changed")
else
    sdk.hook(target, function(args)
        local ok, err = pcall(function()
            local ch = sdk.to_managed_object(args[2])
            local holder = ch and ch:get_field("_Context")
            local em = holder and holder:get_field("_Em")
            if em and em:call("get_EmID") == em0166 then on_start(ch) end
        end)
        if not ok then once("left alone: " .. tostring(err)) end
    end)
    note("ready")
end
