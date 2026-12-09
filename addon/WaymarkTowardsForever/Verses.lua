--[[
  Waymark towards Forever: Verses of Azeroth.

  Short poems that open when you discover a place (the first time this character
  enters a zone or subzone that has a verse), when you sit at a campfire, and
  riddles in verse that lead to hidden spots. Everything you find goes into a
  poetry book (/waymark book here, and on your phone).

  How "at a campfire" is noticed (add-ons can't see nearby objects):
    - you light a Basic Campfire, or
    - you get a buff whose name mentions a camp or campfire, or
    - you start resting outside a city and outside an inn (Forever's camps make
      you rested).
  No ads, no links in game. Shown only out of combat.
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe

local CAMP_COOLDOWN = 15 * 60
local CAPITALS = { ["Stormwind City"] = true, ["Ironforge"] = true, ["Darnassus"] = true, ["Orgrimmar"] = true,
                   ["Thunder Bluff"] = true, ["Undercity"] = true }
local INN_WORDS = { "inn", "tavern", "lodge", "hostel" }

-- The poems in use: yours from the PC app (Inbox.lua), plus the samples unless you replaced them.
function ns.allVerses()
  local mine = ns.inbox().verses or {}
  local out = {}
  for _, v in ipairs(mine.list or {}) do out[#out + 1] = v end
  if not mine.replaceSamples then
    for _, v in ipairs(ns.SAMPLE_VERSES or {}) do out[#out + 1] = v end
  end
  return out, mine.author
end

local queue = {}

local function show(v, title, text)
  if not ns.setting("verses") then return end
  if ns.inCombat() then queue[#queue + 1] = { v, title, text } return end
  local _, author = ns.allVerses()
  local by = v.author or ((v.id or ""):sub(1, 2) == "s-" and "sample verse" or author)
  ns.showCard("verse", title or v.title or "", text or v.text or "", {
    style = "verse", point = { "CENTER", 0, 180 }, fadeAfter = 40,
    foot = "Verses of Azeroth" .. (by and (" · " .. by) or "") .. " · /waymark book",
  })
  if PlaySound then pcall(PlaySound, (SOUNDKIT and SOUNDKIT.IG_QUEST_LOG_OPEN) or 844, "SFX") end
end

ns.on("PLAYER_REGEN_ENABLED", function()
  local q = queue
  queue = {}
  for i, e in ipairs(q) do ns.after(i * 2, function() show(e[1], e[2], e[3]) end) end
end)

local function found(v)
  local db, c = ns.db(), ns.char()
  if db.verses.found[v.id] then return false end
  db.verses.found[v.id] = { t = time(), char = c and c.name, zone = safe(call(GetRealZoneText)) }
  if ns.chronicleAdd then ns.chronicleAdd("verse", "Found a verse: " .. tostring(v.title or "untitled"), nil, { verse = v.id }) end
  return true
end

----------------------------------------------------------------------
-- Discovering a place
----------------------------------------------------------------------

local function onArea()
  local c = ns.char()
  if not c then return end
  local zone, sub = safe(call(GetRealZoneText)), safe(call(GetSubZoneText))
  if not zone then return end
  local key = zone .. "/" .. (sub or "")
  local firstSub = sub and sub ~= "" and not c.visited[key]
  local firstZone = not c.visited[zone .. "/"]
  c.visited[key] = c.visited[key] or time()
  c.visited[zone .. "/"] = c.visited[zone .. "/"] or time()
  for _, v in ipairs(ns.allVerses()) do
    if v.kind == "place" and v.zone == zone then
      local hit = (v.subzone and v.subzone == sub and firstSub) or (not v.subzone and firstZone)
      if hit and found(v) then show(v) return end
    end
  end
  -- a riddle for this zone? tell the player once per session
  ns.riddleHint(zone)
end

ns.on("ZONE_CHANGED", onArea)
ns.on("ZONE_CHANGED_INDOORS", onArea)
ns.on("ZONE_CHANGED_NEW_AREA", onArea)

----------------------------------------------------------------------
-- Campfires
----------------------------------------------------------------------

local lastCamp = 0

local function campfire()
  local now = time()
  if now - lastCamp < CAMP_COOLDOWN then return end
  lastCamp = now
  local pool, unseen = {}, {}
  for _, v in ipairs(ns.allVerses()) do
    if v.kind == "campfire" then
      pool[#pool + 1] = v
      if not ns.db().verses.found[v.id] then unseen[#unseen + 1] = v end
    end
  end
  local list = #unseen > 0 and unseen or pool
  if #list == 0 then return end
  local v = list[math.random(#list)]
  found(v)
  show(v)
end
ns.campfire = campfire

local function spellName(id)
  if C_Spell and C_Spell.GetSpellName then return safe(call(C_Spell.GetSpellName, id)) end
  return safe((call(GetSpellInfo, id)))
end

ns.on("UNIT_SPELLCAST_SUCCEEDED", function(unit, _, spellID)
  if unit ~= "player" then return end
  local id = safe(spellID)
  local name = id and spellName(id)
  if id == 818 or (name and name:lower():find("campfire")) then ns.after(4, campfire) end
end)

local campBuffs = {}
local function scanBuffs()
  if ns.inCombat() then return end
  local now = {}
  for i = 1, 40 do
    local name
    if C_UnitAuras and C_UnitAuras.GetAuraDataByIndex then
      local a = call(C_UnitAuras.GetAuraDataByIndex, "player", i, "HELPFUL")
      if not a then break end
      name = safe(a.name)
    else
      name = safe((call(UnitBuff, "player", i)))
      if not name then break end
    end
    if name and (name:lower():find("camp") or name:lower():find("cozy")) then now[name] = true end
  end
  for n in pairs(now) do
    if not campBuffs[n] then campBuffs = now; campfire(); return end
  end
  campBuffs = now
end
ns.on("UNIT_AURA", function(unit) if unit == "player" then scanBuffs() end end)

ns.on("PLAYER_UPDATE_RESTING", function()
  if not call(IsResting) or call(IsInInstance) then return end
  local zone, sub = safe(call(GetRealZoneText)) or "", (safe(call(GetSubZoneText)) or ""):lower()
  if CAPITALS[zone] then return end
  for _, w in ipairs(INN_WORDS) do if sub:find(w) then return end end
  if ns.loggedInAt and time() - ns.loggedInAt < 20 then return end   -- logged in already resting
  campfire()
end)

----------------------------------------------------------------------
-- Riddles
----------------------------------------------------------------------

local hinted, ticker = {}, nil

local function openRiddles(mapID)
  local list = {}
  for _, v in ipairs(ns.allVerses()) do
    if v.kind == "riddle" and not ns.db().verses.solved[v.id] and (not mapID or v.mapID == mapID) then list[#list + 1] = v end
  end
  return list
end

local function checkRiddles()
  local mapID, x, y = ns.currentMap()
  if not mapID or not x then return end
  for _, v in ipairs(openRiddles(mapID)) do
    local dx, dy = (v.x or 0) - x, (v.y or 0) - y
    if math.sqrt(dx * dx + dy * dy) <= (v.radius or 0.02) then
      local c = ns.char()
      ns.db().verses.solved[v.id] = { t = time(), char = c and c.name }
      found(v)
      show(v, (v.title or "Riddle") .. ": solved", v.reveal or v.text)
      say("riddle solved: " .. tostring(v.title) .. ". It's in your poetry book.")
    end
  end
end

local function startTicker()
  if ticker or not (C_Timer and C_Timer.NewTicker) then return end
  ticker = C_Timer.NewTicker(2, function()
    if #openRiddles() == 0 then ticker:Cancel(); ticker = nil return end
    if ns.setting("verses") and not ns.inCombat() then checkRiddles() end
  end)
end

function ns.riddleHint(zone)
  if not ns.setting("verses") then return end
  for _, v in ipairs(openRiddles()) do
    if v.zone == zone and not hinted[v.id] then
      hinted[v.id] = true
      show(v, v.title, v.text)
      startTicker()
      return
    end
  end
end

ns.command("riddles", "Verses of Azeroth: riddles you haven't solved yet", function()
  local list = openRiddles()
  if #list == 0 then say("no open riddles. Well done.") return end
  for _, v in ipairs(list) do say("  " .. tostring(v.title) .. " (" .. tostring(v.zone) .. "): " .. tostring(v.text):gsub("\n", " / ")) end
  startTicker()
end)

ns.command("book", "Verses of Azeroth: your poetry book", function()
  local all = ns.allVerses()
  local n, list = 0, {}
  for _, v in ipairs(all) do
    if ns.db().verses.found[v.id] then n = n + 1; list[#list + 1] = v.title end
  end
  say(string.format("poetry book: %d of %d verses found. %s", n, #all, #list > 0 and table.concat(list, ", ") or ""))
  say("read them all on your phone: Waymark > Poetry book.")
end)

ns.on("PLAYER_LOGIN", function()
  ns.after(8, function() onArea(); if #openRiddles() > 0 then startTicker() end end)
end)
