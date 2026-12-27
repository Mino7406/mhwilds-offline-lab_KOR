-- Normal quest counter only. The game owns both the selector and its input.
local prefix = "app.cGUI050000ViewFlow.Flow."
local owner, queued, selecting, held, frames
local function logmsg(s) log.info("[CounterRank] "..s) end
local function guarded(fn,...)
    local ok,err=pcall(fn,...)
    if not ok then logmsg("Error: "..tostring(err)) end
end
local function method(t,n)
    local td=assert(sdk.find_type_definition(t),t)
    return assert(td:get_method(n),t.."."..n)
end
local function pass(ret) return ret end
local function num(arg) return sdk.to_int64(arg) & 0xffffffff end
local function same(obj,addr) return obj and obj:get_address()==addr end
local root, budget, linked, checked = nil,0,false,false
local backRequest
local function reveal()
    budget=0
    if root then
        guarded(function() root:call("set_ForceInvisible",false) end)
        root=nil
        logmsg("Opening mask released")
    end
end
local function cover(ui)
    if not ui or budget<=0 then return end
    local w=ui:get_field("_RootWindow")
    if not w then return end
    if root and not same(w,root:get_address()) then return end
    if not w:call("get_ForceInvisible") then
        w:call("set_ForceInvisible",true)
        if not root then logmsg("Opening mask applied") end
        root=w
    end
end
local function clear()
    reveal()
    backRequest=nil
    owner,queued,selecting,held,frames=nil,false,false,nil,0
end
clear()
local function route(start)
    if not owner or queued or not start then return end
    local core=start:get_field("_Core")
    if not core then return end
    local ctx=core:get_field("Context")
    if not ctx or ctx:get_type_definition():get_full_name()~="app.cGUI050000ViewFlow.cContext" then return end
    local counter=ctx:get_field("OwnerFlowContxt")
    if not same(counter,owner) then return end
    local nextState=core:get_field("Next")
    if not nextState then return end
    local name=nextState:get_type_definition():get_full_name()
    -- During onEnter the engine still has Start in Next.
    if name==prefix.."Start" then return end
    queued=true
    logmsg("Next: "..name)
    if name~=prefix.."CategorySelect" then return end
    if ctx:get_field("IsRestoreUI") or counter:call("get_IsBackFlow")
        or counter:call("get_FlowStartFrom")~=0 or counter:get_field("ViewCategoryPattern")==3 then
        logmsg("Skipped restore or nonstandard counter")
        return
    end
    if nextState:get_field("_Flags")~=0 then logmsg("State already entered") return end
    local link=nextState:get_field("_Core")
    if link and not same(link,core:get_address()) then return end
    local rank=assert(sdk.create_instance(prefix.."RankSelect"),"RankSelect unavailable")
    rank:call(".ctor")
    if link then rank:set_field("_Core",link) end
    -- Only replace a pending, unentered category. Keep the engine's original flow context.
    if not same(core:get_field("Next"),nextState:get_address()) then return end
    held=rank
    core:set_field("Next",rank)
    linked=link~=nil
    if budget>0 then budget=6 end
    logmsg("Queued native rank selector")
end
local function backToRanks(state)
    if state:get_type_definition():get_full_name()~=prefix.."CategorySelect" then return end
    local core=state:get_field("_Core")
    if not core then return end
    local nextState=core:get_field("Next")
    local current=state:get_address()
    if not checked then
        logmsg("Category: next="..(nextState and nextState:get_type_definition():get_full_name() or "nil").." same="..tostring(not not same(nextState,current)))
        checked=true
    end
    if not same(core:get_field("Curt"),current) then return end
    local ctx=core:get_field("Context")
    if not ctx or not same(ctx:get_field("OwnerFlowContxt"),owner) then return end
    local requested=backRequest==owner
    backRequest=nil
    if not requested and not ctx:get_field("IsCancel") then return end
    if nextState and not same(nextState,current) then
        logmsg("Back: another transition pending")
        return
    end
    if ctx:get_field("IsNextFlow") and not requested then return end
    local rank=assert(sdk.create_instance(prefix.."RankSelect"))
    rank:call(".ctor")
    if linked then rank:set_field("_Core",core) end
    core:set_field("Next",rank)
    if not same(core:get_field("Next"),rank:get_address()) then return end
    ctx:set_field("IsCancel",false)
    ctx:set_field("IsNextFlow",false)
    held,selecting=rank,false
    logmsg("Back: category -> rank")
    return true
