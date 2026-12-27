-- OfflineLabCloneRetail (1.3.0, 2026-12-27). In the three omega quests (107001, 107002, 630007) the summoned em0070 clone
-- gets its retail values; in every other quest (110014 too) the values stay what the files say.
--
-- Files are not touched. Work is done once per em0070 start (EnemyCharacter.doStartEnd), never per frame.
-- Shared data (scar reactions, web shot, attack data) is set to retail in the three quests and set back when an
-- em0070 starts in any other quest. The poison numbers belong to one enemy instance, so they need no set-back.
-- Each part is checked first: if any value is not one of the two known ones, that part is left alone and logged.
--
-- Beta exe: EmParamActionDictionary.setup builds the scar table once and checkActionID reads it per scar;
-- mcShellMoveParabola.onSetup reads the shot values per shot; AttackParamEm.createRuntimeAttackParam reads the
-- attack values per attack; cEnemyBadConditionPoison.setupPoisonPriset copies the preset when the enemy is made.
--
-- Motion cuts: the beta file ends six clone motions early (96 -> 28 frames and so on), retail plays them out.
-- cMotionTrimming.doNewTrackFound runs once when a motion that has a cut starts. It installs the cut: the early end
-- test and the start frame. Skipping it leaves the state the game itself has for a cut that does not apply (track
-- index -1): doMotionTransitionSetuped asks to switch the controller off, mcMotionTrackManager.update skips it, and
-- the motion ends at its own last frame (cCharacterMotionSupporter.isMotionEnd). None of the six is a loop.
local TAG = "[CloneRetail] "
local OMEGA = {"MISSION_107001", "MISSION_107002", "MISSION_630007"}
local MR_ONLY = 28136                  -- EnemyDef.ACTION_DICTIONARY_CONDITION_Fixed, true only at quest rank 3
local seen = {}
local function note(s) log.info(TAG .. s) end
local function once(s) if not seen[s] then seen[s] = true note(s) end end
local function need(v, what) if not v then error(what, 0) end return v end

local function enum(type_name, field_name)
    local td = sdk.find_type_definition(type_name)
    local f = td and td:get_field(field_name)
    return f and f:get_data(nil)
end

-- raw access: offsets come from the type definition, so nothing depends on how lua numbers are boxed
local offsets = {}
local function offset(obj, name)
    local td = obj:get_type_definition()
    local key = td:get_full_name() .. ":" .. name
    if not offsets[key] then
        local t = td
        while t do
            local f = t:get_field(name)
            if f then offsets[key] = f:get_offset_from_base() break end
            t = t:get_parent_type()
        end
        need(offsets[key], "no field " .. key)
    end
    return offsets[key]
end
local function get(obj, off) return obj:read_dword(off) & 0xffffffff end
local function bits(f) return (string.unpack("<I4", string.pack("<f", f))) end

