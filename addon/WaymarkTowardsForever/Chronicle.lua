--[[
  Waymark towards Forever: Chronicle.

  Writes down the milestones of your journey: levels, first steps in a zone,
  first kills of dungeon bosses, dungeon runs and who was there, profession
  ranks, gold, endorsements, duel wins and verses you found. At the big ones it
  can take a screenshot (the game's own Screenshot, the same as pressing Print
  Screen), so Waymark on your PC can turn them into a photo book on your phone,
  image cards to share on Discord, and a monthly saga for your guild.

  It never posts anything by itself. /waymark chronicle shows the latest pages.
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe
local C = ns.C

local MAX_ENTRIES = 1000
local PROF_STEPS = { 75, 150, 225, 300 }
local GOLD_STEPS = { 10, 100, 1000, 5000 }   -- gold
local QUEST_STEP = 50

local function store()
  local db = ns.db()
  db.chronicle = db.chronicle or {}
  local s = db.chronicle
  s.entries = s.entries or {}
  s.firsts = s.firsts or {}   -- key -> time, so each "first" happens once per character
  return s
end
ns.chronicleStore = store

local pendingShot

local function shoot(entry)
  if not (ns.setting("chronicle") and ns.setting("chronicleShots")) then return end
  if pendingShot or type(Screenshot) ~= "function" then return end
  pendingShot = entry
  -- a moment later, so the level-up glow or the fallen boss is in the picture
  ns.after(1.2, function()
    local e = pendingShot
    pendingShot = nil
    if e and call(Screenshot) ~= false then
      e.shot = true
      e.shotAt = time()
    end
  end)
end

-- kind, title, text (optional), extra fields; big = true takes a screenshot
function ns.chronicleAdd(kind, title, text, extra, big)
  if not ns.setting("chronicle") then return nil end
  local c = ns.char()
  local s = store()
  local mapID, x, y = ns.currentMap()
  local e = { t = time(), kind = kind, title = title, text = text, char = c and c.name, charKey = c and c.key,
              level = safe(call(UnitLevel, "player")), zone = safe(call(GetRealZoneText)),
              mapID = mapID, x = x, y = y }
  for k, v in pairs(extra or {}) do e[k] = v end
  s.entries[#s.entries + 1] = e
  while #s.entries > MAX_ENTRIES do table.remove(s.entries, 1) end
  if big then shoot(e) end
  return e
end

local function first(key)
  local c = ns.char()
  local k = (c and c.key or "?") .. ":" .. key
  local s = store()
  if s.firsts[k] then return false end
  s.firsts[k] = time()
  return true
end
ns.chronicleFirst = first

ns.on("SCREENSHOT_SUCCEEDED", function()
  local s = store()
  local e = s.entries[#s.entries]
  if e and e.shotAt and time() - e.shotAt < 10 then e.shotOk = true end
end)

----------------------------------------------------------------------
-- Milestones
----------------------------------------------------------------------

ns.on("PLAYER_LEVEL_UP", function(newLevel)
  local lvl = tonumber(safe(newLevel))
  if not lvl then return end
  local every = math.max(1, tonumber(ns.setting("chronicleEvery")) or 5)
  local maxLevel = (ns.char() or {}).maxLevel or 60
  local title = lvl >= maxLevel and ("Level " .. lvl .. ". The top of the road.") or ("Reached level " .. lvl)
  ns.chronicleAdd("level", title, nil, { newLevel = lvl }, lvl % every == 0 or lvl >= maxLevel)
end)

ns.on("ZONE_CHANGED_NEW_AREA", function()
  local zone = safe(call(GetRealZoneText))
  local inside = call(IsInInstance)
  if zone and not inside and first("zone:" .. zone) then
    ns.chronicleAdd("zone", "First steps in " .. zone)
  end
end)

ns.on("ENCOUNTER_END", function(_, encounterName, _, _, success)
  local boss = safe(encounterName)
  if not boss or not (success == 1 or success == true) then return end
  local instance = safe(call(GetInstanceInfo))
  if first("boss:" .. boss) then
    ns.chronicleAdd("boss", "Defeated " .. boss, instance and ("in " .. instance) or nil, { instance = instance }, true)
  end
end)

-- From People Book when a dungeon run ends
function ns.chronicleRun(r)
  local names = {}
  for _, m in ipairs(r.roster or {}) do names[#names + 1] = m.name end
  local firstClear = first("run:" .. tostring(r.instance))
  local title = (firstClear and "First run of " or "Ran ") .. tostring(r.instance)
  ns.chronicleAdd("run", title, "with " .. table.concat(names, ", ") .. (r.bosses > 0 and (" · " .. r.bosses .. " boss" .. (r.bosses > 1 and "es" or "")) or ""),
    { instance = r.instance, with = names, bosses = r.bosses, minutes = math.floor(((r.ended or time()) - r.t) / 60) })
end

local profRanks = {}
ns.on("SKILL_LINES_CHANGED", function()
  local c = ns.char()
  if not c then return end
  ns.after(1.5, function()
    for _, p in ipairs(c.professions or {}) do
      local before = profRanks[p.name]
      if before and p.rank then
        for _, step in ipairs(PROF_STEPS) do
          if before < step and p.rank >= step and first("prof:" .. p.name .. ":" .. step) then
            ns.chronicleAdd("profession", p.name .. " " .. step, nil, { profession = p.name, rank = step }, step >= 225)
          end
        end
      end
      profRanks[p.name] = p.rank
    end
  end)
end)

ns.on("PLAYER_LOGIN", function()
  local c = ns.char()
  for _, p in ipairs((c and c.professions) or {}) do profRanks[p.name] = p.rank end
end)

ns.on("PLAYER_MONEY", function()
  local copper = safe(call(GetMoney))
  if not copper then return end
  for _, g in ipairs(GOLD_STEPS) do
    if copper >= g * 10000 and first("gold:" .. g) then
      ns.chronicleAdd("gold", "First " .. g .. " gold", nil, { gold = g })
    end
  end
end)

ns.on("QUEST_TURNED_IN", function()
  local c = ns.char()
  if not c then return end
  c.questsDone = (c.questsDone or 0) + 1
  if c.questsDone % QUEST_STEP == 0 then
    ns.chronicleAdd("quests", c.questsDone .. " quests done" .. (c.questsDone == QUEST_STEP and " (since Waymark came along)" or ""))
  end
end)

ns.on("PLAYER_DEAD", function()
  local zone = safe(call(GetRealZoneText))
  ns.chronicleAdd("death", "Fell" .. (zone and (" in " .. zone) or ""))
end)

----------------------------------------------------------------------
-- Command
----------------------------------------------------------------------

ns.command("chronicle", "Chronicle: the latest pages of your journey", function()
  local s, c = store(), ns.char()
  local mine = {}
  for i = #s.entries, 1, -1 do
    local e = s.entries[i]
    if not c or e.charKey == c.key then mine[#mine + 1] = e end
    if #mine >= 10 then break end
  end
  if #mine == 0 then say("Chronicle: no pages yet. Level up, explore, run a dungeon.") return end
  say("Chronicle of " .. tostring(c and c.name or "?") .. " (newest first):")
  for _, e in ipairs(mine) do
    say(string.format("  %s  %s%s%s", date("%d %b %H:%M", e.t), e.title, e.text and (C.grey .. " " .. e.text .. C.r) or "",
      e.shot and " [photo]" or ""))
  end
  say("the photo book, share cards and monthly saga are in Waymark on your PC and phone.")
end)