end
local function install()
    local base="app.GUIFlowQuestCounter.cContext"
    local gui=assert(sdk.find_type_definition("app.GUI050000"))
    local kind=assert(gui:get_field("CurrentQuestBoardType"))
    local pattern=assert(gui:get_field("CurrentQuestBoardCattegoryPattern"))
    local setup=method(base,"setup")
    local finish=method(base,"onEndFlow")
    local enter=method(prefix.."Start","onEnter")
    local update=method(prefix.."Start","onUpdate")
    local rankDecide=method("app.GUI050000RankSelect","callbackDecide")
    local category=method(prefix.."CategorySelect","onEnter")
    local init=method("app.GUI050000QuestListParts","initQuestDataInCategory")
    -- Quick access (the last quest, from Alma's menu): the view's setup picks the board of that quest's rank, then
    -- GUI050000.onOpen always goes back to Master. The quest was not in that list, so its first row was accepted instead.
    local lastBoard
    sdk.hook(method("app.cGUI050000ViewFlow.cContext","setup"),function(args)
        lastBoard=nil
        thread.get_hook_storage().view=sdk.to_managed_object(args[2])
    end,function(ret)
        guarded(function()
            local view=thread.get_hook_storage().view
            if view:get_field("PrevQuestAction")~=1 or not view:get_field("PrevQuestData") then return end
            local board=kind:get_data(nil)
            if board==1 or board==2 then lastBoard=board end
        end)
        return ret
    end)
    sdk.hook(method("app.GUI050000","onOpen"),function(args)
        if budget>0 or lastBoard then thread.get_hook_storage().opening=sdk.to_managed_object(args[2]) end
    end,function(ret)
        local ui=thread.get_hook_storage().opening
        if lastBoard then
            guarded(function() ui:call("setQuestBoardType",lastBoard) end)
            logmsg("Quick access: type="..tostring(kind:get_data(nil)))
            lastBoard=nil
        end
        if budget>0 then guarded(cover,ui) end
        return ret
    end)
    sdk.hook(method("app.GUI050000CategoryParts","callbackCancel"),function(args)
        if not owner or not selecting then return end
        guarded(function()
            local parts=sdk.to_managed_object(args[2])
            if parts:get_type_definition():get_full_name()~="app.GUI050000CategoryParts" then return end
            local ui=parts:call("get_QuestCounterUI")
            if not ui or not same(ui:call("get_QuestCounterFlowContext"),owner) then return end
            backRequest=owner
            logmsg("Back: category cancel received")
        end)
    end,pass)
    sdk.hook(method(prefix.."CategorySelect","onUpdate"),function(args)
        if not owner or not selecting then return end
        local ok,changed=pcall(backToRanks,sdk.to_managed_object(args[2]))
        if not ok then
            logmsg("Back error: "..tostring(changed))
            selecting=false
        elseif changed then return sdk.PreHookResult.SKIP_ORIGINAL end
    end,pass)
    sdk.hook(finish,function(args)
        if owner==sdk.to_int64(args[2]) then clear() end
    end,pass)
    local function before(args)
        if owner and not queued then thread.get_hook_storage().start=sdk.to_managed_object(args[2]) end
    end
    local function after(ret)
        if owner and not queued then guarded(route,thread.get_hook_storage().start) end
        return ret
    end
    sdk.hook(enter,before,after)
    sdk.hook(update,before,after)
    sdk.hook(rankDecide,function(args)
        if not owner then return end
        guarded(function()
            local part=sdk.to_managed_object(args[2])
            if part:get_type_definition():get_full_name()~="app.GUI050000RankSelect" then return end
            local ui=part:get_field("_MyOwner")
            if not ui or not same(ui:call("get_QuestCounterFlowContext"),owner) then return end
            reveal()
            selecting,checked,backRequest=true,false,nil
            logmsg("Rank confirmed, index="..num(args[5]))
        end)
    end,pass)
    sdk.hook(category,function()
        if not owner then return end
        backRequest=nil
        reveal()
        logmsg("Category entered, selector="..tostring(selecting))
        frames=45
    end,pass)
    sdk.hook(init,function(args)
        if not owner or not selecting or num(args[3])~=3 then return end
        guarded(function()
            local ui=sdk.to_managed_object(args[2]):call("get_QuestCounterUI")
            local c=ui and ui:call("get_QuestCounterFlowContext")
            if not same(c,owner) then return end
            local view=c:get_field("ViewCategoryPattern")
            local board=kind:get_data(nil)
            local choice=pattern:get_data(nil)
            logmsg("Free: type="..tostring(board).." pattern="..tostring(choice).." view="..tostring(view))
            if (choice==1 or choice==2) and view==choice and board~=choice then
                ui:call("setQuestBoardType",choice)
            end
        end)
    end,pass)
    sdk.hook(setup,function(args)
        clear()
        if num(args[3])~=0 or num(args[5])~=0 then return end
        owner=sdk.to_int64(args[2])
        budget=45
        frames=120
        logmsg("Normal counter")
    end,pass)
    re.on_frame(function()
        if budget>0 then
            guarded(function()
                local gm=sdk.get_managed_singleton("app.GUIManager")
                if gm then cover(gm:call("getGUI(app.GUIID.ID)",164)) end
            end)
            budget=budget-1
            if budget==0 then
                if not root then logmsg("No opening mask") end
                reveal()
            end
        end
        if not owner or frames<=0 then return end
        frames=frames-1
        if frames~=0 then return end
        guarded(function()
            local ui=sdk.get_managed_singleton("app.GUIManager"):call("getGUI(app.GUIID.ID)",164)
            if not ui or not same(ui:call("get_QuestCounterFlowContext"),owner) then return end
            logmsg("Screen: type="..tostring(kind:get_data(nil)).." pattern="..tostring(pattern:get_data(nil)).." cards="..tostring(ui:call("getQuestListViewCount")))
        end)
    end)
    re.on_script_reset(reveal)
    logmsg("Native selector v6 installed")
end
guarded(install)
