--[[
  Waymark towards Forever: Quest chains.

  For any quest: can you take it now (and if not, why), where it starts (NPC,
  zone, coordinates, or the item or object that starts it), the whole chain it
  belongs to with your place in it, and what it needs: level, class, race,
  profession, items, the quest before it, letters that lead to it ("breadcrumbs")
  and what it opens next.

    /waymark chain              the quest selected in your quest log (or the last you took)
    /waymark chain NAME or ID   any quest, e.g. /wm chain The Defias Brotherhood
    /waymark chains             every chain you are on and its next step
    /waymark chains here        quests you can take in this zone that still give XP
    /waymark prereq NAME or ID  only the "can I take it?" check

  Also: a line on quest givers' tooltips, the next step pinned on the world map,
  a chat line when you take or finish a step, a section in the Login Brief, your
  phone plan's quests checked ("needs X first"), and your chains on the phone.

  Where the data comes from, in this order:
    1. The game itself: quests you finished (C_QuestLog.IsQuestFlaggedCompleted),
       your quest log, and what you see yourself (who offered a quest, where).
    2. What Waymark learned on this account: the NPC and place where you were
       offered each quest, and which quest an NPC offered right after you turned
       one in. This is how Forever's changed and new quests get in.
    3. QuestData.lua: World of Warcraft Classic data from pfQuest (MIT licence).
  World of Warcraft: Forever is Classic+ and changes some quests. When what you saw
  in game differs from the Classic data, Waymark says so and uses what you saw.
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe
local C = ns.C or {}
local QD = ns.QD or { q = {}, npc = {}, obj = {}, items = {}, zones = {}, skills = {} }

-- Zone (area) IDs in the data -> world map IDs of the Classic world map, for pins.
local AREA_MAP = {
  [1] = 1426, [3] = 1418, [4] = 1419, [8] = 1435, [10] = 1431, [11] = 1437, [12] = 1429, [14] = 1411,
  [15] = 1445, [16] = 1447, [17] = 1413, [28] = 1422, [33] = 1434, [36] = 1416, [38] = 1432, [40] = 1436,
  [41] = 1430, [42] = 1431, [44] = 1433, [45] = 1417, [46] = 1428, [47] = 1425, [51] = 1427, [85] = 1420,
  [130] = 1421, [139] = 1423, [141] = 1438, [148] = 1439, [215] = 1412, [267] = 1424, [331] = 1440,
  [357] = 1444, [361] = 1448, [400] = 1441, [405] = 1443, [406] = 1442, [440] = 1446, [490] = 1449,
  [493] = 1450, [618] = 1452, [1377] = 1451, [1497] = 1458, [1519] = 1453, [1537] = 1455, [1637] = 1454,
  [1638] = 1456, [1657] = 1457, [2597] = 1459,
}
ns.AREA_MAP = AREA_MAP

local RACES = { "Human", "Orc", "Dwarf", "Night Elf", "Undead", "Tauren", "Gnome", "Troll" }
local RACE_FILES = { Human = 1, Orc = 2, Dwarf = 3, NightElf = 4, Scourge = 5, Undead = 5, Tauren = 6, Gnome = 7, Troll = 8 }
local CLASSES = { [1] = "Warrior", [2] = "Paladin", [3] = "Hunter", [4] = "Rogue", [5] = "Priest", [7] = "Shaman",
                  [8] = "Mage", [9] = "Warlock", [11] = "Druid" }
local CLASS_FILES = { WARRIOR = 1, PALADIN = 2, HUNTER = 3, ROGUE = 4, PRIEST = 5, SHAMAN = 7, MAGE = 8, WARLOCK = 9, DRUID = 11 }
local ALLIANCE, HORDE = 77, 178   -- Human+Dwarf+Night Elf+Gnome, Orc+Undead+Tauren+Troll

local function hasBit(mask, n) return math.floor(mask / 2 ^ (n - 1)) % 2 == 1 end

local function maskNames(mask, names)
  local out = {}
  for i, n in pairs(names) do if hasBit(mask, i) then out[#out + 1] = { i, n } end end
  table.sort(out, function(a, b) return a[1] < b[1] end)
  for i, e in ipairs(out) do out[i] = e[2] end
  return table.concat(out, ", ")
end

local function raceText(mask)
  if not mask or mask == 0 or mask == 255 then return nil end
  if mask == ALLIANCE then return "Alliance only" end
  if mask == HORDE then return "Horde only" end
  return maskNames(mask, RACES) .. " only"
end

local function classText(mask)
  if not mask or mask == 0 or mask >= 1535 then return nil end
  return maskNames(mask, CLASSES) .. " only"
end

----------------------------------------------------------------------
-- Learned on this account (what you saw in game)
----------------------------------------------------------------------

local function learned() local db = ns.db(); db.questLearn = db.questLearn or {}; return db.questLearn end

local function npcIDFromGUID(guid)
  if type(guid) ~= "string" then return nil end
  local kind, id = guid:match("^(%a+)%-%d+%-%d+%-%d+%-%d+%-(%d+)")
  if kind == "Creature" or kind == "GameObject" then return tonumber(id), kind end
end
ns.npcIDFromGUID = npcIDFromGUID

----------------------------------------------------------------------
-- Quest records
----------------------------------------------------------------------

local function place(kind, id)
  if not id then return nil end
  local t = kind == "obj" and QD.obj or QD.npc
  local r = t[id]
  if not r then return nil end
  local p = { kind = kind, id = id, name = r[1], area = r[2], zone = r[2] and QD.zones[r[2]], fac = r[5] }
  if r[3] and r[4] then p.x, p.y = r[3] / 100, r[4] / 100 end
  p.mapID = r[2] and AREA_MAP[r[2]]
  return p
end

local cache = {}
local function quest(id)
  id = tonumber(id)
  if not id then return nil end
  local hit = cache[id]
  if hit then return hit end
  local r, l = QD.q[id], learned()[id]
  if not r and not l then return nil end
  local q = { id = id }
  if r then
    q.title, q.lvl, q.min, q.pre, q.race, q.class, q.skill = r[1], r[2], r[3], r[4] or {}, r[5], r[6], r[7]
    q.start = place("npc", r[8]) or place("obj", r[9])
    if not q.start and r[10] then q.start = { kind = "item", id = r[10], name = QD.items[r[10]] } end
    q.finish = place("npc", r[11]) or place("obj", r[12])
    q.items = {}
    for _, i in ipairs(r[13] or {}) do q.items[#q.items + 1] = QD.items[i] or ("item " .. i) end
    q.close, q.event, q.talk = r[14] or {}, r[15] and true, r[16] and true
  else
    q.pre, q.items, q.close, q.forever = {}, {}, {}, true   -- not in the Classic data: new or changed in Forever
  end
  if l then
    q.title = l.t or q.title
    q.lvl = q.lvl or l.lvl
    if l.lvl then q.lvl = l.lvl end   -- level as the game shows it
    if l.npc then
      local seen = { kind = "npc", id = l.nid, name = l.npc, zone = l.zone, mapID = l.mapID, x = l.x, y = l.y, seen = true, by = l.by }
      if q.start and q.start.name and q.start.name ~= l.npc then q.changed = true end
      q.classicStart = q.start
      q.start = seen
    end
    if l.endNpc and not (q.finish and q.finish.name == l.endNpc) then
      q.finish = { kind = "npc", name = l.endNpc, zone = l.endZone, mapID = l.endMap, x = l.endX, y = l.endY, seen = true }
    end
    if l.after then
      local has = false
      for _, p in ipairs(q.pre) do if p == l.after then has = true end end
      if not has then q.pre = { l.after }; q.learnedPre = true end
    end
  end
  cache[id] = q
  return q
end
ns.questRecord = quest

-- Indexes, built once on first use: who starts / ends what, what follows what, titles.
local idx
local function index()
  if idx then return idx end
  idx = { startBy = {}, endBy = {}, nextOf = {}, title = {} }
  local function add(t, k, v) if k then t[k] = t[k] or {}; table.insert(t[k], v) end end
  for id, r in pairs(QD.q) do
    add(idx.startBy, r[8], id); add(idx.endBy, r[11], id)
    for _, p in ipairs(r[4] or {}) do add(idx.nextOf, p, id) end
    add(idx.title, (r[1] or ""):lower(), id)
  end
  for id, l in pairs(learned()) do
    if l.nid then add(idx.startBy, l.nid, id) end
    if l.after then add(idx.nextOf, l.after, id) end
    if l.t and not QD.q[id] then add(idx.title, l.t:lower(), id) end
  end
  return idx
end
local function resetIndex() idx = nil; cache = {} end

----------------------------------------------------------------------
-- You: finished quests, quest log, race, class, professions
----------------------------------------------------------------------

local doneSet = {}
local function loadDone()
  doneSet = {}
  if C_QuestLog and C_QuestLog.GetAllCompletedQuestIDs then
    for _, id in ipairs(call(C_QuestLog.GetAllCompletedQuestIDs) or {}) do doneSet[id] = true end
  elseif type(GetQuestsCompleted) == "function" then
    local t = {}
    local r = call(GetQuestsCompleted, t)
    for id, v in pairs(type(r) == "table" and r or t) do if v then doneSet[tonumber(id) or id] = true end end
  end
end

function ns.questDone(id)
  id = tonumber(id)
  if not id then return false end
  if doneSet[id] then return true end
  local v = (C_QuestLog and call(C_QuestLog.IsQuestFlaggedCompleted, id)) or call(IsQuestFlaggedCompleted, id)
  return v and true or false
end

local function inLog(id)
  for _, lq in ipairs((ns.char() or {}).quests or {}) do if lq.id == id then return lq end end
end

local function me()
  local c = ns.char() or {}
  local _, raceFile, raceID = call(UnitRace, "player")
  local _, classFile, classID = call(UnitClass, "player")
  raceID = tonumber(safe(raceID)) or RACE_FILES[safe(raceFile) or ""]
  classID = tonumber(safe(classID)) or CLASS_FILES[safe(classFile) or ""]
  return { level = tonumber(c.level) or tonumber(safe(call(UnitLevel, "player"))) or 1, raceID = raceID, classID = classID,
           faction = c.faction or safe(call(UnitFactionGroup, "player")), professions = c.professions or {} }
end
ns.chainMe = me

-- Race, class and faction only (not level or earlier quests). Returns ok, reason.
local function fits(q, who)
  who = who or me()
  if q.race and q.race > 0 and q.race ~= 255 then
    if who.raceID and who.raceID <= 8 then
      if not hasBit(q.race, who.raceID) then return false, raceText(q.race) end
    else   -- a race the Classic data doesn't know (new in Forever): go by faction
      local fmask = who.faction == "Alliance" and ALLIANCE or who.faction == "Horde" and HORDE or nil
      if fmask and q.race ~= fmask and (q.race == ALLIANCE or q.race == HORDE) then return false, raceText(q.race) end
    end
  end
  if q.class and q.class > 0 and who.classID and who.classID <= 11 and not hasBit(q.class, who.classID) then
    return false, classText(q.class)
  end
  local fac = q.start and q.start.fac
  if fac and who.faction and not q.race then
    if (fac == "A" and who.faction == "Horde") or (fac == "H" and who.faction == "Alliance") then
      return false, (fac == "A" and "Alliance" or "Horde") .. " quest giver"
    end
  end
  return true
end
ns.questFits = function(id) local q = quest(id); if not q then return nil end return fits(q) end

local function hasSkill(who, skillID)
  local want = QD.skills[skillID]
  if not want then return true end
  for _, p in ipairs(who.professions or {}) do if p.name and p.name:lower() == want:lower() then return true end end
  return false
end

----------------------------------------------------------------------
-- Text helpers
----------------------------------------------------------------------

function ns.questTitle(id)
  for _, lq in ipairs((ns.char() or {}).quests or {}) do   -- the game's own name wins (Forever renames some)
    if lq.id == id and lq.title then return lq.title end
  end
  local q = quest(id)
  return (q and q.title) or safe(C_QuestLog and call(C_QuestLog.GetTitleForQuestID, id)) or ("quest " .. tostring(id))
end

local function coords(p)
  if p and p.x and p.y then return string.format("%.1f, %.1f", p.x * 100, p.y * 100) end
end

-- "Marshal McBride, Elwynn Forest 48.9, 41.6" / "the item Bloodstained Note"
function ns.placeText(p)
  if not p then return "unknown (not in Waymark's data)" end
  if p.kind == "item" then return "the item " .. tostring(p.name or ("#" .. tostring(p.id))) .. " (drops or is found)" end
  local s = (p.kind == "obj" and "the " or "") .. tostring(p.name or "?")
  if p.zone then s = s .. ", " .. p.zone end
  local xy = coords(p)
  if xy then s = s .. " " .. xy end
  if p.seen then s = s .. (p.by and (" (seen by " .. p.by .. ")") or " (seen in Forever)") end
  return s
end

local function quoted(id) return "'" .. ns.questTitle(id) .. "'" end

local function orList(ids)
  local out = {}
  for _, id in ipairs(ids) do out[#out + 1] = quoted(id) end
  if #out <= 1 then return out[1] or "" end
  return table.concat(out, ", ", 1, #out - 1) .. " or " .. out[#out]
end

----------------------------------------------------------------------
-- Can you take it?
----------------------------------------------------------------------

-- Returns status, reasons, missing. status: "done", "log", "ready" (in log and complete),
-- "available", "locked" (later: level or earlier quest), "notforyou" (race/class/faction/profession).
function ns.canTake(id, who)
  local q = quest(id)
  who = who or me()
  if ns.questDone(id) then return "done", {} end
  local lq = inLog(id)
  if lq then return lq.complete and "ready" or "log", {} end
  if not q then return "unknown", { "Waymark has no data for this quest yet" } end
  local reasons, missing, status = {}, {}, "available"
  local ok, why = fits(q, who)
  if not ok then return "notforyou", { why } end
  if q.skill and not hasSkill(who, q.skill) then
    return "notforyou", { "needs " .. tostring(QD.skills[q.skill]) }
  end
  for _, x in ipairs(q.close or {}) do
    if x ~= id and ns.questDone(x) then return "notforyou", { "you did " .. quoted(x) .. " instead (you can only do one of them)" } end
  end
  if q.min and who.level < q.min then
    status = "locked"
    reasons[#reasons + 1] = string.format("needs level %d (you're %d)", q.min, who.level)
  end
  if #q.pre > 0 then
    local any = false
    for _, p in ipairs(q.pre) do if ns.questDone(p) then any = true end end
    if not any then
      status = "locked"
      local open = {}
      for _, p in ipairs(q.pre) do
        local pq = quest(p)
        if not pq or fits(pq, who) then open[#open + 1] = p end
      end
      if #open == 0 then open = q.pre end
      for _, p in ipairs(open) do missing[#missing + 1] = p end
      reasons[#reasons + 1] = "first finish " .. orList(open)
    end
  end
  if q.event then reasons[#reasons + 1] = "holiday quest: only while the event is on" end
  return status, reasons, missing
end

local STATUS_TEXT = { done = "done", log = "in your quest log", ready = "ready to turn in", available = "you can take it now",
                      locked = "not yet", notforyou = "not for you", unknown = "unknown" }
local STATUS_COLOR = { done = "teal", log = "amber", ready = "gold", available = "white", locked = "grey", notforyou = "red", unknown = "grey" }
ns.CHAIN_STATUS = STATUS_TEXT

local function paint(status, text) return (C[STATUS_COLOR[status] or "white"] or "") .. text .. (C.r or "") end

----------------------------------------------------------------------
-- Chains
----------------------------------------------------------------------

local function preferred(list, who, seen)
  local best, bestScore
  for _, id in ipairs(list or {}) do
    if not seen[id] then
      local q = quest(id)
      local score = 0
      if ns.questDone(id) then score = score + 8 end
      if inLog(id) then score = score + 6 end
      if q and fits(q, who) then score = score + 4 end
      if q and not q.forever then score = score + 1 end
      if not bestScore or score > bestScore then best, bestScore = id, score end
    end
  end
  return best
end

local function followUps(id)
  local out, seen = {}, {}
  for _, n in ipairs(index().nextOf[id] or {}) do if not seen[n] and n ~= id then seen[n] = true; out[#out + 1] = n end end
  table.sort(out)
  return out
end
ns.questFollowUps = followUps

-- Letters and "report to" quests that send you to this quest's giver without being required.
function ns.breadcrumbsTo(id)
  local q = quest(id)
  local out = {}
  if not q or not q.start or q.start.kind ~= "npc" or not q.start.id then return out end
  local pre = {}   -- every quest before this one in its chain is required, not a breadcrumb
  local todo = { id }
  for _ = 1, 60 do
    local cur = table.remove(todo)
    if not cur then break end
    local cq = quest(cur)
    for _, p in ipairs((cq and cq.pre) or {}) do if not pre[p] then pre[p] = true; todo[#todo + 1] = p end end
  end
  for _, a in ipairs(index().endBy[q.start.id] or {}) do
    local r = QD.q[a]
    if a ~= id and not pre[a] and r and r[16] and r[8] ~= r[11] and (not q.min or not r[2] or r[2] >= q.min - 4) then
      out[#out + 1] = a
    end
  end
  table.sort(out)
  return out
end

-- Where a talk-only quest leads (the quests its last NPC gives that don't require it).
function ns.leadsTo(id)
  local r = QD.q[id]
  local out = {}
  if not r or not r[16] or not r[11] or r[8] == r[11] then return out end
  for _, b in ipairs(index().startBy[r[11]] or {}) do
    local rb = QD.q[b]
    local needs = false
    for _, p in ipairs((rb and rb[4]) or {}) do if p == id then needs = true end end
    if b ~= id and rb and not needs and #(rb[4] or {}) == 0 and (not rb[3] or not r[2] or rb[3] <= r[2] + 4)
       and (not rb[2] or not r[2] or rb[2] >= r[2]) and fits(quest(b)) then
      out[#out + 1] = b
    end
  end
  table.sort(out)
  return out
end

-- The chain a quest belongs to: steps (oldest first), the position of `id`, other branches.
function ns.chainOf(id, who)
  id = tonumber(id)
  who = who or me()
  local seen, steps = { [id] = true }, { id }
  local cur = id
  for _ = 1, 40 do
    local q = quest(cur)
    local p = q and preferred(q.pre, who, seen)
    if not p then break end
    seen[p] = true
    table.insert(steps, 1, p)
    cur = p
  end
  local pos = #steps
  local branches = {}
  cur = id
  for _ = 1, 40 do
    local nexts = followUps(cur)
    local n = preferred(nexts, who, seen)
    if not n then break end
    for _, other in ipairs(nexts) do
      if other ~= n and not seen[other] then branches[#branches + 1] = { after = cur, id = other } end
    end
    seen[n] = true
    steps[#steps + 1] = n
    cur = n
  end
  return { steps = steps, pos = pos, branches = branches, root = steps[1], last = steps[#steps], id = id }
end

-- Where you are in a chain: first step not done.
function ns.chainProgress(ch, who)
  who = who or me()
  local done, current = 0, nil
  for i, s in ipairs(ch.steps) do
    local st = ns.canTake(s, who)
    if st == "done" then done = done + 1 elseif not current then current = i end
  end
  return done, current
end

----------------------------------------------------------------------
-- Finding a quest by name or ID
----------------------------------------------------------------------

function ns.findQuest(text)
  text = (text or ""):gsub("^%s+", ""):gsub("%s+$", ""):gsub("^['\"]", ""):gsub("['\"]$", "")
  if text == "" then return nil end
  local n = tonumber(text) or tonumber(text:match("quest:(%d+)"))
  if n then return n end
  local low, who = text:lower(), me()
  for _, lq in ipairs((ns.char() or {}).quests or {}) do
    if lq.title and lq.title:lower() == low then return lq.id end
  end
  local exact = index().title[low]
  if exact then
    local seen = {}
    return preferred(exact, who, seen) or exact[1]
  end
  local hits = {}
  for t, list in pairs(index().title) do
    if t:find(low, 1, true) then for _, id in ipairs(list) do hits[#hits + 1] = id end end
  end
  table.sort(hits)
  return preferred(hits, who, {}) , hits
end

----------------------------------------------------------------------
-- The chain card and chat lines
----------------------------------------------------------------------

local function lvlText(q)
  if not q then return "" end
  if q.lvl and q.min and q.min ~= q.lvl then return string.format(" (level %d, from %d)", q.lvl, q.min) end
  if q.lvl then return string.format(" (level %d)", q.lvl) end
  return ""
end

-- XP Guard: quests far below you give little XP.
local function greyNote(q, who)
  if q and q.lvl and ns.greyLevel and q.lvl <= ns.greyLevel(who.level) then return " - grey to you: little XP" end
  return ""
end

-- All the facts about one quest, as lines.
function ns.questFacts(id, who)
  who = who or me()
  local q = quest(id)
  local lines = {}
  if not q then return { "Waymark has no data for quest " .. tostring(id) .. " yet. Take it once and Waymark learns where it starts." } end
  local status, reasons = ns.canTake(id, who)
  lines[#lines + 1] = paint(status, STATUS_TEXT[status]) .. ((#reasons > 0) and (": " .. table.concat(reasons, "; ")) or "")
  if q.lvl or q.min then lines[#lines + 1] = string.format("Level %s, you can take it from level %s", tostring(q.lvl or "?"), tostring(q.min or "?")) .. greyNote(q, who) end
  local req = {}
  if raceText(q.race) then req[#req + 1] = raceText(q.race) end
  if classText(q.class) then req[#req + 1] = classText(q.class) end
  if q.skill and QD.skills[q.skill] then req[#req + 1] = "needs " .. QD.skills[q.skill] end
  if #req > 0 then lines[#lines + 1] = "Who: " .. table.concat(req, ", ") end
  lines[#lines + 1] = "Starts: " .. ns.placeText(q.start)
  if q.changed and q.classicStart then lines[#lines + 1] = C.grey .. "  (in Classic: " .. ns.placeText(q.classicStart) .. ". Forever changed it.)" .. C.r end
  if q.finish then lines[#lines + 1] = "Turn in: " .. ns.placeText(q.finish) end
  if #q.items > 0 then lines[#lines + 1] = "Items: " .. table.concat(q.items, ", ") end
  if #q.pre > 0 then lines[#lines + 1] = "Before it: " .. orList(q.pre) .. (q.learnedPre and " (as you saw in game)" or "") end
  local bc = ns.breadcrumbsTo(id)
  if #bc > 0 then lines[#lines + 1] = "Led here by (optional): " .. orList(bc) end
  local lt = ns.leadsTo(id)
  if #lt > 0 then
    local t = {}
    for i = 1, math.min(4, #lt) do t[#t + 1] = quoted(lt[i]) end
    lines[#lines + 1] = "Leads you to: " .. table.concat(t, ", ") .. (#lt > 4 and (" +" .. (#lt - 4) .. " more") or "")
  end
  local nx = followUps(id)
  if #nx > 0 then
    local t = {}
    for _, n in ipairs(nx) do t[#t + 1] = quoted(n) end
    lines[#lines + 1] = "Opens: " .. table.concat(t, ", ")
  end
  if #q.close > 0 then
    local t = {}
    for _, x in ipairs(q.close) do if x ~= id then t[#t + 1] = quoted(x) end end
    if #t > 0 then lines[#lines + 1] = "Only one of: this or " .. table.concat(t, ", ") end
  end
  if q.forever then lines[#lines + 1] = C.grey .. "Not in the Classic data: new or changed in Forever. Waymark knows what you saw." .. C.r end
  return lines
end

function ns.chainLines(id, who)
  who = who or me()
  local ch = ns.chainOf(id, who)
  local done, current = ns.chainProgress(ch, who)
  local lines = {}
  if #ch.steps > 1 then
    lines[#lines + 1] = string.format("%sStep %d of %d%s. Done %d of %d.", C.amber or "", ch.pos, #ch.steps, C.r or "", done, #ch.steps)
    local bc = ns.breadcrumbsTo(ch.root)
    if #bc > 0 then lines[#lines + 1] = C.grey .. "Optional way in: " .. orList(bc) .. C.r end
    for i, s in ipairs(ch.steps) do
      local q = quest(s)
      local st, why = ns.canTake(s, who)
      local mark = (i == current) and ">> " or "   "
      local line = string.format("%s%d. %s%s - %s", mark, i, ns.questTitle(s), lvlText(q), paint(st, STATUS_TEXT[st]))
      if s == id then line = line .. (C.gold or "") .. "  (this one)" .. (C.r or "") end
      lines[#lines + 1] = line
      if i == current and st ~= "log" and st ~= "ready" then
        lines[#lines + 1] = "      starts: " .. ns.placeText(q and q.start) .. greyNote(q, who)
        if #why > 0 then lines[#lines + 1] = "      " .. table.concat(why, "; ") end
      elseif i == current and st == "ready" and q and q.finish then
        lines[#lines + 1] = "      turn in: " .. ns.placeText(q.finish)
      elseif i == current and st == "log" then
        for _, o in ipairs((inLog(s) or {}).objectives or {}) do
          if o.text then lines[#lines + 1] = "      " .. (o.done and (C.teal .. o.text .. C.r) or o.text) end
        end
      end
    end
    if done == #ch.steps then lines[#lines + 1] = C.teal .. "Chain complete." .. C.r end
    if #ch.branches > 0 then
      local t = {}
      for _, b in ipairs(ch.branches) do t[#t + 1] = quoted(b.id) .. " after " .. quoted(b.after) end
      lines[#lines + 1] = C.grey .. "Also opens: " .. table.concat(t, ", ", 1, math.min(4, #t)) .. C.r
    end
    lines[#lines + 1] = " "
  end
  lines[#lines + 1] = C.amber .. ns.questTitle(id) .. C.r
  for _, l in ipairs(ns.questFacts(id, who)) do lines[#lines + 1] = l end
  return lines, ch
end

local pinned   -- the quest you last looked up: its next step gets a map pin

function ns.showChain(id)
  local who = me()
  local lines, ch = ns.chainLines(id, who)
  local title = #ch.steps > 1 and ("Quest chain: " .. ns.questTitle(ch.root)) or ("Quest: " .. ns.questTitle(id))
  pinned = id
  if ns.showCard then
    ns.showCard("chain", title, table.concat(lines, "\n"),
      { style = "brief", point = { "CENTER", 260, 60 }, foot = "Classic data (pfQuest) + what you saw in Forever. /wm chains: all your chains." })
  end
  local _, current = ns.chainProgress(ch, who)
  if #ch.steps > 1 then
    say(string.format("%s: step %d of %d. %s", ns.questTitle(ch.root), ch.pos, #ch.steps,
      current and ("Next: " .. ns.questTitle(ch.steps[current]) .. " (" .. STATUS_TEXT[ns.canTake(ch.steps[current], who)] .. ")") or "chain complete."))
  else
    local st, why = ns.canTake(id, who)
    say(ns.questTitle(id) .. ": " .. STATUS_TEXT[st] .. ((#why > 0) and (", " .. table.concat(why, "; ")) or "") .. ". Starts: " .. ns.placeText((quest(id) or {}).start))
  end
  if ns.refreshPins then ns.refreshPins() end
end

-- One chain's state for you: current step, a one-letter status, steps done, total.
-- l = in log, r = ready to turn in, a = can take it, w = not yet, x = not for you, d = chain done
local CODE = { log = "l", ready = "r", available = "a", locked = "w", notforyou = "x", unknown = "w", done = "d" }
function ns.statusCode(st) return CODE[st] or "w" end
function ns.chainState(rootOrStep, who)
  who = who or me()
  local ch = ns.chainOf(rootOrStep, who)
  local done, cur = ns.chainProgress(ch, who)
  if not cur then return { root = ch.root, cur = ch.last, code = "d", done = done, total = #ch.steps, ch = ch } end
  local st = ns.canTake(ch.steps[cur], who)
  return { root = ch.root, cur = ch.steps[cur], code = CODE[st] or "w", done = done, total = #ch.steps, pos = cur, ch = ch }
end

-- Chains you're on: one entry per chain (quests in your log), and its next step.
function ns.myChains(who)
  who = who or me()
  local out, seenRoot = {}, {}
  for _, lq in ipairs((ns.char() or {}).quests or {}) do
    if lq.id and quest(lq.id) then
      local ch = ns.chainOf(lq.id, who)
      if #ch.steps > 1 and not seenRoot[ch.root .. ":" .. ch.last] then
        seenRoot[ch.root .. ":" .. ch.last] = true
        local done = ns.chainProgress(ch, who)
        local nextID = ch.steps[ch.pos + 1]
        out[#out + 1] = { ch = ch, id = lq.id, done = done, total = #ch.steps, pos = ch.pos, complete = lq.complete,
                          nextID = nextID }
      end
    end
  end
  return out
end

-- Quests you can take in a zone that still give you XP (by map ID), chain steps first.
function ns.questsHere(mapID, who, limit)
  who = who or me()
  local out = {}
  local grey = ns.greyLevel and ns.greyLevel(who.level) or 0
  for id, r in pairs(QD.q) do
    local npc = r[8] and QD.npc[r[8]]
    if npc and AREA_MAP[npc[2]] == mapID and (not r[2] or r[2] > grey) and (not r[3] or r[3] <= who.level) and not r[15] then
      if ns.canTake(id, who) == "available" then
        out[#out + 1] = { id = id, lvl = r[2] or 0, chain = (#(r[4] or {}) > 0 or #followUps(id) > 0) }
      end
    end
  end
  table.sort(out, function(a, b)
    if a.chain ~= b.chain then return a.chain end
    if a.lvl ~= b.lvl then return a.lvl > b.lvl end
    return a.id < b.id
  end)
  while limit and #out > limit do table.remove(out) end
  return out
end

----------------------------------------------------------------------
-- Map pins: the next step of your chains, turn-ins, and your phone plan's quests
----------------------------------------------------------------------

local ICON_START, ICON_END = "Interface\\GossipFrame\\AvailableQuestIcon", "Interface\\GossipFrame\\ActiveQuestIcon"

local function pinAt(list, p, label, icon, key, lines)
  if not p or not p.mapID or not p.x or not p.y then return end
  for _, e in ipairs(list) do if e.id == key then return end end
  list[#list + 1] = { id = key, mapID = p.mapID, x = p.x, y = p.y, zone = p.zone, label = label, icon = icon, lines = lines, chain = true }
end

function ns.chainPins()
  if not ns.setting("chains") or not ns.setting("chainPins") then return {} end
  local list, who = {}, me()
  for _, e in ipairs(ns.myChains(who)) do
    local q = quest(e.id)
    if e.complete and q and q.finish then
      pinAt(list, q.finish, "Turn in: " .. ns.questTitle(e.id), ICON_END, "end" .. e.id, { "step " .. e.pos .. " of " .. e.total })
    end
    if e.nextID and not inLog(e.nextID) and not ns.questDone(e.nextID) then
      local nq = quest(e.nextID)
      pinAt(list, nq and nq.start, "Next: " .. ns.questTitle(e.nextID), ICON_START, "start" .. e.nextID,
        { "step " .. (e.pos + 1) .. " of " .. e.total .. " after " .. ns.questTitle(e.id) .. lvlText(nq) })
    end
  end
  -- quests on your phone plan
  local c = ns.char()
  if ns.planFor then
    for _, pq in ipairs(ns.planFor(c and c.name).quests) do
      local id = pq.questID or ns.findQuest(pq.title)
      if id and not (ns.planDone and ns.planDone(pq.id)) then
        local st, _, missing = ns.canTake(id, who)
        if st == "available" then
          pinAt(list, (quest(id) or {}).start, "Plan: " .. ns.questTitle(id), ICON_START, "start" .. id, { "from your phone plan" })
        elseif st == "locked" and missing and missing[1] and ns.canTake(missing[1], who) == "available" then
          pinAt(list, (quest(missing[1]) or {}).start, "Plan: " .. ns.questTitle(missing[1]), ICON_START, "start" .. missing[1],
            { "needed first for " .. ns.questTitle(id) })
        end
      end
    end
  end
  -- the quest you looked up last
  if pinned then
    local ch = ns.chainOf(pinned, who)
    local _, cur = ns.chainProgress(ch, who)
    local s = cur and ch.steps[cur]
    if s and ns.canTake(s, who) == "available" then
      pinAt(list, (quest(s) or {}).start, "Chain: " .. ns.questTitle(s), ICON_START, "start" .. s, { "you looked this chain up" })
    end
  end
  while #list > 15 do table.remove(list) end
  return list
end
ns.pinProviders = ns.pinProviders or {}
table.insert(ns.pinProviders, ns.chainPins)

----------------------------------------------------------------------
-- Tooltip lines on quest givers
----------------------------------------------------------------------

function ns.chainTooltipLines(unit)
  if not ns.setting("chains") or not ns.setting("chainTooltip") or not unit then return {} end
  if call(UnitIsPlayer, unit) then return {} end
  local nid = npcIDFromGUID(safe(call(UnitGUID, unit)))
  if not nid then return {} end
  local who, out = me(), {}
  local ix = index()
  for _, id in ipairs(ix.startBy[nid] or {}) do
    local st, why = ns.canTake(id, who)
    if st == "available" or st == "locked" then
      local ch = ns.chainOf(id, who)
      local where = #ch.steps > 1 and string.format(" (chain step %d of %d)", ch.pos, #ch.steps) or ""
      out[#out + 1] = (st == "available" and "Quest: " or "Later: ") .. ns.questTitle(id) .. where .. (st == "locked" and (" - " .. table.concat(why, "; ")) or "")
    end
  end
  for _, id in ipairs(ix.endBy[nid] or {}) do
    local lq = inLog(id)
    if lq then out[#out + 1] = "Turn in: " .. ns.questTitle(id) .. (lq.complete and " (ready)" or "") end
  end
  while #out > 4 do table.remove(out) end
  return out
end

local function tooltipHook(tip, unit)
  for _, l in ipairs(ns.chainTooltipLines(unit)) do tip:AddLine("Waymark: " .. l, 0.95, 0.66, 0.23, true) end
end

if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
  pcall(TooltipDataProcessor.AddTooltipPostCall, Enum.TooltipDataType.Unit, function(tip)
    if tip ~= GameTooltip then return end
    local _, unit = call(tip.GetUnit, tip)
    pcall(tooltipHook, tip, unit)
  end)
elseif GameTooltip and GameTooltip.HookScript then
  pcall(GameTooltip.HookScript, GameTooltip, "OnTooltipSetUnit", function(tip)
    local _, unit = tip:GetUnit()
    pcall(tooltipHook, tip, unit)
  end)
end

----------------------------------------------------------------------
-- Learning what you see, and chat lines when you take or finish a step
----------------------------------------------------------------------

local lastTurnIn   -- { id, nid, t }
local lastAccepted

local function questNPC()
  for _, u in ipairs({ "questnpc", "npc" }) do
    if call(UnitExists, u) and not call(UnitIsPlayer, u) then
      return safe(call(UnitName, u)), npcIDFromGUID(safe(call(UnitGUID, u)))
    end
  end
end

local function currentQuestID()
  return tonumber(safe(call(GetQuestID)))
end

ns.on("QUEST_DETAIL", function()
  if not ns.setting("chains") then return end
  local id = currentQuestID()
  if not id then return end
  local name, nid = questNPC()
  if not name then return end   -- a quest from an item: nothing to learn about a giver
  local mapID, x, y = ns.currentMap()
  local L = learned()
  local e = L[id] or {}
  e.t = safe(call(GetTitleText)) or e.t
  e.npc, e.nid, e.mapID, e.x, e.y, e.zone = name, nid, mapID, x, y, safe(call(GetRealZoneText))
  e.seen = time()
  if lastTurnIn and lastTurnIn.nid and lastTurnIn.nid == nid and time() - lastTurnIn.t <= 15 and lastTurnIn.id ~= id then
    local r = QD.q[id]
    local known = false
    for _, p in ipairs((r and r[4]) or {}) do if p == lastTurnIn.id then known = true end end
    if not known and not r then e.after = lastTurnIn.id end   -- only for quests the Classic data doesn't have
  end
  L[id] = e
  if ns.onGiverLearned then pcall(ns.onGiverLearned, id, e) end
  local n = 0
  for _ in pairs(L) do n = n + 1 end
  if n > 3000 then   -- keep the oldest out
    local oldK, oldT
    for k, v in pairs(L) do if not oldT or (v.seen or 0) < oldT then oldK, oldT = k, v.seen or 0 end end
    if oldK then L[oldK] = nil end
  end
  resetIndex()
end)

ns.on("QUEST_COMPLETE", function()
  if not ns.setting("chains") then return end
  local id = currentQuestID()
  local name, nid = questNPC()
  if not id or not name then return end
  local L = learned()
  local e = L[id] or {}
  local mapID, x, y = ns.currentMap()
  e.endNpc, e.endNid, e.endMap, e.endX, e.endY, e.endZone = name, nid, mapID, x, y, safe(call(GetRealZoneText))
  e.t = e.t or safe(call(GetTitleText))
  e.seen = e.seen or time()
  L[id] = e
  lastTurnIn = { id = id, nid = nid, t = time() }
  cache[id] = nil
end)

ns.on("QUEST_ACCEPTED", function(...)
  local id = tonumber(safe(select(select("#", ...), ...)))
  if not id then return end
  lastAccepted = id
  if not (ns.setting("chains") and ns.setting("chainChat")) then return end
  local who = me()
  local ch = ns.chainOf(id, who)
  if #ch.steps > 1 then
    say(string.format("quest chain: %s is step %d of %d (%s). /wm chain shows it.", ns.questTitle(id), ch.pos, #ch.steps,
      ns.questTitle(ch.root) == ns.questTitle(id) and "the first" or ("starts with " .. ns.questTitle(ch.root))))
  end
  for _, b in ipairs(ns.leadsTo(id)) do
    if ns.questDone(b) then
      say(string.format("%s only sends you to %s, which you already did.", ns.questTitle(id), ns.questTitle(b)))
    end
  end
end)

ns.on("QUEST_TURNED_IN", function(questID)
  local id = tonumber(safe(questID))
  if not id then return end
  doneSet[id] = true
  if lastTurnIn and lastTurnIn.id == id then lastTurnIn.t = time() else lastTurnIn = { id = id, t = time() } end
  if not (ns.setting("chains") and ns.setting("chainChat")) then return end
  local who = me()
  local ch = ns.chainOf(id, who)
  local nexts = followUps(id)
  if #ch.steps > 1 then
    local nx = ch.steps[ch.pos + 1]
    if not nx then
      say(string.format("quest chain %s complete (%d steps).", ns.questTitle(ch.root), #ch.steps))
    else
      local q = quest(nx)
      local st, why = ns.canTake(nx, who)
      say(string.format("quest chain: step %d of %d done. Next: %s%s, %s%s.", ch.pos, #ch.steps, ns.questTitle(nx), lvlText(q),
        ns.placeText(q and q.start), st == "locked" and (" (" .. table.concat(why, "; ") .. ")") or ""))
    end
  end
  local others = {}
  for _, n in ipairs(nexts) do if n ~= ch.steps[ch.pos + 1] and ns.canTake(n, who) == "available" then others[#others + 1] = ns.questTitle(n) end end
  if #others > 0 then say("also open now: " .. table.concat(others, ", ") .. ".") end
  ns.after(1, function() if ns.refreshPins then ns.refreshPins() end end)
end)

-- Quests in your log: remember the level the game shows (Forever changes some).
ns.on("QUEST_LOG_UPDATE", function()
  if not ns.setting("chains") then return end
  local L = learned()
  for _, lq in ipairs((ns.char() or {}).quests or {}) do
    local r = lq.id and QD.q[lq.id]
    if lq.id and type(lq.level) == "number" and lq.level > 0 and (not r or r[2] ~= lq.level) then
      L[lq.id] = L[lq.id] or { seen = time() }
      if L[lq.id].lvl ~= lq.level then L[lq.id].lvl = lq.level; cache[lq.id] = nil end
    end
  end
end)

-- A quest giver another Waymark player saw (party sharing). Never overwrites what you saw yourself.
function ns.learnGiver(id, from, npc, nid, mapID, x, y, zone, title)
  id = tonumber(id)
  if not id or not npc or npc == "" then return false end
  local L = learned()
  local e = L[id] or {}
  if e.npc and not e.by then return false end
  e.npc, e.nid, e.mapID, e.x, e.y, e.zone, e.by = npc, tonumber(nid), tonumber(mapID), tonumber(x), tonumber(y), zone, from
  e.t = e.t or ((title and title ~= "") and title or nil)
  e.seen = e.seen or time()
  L[id] = e
  resetIndex()
  return true
end
ns.chainLearned = learned
ns.chainResetIndex = resetIndex

ns.on("PLAYER_LOGIN", function()
  loadDone()
  ns.after(5, loadDone)   -- the list can arrive a little after login
end)

----------------------------------------------------------------------
-- Phone: your chains and the plan's quests, saved for the Waymark app
----------------------------------------------------------------------

function ns.chainSnapshot()
  local c = ns.char()
  if not c then return end
  if not ns.setting("chains") then c.chains = nil return end
  local who, list = me(), {}
  local function entry(id, planned)
    local q = quest(id)
    if not q then return end
    local ch = ns.chainOf(id, who)
    local done = ns.chainProgress(ch, who)
    local st, why, missing = ns.canTake(id, who)
    local e = { id = id, title = ns.questTitle(id), status = st, why = (#why > 0) and table.concat(why, "; ") or nil,
                step = ch.pos, total = #ch.steps, done = done, chain = #ch.steps > 1 and ns.questTitle(ch.root) or nil,
                start = ns.placeText(q.start), planned = planned or nil, level = q.lvl, min = q.min }
    local nx = ch.steps[ch.pos + 1]   -- the step after this one
    if nx then
      local nq = quest(nx)
      e.next = { id = nx, title = ns.questTitle(nx), status = (ns.canTake(nx, who)), start = ns.placeText(nq and nq.start), min = nq and nq.min }
    end
    -- party members' place in this chain (from their Waymark), for the phone
    for name, pc in pairs(ns.partyChains and ns.partyChains() or {}) do
      local ps = pc.chains[ch.root]
      if ps then
        e.party = e.party or {}
        e.party[#e.party + 1] = { name = name, step = (ps.done or 0) + 1, total = ps.total, quest = ns.questTitle(ps.cur),
                                  status = ns.CHAIN_CODE_TEXT and ns.CHAIN_CODE_TEXT[ps.code] or ps.code }
      end
    end
    if missing and missing[1] then
      local mq = quest(missing[1])
      e.needs = { id = missing[1], title = ns.questTitle(missing[1]), start = ns.placeText(mq and mq.start) }
    end
    list[#list + 1] = e
  end
  if ns.planFor then
    for _, pq in ipairs(ns.planFor(c.name).quests) do
      local id = pq.questID or ns.findQuest(pq.title)
      if id then entry(id, pq.id) end
    end
  end
  for _, e in ipairs(ns.myChains(who)) do
    local dup = false
    for _, x in ipairs(list) do if x.id == e.id then dup = true end end
    if not dup and #list < 30 then entry(e.id) end
  end
  c.chains = list
  local n = 0
  for _ in pairs(doneSet) do n = n + 1 end
  c.questsDoneCount = n
end
ns.on("PLAYER_LOGOUT", function() pcall(ns.chainSnapshot) end)

----------------------------------------------------------------------
-- Login Brief
----------------------------------------------------------------------

if ns.briefSection then
  ns.briefSection(function(c)
    if not ns.setting("chains") then return end
    local lines, who = {}, me()
    for _, e in ipairs(ns.myChains(who)) do
      local nx = e.nextID
      if e.complete then
        lines[#lines + 1] = string.format("%s: turn in step %d of %d", ns.questTitle(e.ch.root), e.pos, e.total)
      elseif nx then
        lines[#lines + 1] = string.format("%s: step %d of %d, then %s", ns.questTitle(e.ch.root), e.pos, e.total, ns.questTitle(nx))
      end
    end
    return "Quest chains", lines
  end)
end

----------------------------------------------------------------------
-- Commands
----------------------------------------------------------------------

local function selectedQuest()
  if C_QuestLog and C_QuestLog.GetSelectedQuest then
    local id = tonumber(safe(call(C_QuestLog.GetSelectedQuest)))
    if id and id > 0 then return id end
  end
  if type(GetQuestLogSelection) == "function" then
    local i = call(GetQuestLogSelection)
    if i and i > 0 then
      local id = select(8, call(GetQuestLogTitle, i))
      if tonumber(id) then return tonumber(id) end
    end
  end
  return lastAccepted
end

local function resolve(rest)
  if not rest or rest:match("^%s*$") then return selectedQuest() end
  local id, hits = ns.findQuest(rest)
  if not id then return nil end
  if hits and #hits > 1 then
    local t = {}
    for i = 1, math.min(5, #hits) do t[#t + 1] = ns.questTitle(hits[i]) .. " (" .. hits[i] .. ")" end
    say("more than one quest matches: " .. table.concat(t, ", ") .. (#hits > 5 and ", ..." or "") .. ". Showing the best fit for you.")
  end
  return id
end

ns.command("chain", "quest chain, where it starts, what it needs: /waymark chain NAME (or the selected quest)", function(rest)
  if not ns.setting("chains") then say("Quest chains are off. Turn them on: /waymark options chains on") return end
  local id = resolve(rest)
  if not id then
    say("no quest found" .. ((rest and rest ~= "") and (" called \"" .. rest .. "\"") or ". Select one in your quest log, or type /waymark chain NAME") .. ".")
    return
  end
  if not quest(id) then
    say(ns.questTitle(id) .. ": Waymark has no data yet (new or changed in Forever). Talk to its quest giver once and Waymark learns it.")
    return
  end
  ns.showChain(id)
end)

ns.command("prereq", "can you take a quest? /waymark prereq NAME", function(rest)
  local id = resolve(rest)
  if not id or not quest(id) then say("no quest found. Try /waymark prereq The Defias Brotherhood") return end
  local st, why = ns.canTake(id)
  say(string.format("%s: %s%s.", ns.questTitle(id), STATUS_TEXT[st], (#why > 0) and (", " .. table.concat(why, "; ")) or ""))
  say("  starts: " .. ns.placeText(quest(id).start))
end)

ns.command("chains", "your quest chains and their next steps; /waymark chains here: quests to take in this zone", function(rest)
  if not ns.setting("chains") then say("Quest chains are off. Turn them on: /waymark options chains on") return end
  local who = me()
  if rest and rest:lower():match("^here") then
    local mapID = ns.currentMap()
    local list = ns.questsHere(mapID, who, 8)
    if #list == 0 then say("no quests left to take in this zone that still give you XP (by Waymark's data).") return end
    say("quests you can take in this zone (still give XP):")
    for _, e in ipairs(list) do
      say(string.format("  %s%s%s - %s", ns.questTitle(e.id), lvlText(quest(e.id)), e.chain and " [chain]" or "", ns.placeText(quest(e.id).start)))
    end
    return
  end
  local mine = ns.myChains(who)
  if #mine == 0 then say("none of the quests in your log is part of a chain Waymark knows. /waymark chains here lists quests in this zone.") return end
  for _, e in ipairs(mine) do
    local nx = e.nextID
    say(string.format("  %s: step %d of %d (%s)%s", ns.questTitle(e.ch.root), e.pos, e.total, ns.questTitle(e.id),
      nx and (", next " .. ns.questTitle(nx)) or ", last step"))
  end
  say("/waymark chain NAME shows one chain with where each step starts.")
end)