-- a part collects writes first and does them only after every check passed
local function put(list, obj, off, new, known, what)
    local cur = get(obj, off)
    local ok = false
    for _, k in ipairs(known) do ok = ok or cur == k end
    need(ok, string.format("%s is 0x%x", what, cur))
    if cur ~= new then list[#list + 1] = {obj, off, new} end
end

-- 1. scars 07-12: rows end with [retail reaction, MR_ONLY] [small flinch, no condition] (F78)
local function tuple_cond(t) return need(t:get_field("<ConditionFixedIDArray>k__BackingField"), "no condition array") end
local function scars(list, ch, retail)
    local param = need(ch:call("get_ParamHolder"), "no ParamHolder")
    local dict = need(param:call("get_ActionDictionary"), "no ActionDictionary"):get_field("_DamageConditionActionTupleDict")
    need(dict, "no damage table")
    local function row(i)
        local key = need(enum("app.EnemyDef.Damage.ACTION_TYPE_Fixed", string.format("SCAR_POINT_%02d", i)), "no scar type")
        key = key & 0xffffffff
        if key >= 0x80000000 then key = key - 0x100000000 end
        need(dict:call("ContainsKey", key), "no scar row " .. i)
        local r = dict:call("get_Item", key)
        return r, r:get_size()
    end
    local r6, n6 = row(6)
    local small = need(r6:get_element(n6 - 1), "scar 06 empty")
    need(tuple_cond(small):get_size() == 0, "scar 06 has a condition")
    local id = offset(small, "<ActionID>k__BackingField")
    for i = 7, 12 do
        local r, n = row(i)
        need(n >= 2, "scar row " .. i .. " too short")
        local big, last = r:get_element(n - 2), r:get_element(n - 1)
        local c = tuple_cond(big)
        need(c:get_size() == 1 and get(c, 0x20) == MR_ONLY, "scar row " .. i .. " is not the F78 one")
        need(tuple_cond(last):get_size() == 0, "scar row " .. i .. " ends with a condition")
        need(last:get_address() ~= small:get_address(), "scar rows share an entry")
        need(get(big, id) ~= get(small, id) or get(big, id + 4) ~= get(small, id + 4), "scar reactions are equal")
        for w = 0, 4, 4 do
            local a, b = get(small, id + w), get(big, id + w)
            put(list, last, id + w, retail and b or a, {a, b}, "scar " .. i)
        end
    end
end

-- 2. left web shot (shell list id 4): speed 20 -> 18, aim offset 0,0,0 -> 20,0,70 (mirror of the right one, id 3)
local function parabola(shells, id)
    local n = shells:call("get_Count")
    for i = 0, n - 1 do
        local d = shells:call("get_Item", i)
        if get(d, offset(d, "_FixedID")) == id then
            local minis = d:get_field("_ShellPackage"):get_field("_MainParam"):get_field("_ShellMiniParams")
            for k = 0, minis:call("get_Count") - 1 do
                local m = minis:call("get_Item", k)
                if m:get_type_definition():get_full_name() == "app.cShellminiParamMoveParabola" then return m end
            end
        end
    end
    error("no web shot " .. id, 0)
end
local function web(list, ch, retail)
    local info = need(ch:call("get_ParamHolder"):call("get_ShellCreatorInfo"), "no ShellCreatorInfo")
    local shells = need(info:get_field("_ShellList"), "no ShellList"):get_field("_DataList")
    local left, right = parabola(shells, 4), parabola(shells, 3)
    local speed, aim = offset(left, "_MoveSpeed"), offset(left, "_TargetRotOffset")
    need(get(right, speed) == bits(18) and get(right, aim) == bits(-20) and get(right, aim + 8) == bits(-70), "right web shot differs")
    put(list, left, speed, bits(retail and 18 or 20), {bits(20), bits(18)}, "left web speed")
    put(list, left, aim, bits(retail and 20 or 0), {0, bits(20)}, "left web aim x")
    put(list, left, aim + 8, bits(retail and 70 or 0), {0, bits(70)}, "left web aim z")
end

-- 3. beta switches on a second "MR_" attack with the same shapes, frames and hit group as the normal one; retail has
-- only the normal one. Giving the MR_ data the normal values makes it the same hit, whichever of the two lands.
local COND = 0x0c36a7b0                -- no status; the normal attacks have one
local SETS = {                         -- MR_ set, normal set, the file's own values of the MR_ set
    {25, 2, guard = bits(60), tech = 1},
    {26, 3, guard = bits(60), dodge = 0x53013280},
    {27, 4, guard = bits(60), tech = 1, dodge = 0x30d418c0},
    {28, 12},
}
local function attack_group(list, rs, g, retail)
    local function data(i)
        local d = need(rs:call("getRequestSetUserDataFromIndex", g, i), "no attack data " .. i)
        need(d:get_type_definition():get_full_name() == "app.col_user_data.AttackParamEm", "attack data type " .. i)
        return d
    end
    for _, s in ipairs(SETS) do
        local mr, base = data(s[1]), data(s[2])
        local function same(off, own, what)
            local b = get(base, off)
            put(list, mr, off, retail and b or own or b, {own or b, b}, what .. " " .. s[1])
        end
        same(offset(mr, "_AttackCond"), COND, "attack status")
        same(offset(mr, "_VersusGuardPower"), s.guard, "guard power")
        local guid = offset(mr, "_BadConditionPresetGuid")
        for w = 0, 12, 4 do same(guid + w, 0, "status preset") end
        local tech = offset(mr, "_IsTechGuardBreak")
        local b, cur = base:read_byte(tech) & 0xff, mr:read_byte(tech) & 0xff
        local own = s.tech or b
        need(cur == own or cur == b, "guard break " .. s[1])
        local new = retail and b or own
        if cur ~= new then list[#list + 1] = {mr, tech, new, true} end
        local dm, db = mr:get_field("_PorterDodgeFixed"), base:get_field("_PorterDodgeFixed")
        local v = offset(dm, "_Value")
        local bv = get(db, v)
        put(list, dm, v, retail and bv or s.dodge or bv, {s.dodge or bv, bv}, "dodge type " .. s[1])
    end
end
local function attacks(list, ch, retail)
    local rs = need(ch:call("get_RequestSetCollider"), "no RequestSetCollider")
    local found, why = 0, "no attack group"
    for g = 0, rs:call("get_NumRequestSetGroups") - 1 do
        if rs:call("getNumRequestSetsFromIndex", g) >= 29 then
            local part = {}
            local ok, err = pcall(attack_group, part, rs, g, retail)
            if ok then
                found = found + 1
                for _, w in ipairs(part) do list[#list + 1] = w end
            else
                why = "group " .. g .. ": " .. tostring(err)
            end
        end
    end
    need(found > 0, why)
end

-- 4. poison: beta 25 s at 8 (12 at rank EX), retail 20 s at 10 (15). This enemy only
local POWER = {[bits(8)] = bits(10), [bits(12)] = bits(15)}
local function poison(list, ch, retail, em)
    if not retail then return end
    local arr = need(em:get_field("Conditions"), "no Conditions"):get_field("_Conditions")
    local found = 0
    for i = 0, arr:get_size() - 1 do
        local c = arr:get_element(i)
        if c and c:get_type_definition():get_full_name() == "app.cEnemyBadConditionPoison"
            and get(c, offset(c, "_ActiveSec")) ~= 0 then      -- 0: a slot that was never set up
            found = found + 1
            put(list, c, offset(c, "_ActiveSec"), bits(20), {bits(25), bits(20)}, "poison time")
            put(list, c, offset(c, "_Timer") + 4, bits(20), {bits(25), bits(20)}, "poison timer")   -- ace.TIMER._Limit
            local p = offset(c, "_ActivePower")
            local cur = get(c, p)
            local new = POWER[cur] or cur
            put(list, c, p, new, {bits(8), bits(12), bits(10), bits(15)}, "poison damage")
        end
    end
    need(found > 0, "no poison condition")
end

local omega = {}
for _, name in ipairs(OMEGA) do
    local v = enum("app.MissionIDList.ID", name)
    if v then omega[v] = name end
end
local function active_mission()
    local mm = sdk.get_managed_singleton("app.MissionManager")
    if not mm then return nil end
    local qd = mm:get_field("_QuestDirector")
    local id = qd and qd:call("getActiveMissionID")
    if id == nil or not omega[id] then
        local ok, v = pcall(function() return mm:call("get_AcceptedQuestID") end)
        if ok and v and omega[v] then id = v end
    end
    return id
end

-- 5. motion cuts that only the beta file has. 02_219 and 02_220 are cut in retail too, so they are not here
local UNCUT = {em0070_00_081 = true, em0070_00_083 = true, em0070_02_102 = true, em0070_02_103 = true,
    em0070_02_201 = true}              -- slot 202 plays the motion 201 mirrored, under the same name
local uncut = false                    -- set at each em0070 start, true only in the three quests

local PARTS = {{"scars", scars}, {"web", web}, {"attacks", attacks}, {"poison", poison}}
local function on_start(ch, em)
    uncut = false
    local name = omega[active_mission()]
    uncut = name ~= nil
    local done = {}
    for _, part in ipairs(PARTS) do
        local list = {}
        local ok, err = pcall(part[2], list, ch, name ~= nil, em)
        if ok then
            for _, w in ipairs(list) do
                if w[4] then w[1]:write_byte(w[2], w[3]) else w[1]:write_dword(w[2], w[3]) end
            end
            done[#done + 1] = part[1] .. "=" .. #list
        else
            done[#done + 1] = part[1] .. "=left alone"
            once(part[1] .. " left alone: " .. tostring(err))
        end
    end
    note((name or "other quest") .. ": " .. table.concat(done, " "))
end

local em0070 = enum("app.EnemyDef.ID", "EM0070_00_0")
local td = sdk.find_type_definition("app.EnemyCharacter")
local target = td and td:get_method("doStartEnd")
if not target or not em0070 or next(omega) == nil then
    note("not found, nothing changed")
else
    sdk.hook(target, function(args)
        local ok, err = pcall(function()
            local ch = sdk.to_managed_object(args[2])
            local holder = ch and ch:get_field("_Context")
            local em = holder and holder:get_field("_Em")
            if em and em:call("get_EmID") == em0070 then on_start(ch, em) end
        end)
        if not ok then once("hook error " .. tostring(err)) end
    end)
    local cut_td = sdk.find_type_definition("app.EmMotionTrackController.cMotionTrimming")
    local cut = cut_td and cut_td:get_method("doNewTrackFound")
    if cut and cut:get_num_params() == 3 then
        sdk.hook(cut, function(args)
            if not uncut then return end
            local ok, skip = pcall(function()
                local motion = sdk.to_managed_object(args[3]):call("get_MotionName")
                if not UNCUT[motion] then return false end
                local ch = sdk.to_managed_object(args[2]):get_field("_Character")
                if ch:get_field("_Context"):get_field("_Em"):call("get_EmID") ~= em0070 then return false end
                once("not cut: " .. motion)
                return true
            end)
            if not ok then once("cut left alone: " .. tostring(skip)) return end
            if skip then return sdk.PreHookResult.SKIP_ORIGINAL end
        end)
    else
        note("cut left alone: method not found")
    end
    note("ready")
end
