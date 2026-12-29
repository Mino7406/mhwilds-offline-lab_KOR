-- Offline lab: the meal ticket clerk in the Grand Hub gives tickets once, then once more after each cleared quest.
--
-- "Already received" is the game's own read flag of the clerk's dialogues. The game turns it on when such a dialogue
-- ends and keeps it in the character's save, and the dialogue list (data) offers tickets only while all of the flags
-- are off. This script does the one thing data cannot do: it turns them off when a quest is recorded as cleared.
--
-- cHunterProfileParam.addQuestClearNum(STAGE, ENVIRONMENT) is where the game raises the clear count of the character.
-- It is called once per cleared quest, never for a failed, abandoned or retried one, nor for a hunt outside a quest.
--
-- Without this script, or on an error, the clerk still talks; there are just no more tickets. Nothing runs per frame.
local TAG = "[OfflineLabMealTicket] "
local IDS = {13, 14, 15}            -- the dialogues that give tickets, same as IDS in custom/ticket-npc/spec.py
local CHECK = "checkDialogueReadFlag(app.DialogueDef.DialogueID_Fixed)"
local OFF = "offDialogueReadFlag(app.DialogueDef.DialogueID_Fixed)"

local seen = {}
local function once(s)
    if not seen[s] then seen[s] = true log.info(TAG .. s) end
end

local function refill()
    local manager = sdk.get_managed_singleton("app.DialogueManager")
    if not manager then return once("DialogueManager is not there, tickets stay as they are") end
    local off = false
    for _, id in ipairs(IDS) do
        if manager:call(CHECK, id) then
            manager:call(OFF, id)
            off = true
        end
    end
    if off then log.info(TAG .. "quest cleared, tickets are available again") end
end

local profile = sdk.find_type_definition("app.savedata.cHunterProfileParam")
local cleared = profile and profile:get_method("addQuestClearNum(app.FieldDef.STAGE, app.EnvironmentType.ENVIRONMENT)")
if cleared then
    sdk.hook(cleared, function() end, function(retval)
        local ok, err = pcall(refill)
        if not ok then once("could not refill: " .. tostring(err)) end
        return retval
    end)
    log.info(TAG .. "ready")
else
    log.info(TAG .. "addQuestClearNum not found, tickets are given only once")
end
