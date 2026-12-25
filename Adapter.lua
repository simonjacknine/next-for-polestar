local _, NS = ...

local friendly = {
    accept=true, turnin=true, talk=true, train=true, vendor=true, buy=true,
    auction=true, sethome=true, getfp=true, learn=true,
}

local function isTable(value)
    return NS.Readable(value) and type(value) == "table"
end

local function callable(value)
    return NS.Readable(value) and type(value) == "function"
end

local function host()
    local ps = _G.Polestar
    if not isTable(ps) then return end
    local engine = ps.Engine
    if isTable(engine) and callable(engine.GetStepIndex) and callable(engine.GetStepView) then
        return ps
    end
end

function NS.Available()
    local ok, ps = pcall(host)
    return ok and ps ~= nil
end

-- The raw guide only supplements goals in the displayed step. The engine
-- has already decided which goals apply and which NPC to display.
local function rawGoals(engine, index)
    if not callable(engine.GetGuide) then return end
    local ok, guide = pcall(engine.GetGuide)
    if not ok or not isTable(guide) or not isTable(guide.steps) then return end
    local step = guide.steps[index]
    if isTable(step) and isTable(step.goals) then return step.goals end
end

local function npc(names, source)
    local id = source.npc
    if not NS.Integer(id) then id = nil end
    if id and isTable(names) and callable(names.Npc) then
        local ok, name = pcall(names.Npc, id)
        if ok and NS.Readable(name) and name then return name, id end
    end
    if NS.Readable(source.npcName) then return source.npcName, id end
    return nil, id
end

local function percent(n)
    return NS.Readable(n) and type(n) == "number" and n >= 0 and n <= 100
end

local function addSpawn(row, goal)
    local x, y = goal.x, goal.y
    if not NS.Readable(goal.f) or goal.f == "e" or not NS.Integer(goal.map)
        or not percent(x) or not percent(y) or (x == 0 and y == 0) then return end
    local points = row.knownSpawns or {}
    if #points < 8 then
        points[#points + 1] = {mapID=goal.map, x=x / 100, y=y / 100}
        row.knownSpawns = points
    end
end

local function readGoal(goal, raw, names, add)
    if not NS.Readable(goal.status) or (goal.status ~= "active" and goal.status ~= "pending") then return end
    local kind = goal.t
    if not NS.Readable(kind) or type(kind) ~= "string" then return end
    local hunt = kind == "kill" or kind == "collect" or kind == "use"
    if not hunt and not friendly[kind] then return end

    local first
    if kind ~= "use" then
        local selected = goal
        if NS.Readable(goal.npc) and NS.Readable(goal.npcName)
            and goal.npc == nil and goal.npcName == nil then selected = raw end
        local name, id = npc(names, selected)
        if not name and kind == "kill" and NS.Readable(goal.subject) then
            name = goal.subject or raw.target
        end

        local source, explicit
        if kind == "collect" and isTable(goal.source)
            and NS.Readable(goal.source.kind) and goal.source.kind == "npc" then
            source = goal.source
            explicit = NS.Readable(source.enemy) and source.enemy == false
            name = name or source.name
        end
        local safe = NS.SafeName(name)
        first = add(safe, id, kind, explicit and safe == NS.SafeName(source.name))
        if first and friendly[kind] then addSpawn(first, goal) end
        if source then
            local other = add(NS.SafeName(source.also), nil, kind, explicit)
            first = first or other
        end
    end

    -- For "use", the subject is an item. Only its creature list is useful.
    if hunt and isTable(raw.fromNpcs) then
        for _, candidate in ipairs(raw.fromNpcs) do
            if isTable(candidate) then
                local name, id = npc(names, candidate)
                local row = add(NS.SafeName(name), id, kind)
                first = first or row
            end
        end
    end
    return first
end

function NS.Read(context)
    local ps = host()
    if not ps then return nil end
    local engine = ps.Engine
    local index = engine.GetStepIndex()
    if not NS.Readable(index) then return nil end
    if index == nil then return {} end
    if not NS.Integer(index) then return nil end
    local view = engine.GetStepView(index, true)
    if not isTable(view) or not isTable(view.goals) then return nil end
    local raw = rawGoals(engine, index)
    local current = NS.Integer(view.current) and view.current

    local rows, byName = {}, {}
    local function add(name, id, kind, explicit)
        if not name then return end
        local row = byName[name]
        if not row then
            row = {scope="guide", targetName=name, entityKind="mob", intent="kill"}
            byName[name] = row
            rows[#rows + 1] = row
        end
        if id then row.npcID = id end
        if friendly[kind] or explicit then
            row.entityKind = "npc"
            if row.intent ~= "turnin" then row.intent = kind == "turnin" and "turnin" or "interact" end
        end
        if explicit then row.explicitFriendly = true end
        return row
    end

    local count = 0
    for i in next, view.goals do
        if not NS.Integer(i) then return nil end
        count = count + 1
    end
    for i = 1, count do
        local goal = view.goals[i]
        if not isTable(goal) then return nil end
        local source = raw and raw[i]
        local first = readGoal(goal, isTable(source) and source or {}, ps.Names, add)
        if first and i == current then first.priorityHint = "primary" end
    end
    return rows
end
