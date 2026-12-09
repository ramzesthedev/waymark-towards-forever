--[[
  Waymark towards Forever (addon)
  Free and open source (MIT). Part of the Waymark towards Forever phone app.

  What it does:
    Keeps a small record of YOUR OWN character (level, zone, quest log,
    gold, gear, professions, deaths) in this addon's SavedVariables file.
    The Waymark PC uploader reads that file and sends it to your phone.

  What it never does:
    - no network access (WoW addons can't have any)
    - no combat log, no other players' data, no chat reading
    - no automation: it never clicks, moves, casts or buys anything
    - no ads, no paid features inside the game

  WoW writes SavedVariables to disk only when you log out or reload the UI.
  "/waymark sync" reloads the UI so your phone updates right away.

  Since 0.3.0 the other files add: Login Brief, XP Guard, phone plan,
  Mail Clock, Trade Shield, Verses of Azeroth. They share this file's
  helpers through the addon's private table "ns". Data the PC app prepares
  for the game (plan, hotfixes, your verses) arrives in Inbox.lua.
]]

local ADDON_NAME, ns = ...
ns = ns or {}
local VERSION = "0.7.0"
local SCHEMA = 4
local MAX_EVENTS = 200
local PREFIX = "|cffF2A93BWaymark|r: "

local db        -- WaymarkDB (account-wide SavedVariables)
local char      -- this character's entry in db.characters
local pendingQuestScan = false
local pendingSnapshot = false

----------------------------------------------------------------------
-- Helpers
----------------------------------------------------------------------

-- Forever hides some values from addons ("secret values"). Never store them.
local function isSecret(v)
  return type(issecretvalue) == "function" and issecretvalue(v) or false
end

local function safe(v)
  if v == nil or isSecret(v) then return nil end
  return v
end

local function unpackIfOk(ok, ...)
  if ok then return ... end
end

-- Calls an API that may not exist on this client, without raising errors.
local function call(fn, ...)
  if type(fn) ~= "function" then return nil end
  return unpackIfOk(pcall(fn, ...))
end

local function say(msg)
  if DEFAULT_CHAT_FRAME then DEFAULT_CHAT_FRAME:AddMessage(PREFIX .. msg) end
end

local function round(n, places)
  if type(n) ~= "number" then return nil end
  local m = 10 ^ (places or 0)
  return math.floor(n * m + 0.5) / m
end

----------------------------------------------------------------------
-- Character snapshot
----------------------------------------------------------------------

local readSavedInstances, readResets

local function currentMap()
  local mapID = C_Map and safe(call(C_Map.GetBestMapForUnit, "player")) or nil
  local x, y
  if mapID and C_Map.GetPlayerMapPosition then
    local pos = call(C_Map.GetPlayerMapPosition, mapID, "player")
    if pos and pos.GetXY then
      local px, py = call(pos.GetXY, pos)
      x, y = round(safe(px), 3), round(safe(py), 3)
    end
  end
  return mapID, x, y
end

local function freeBagSlots()
  local free = 0
  for bag = 0, 4 do
    local n
    if C_Container and C_Container.GetContainerNumFreeSlots then
      n = call(C_Container.GetContainerNumFreeSlots, bag)
    else
      n = call(GetContainerNumFreeSlots, bag)
    end
    free = free + (safe(n) or 0)
  end
  return free
end

local function readProfessions()
  local list = {}
  if type(GetProfessions) == "function" then
    local idx = { call(GetProfessions) }
    for i = 1, 6 do
      if idx[i] then
        local name, _, rank, maxRank = call(GetProfessionInfo, idx[i])
        if safe(name) then
          list[#list + 1] = { name = name, rank = safe(rank), max = safe(maxRank) }
        end
      end
    end
  end
  -- Classic-style clients list professions (and Cooking, First Aid, Fishing)
  -- as skill lines instead.
  if #list == 0 and type(GetNumSkillLines) == "function" then
    for i = 1, (call(GetNumSkillLines) or 0) do
      local name, isHeader, _, rank, _, _, maxRank = call(GetSkillLineInfo, i)
      if safe(name) and not isHeader and maxRank and maxRank > 1 then
        list[#list + 1] = { name = name, rank = safe(rank), max = safe(maxRank) }
      end
    end
  end
  return list
end

-- Equipped gear. Slot numbers are the same on every WoW client.
local SLOTS = {
  { 1, "head" }, { 2, "neck" }, { 3, "shoulder" }, { 15, "back" }, { 5, "chest" },
  { 4, "shirt" }, { 19, "tabard" }, { 9, "wrist" }, { 10, "hands" }, { 6, "waist" },
  { 7, "legs" }, { 8, "feet" }, { 11, "finger1" }, { 12, "finger2" },
  { 13, "trinket1" }, { 14, "trinket2" }, { 16, "mainhand" }, { 17, "offhand" }, { 18, "ranged" },
}

local function itemInfo(link)
  if C_Item and C_Item.GetItemInfo then return call(C_Item.GetItemInfo, link) end
  return call(GetItemInfo, link)
end

local function readGear()
  local gear, cur, max, lowest = {}, 0, 0, nil
  for _, s in ipairs(SLOTS) do
    local slot, key = s[1], s[2]
    local link = safe(call(GetInventoryItemLink, "player", slot))
    if type(link) == "string" then
      -- The name can be missing until the game has cached the item;
      -- the app then looks the item up by its ID.
      local name, _, quality, ilvl = itemInfo(link)
      local d, dMax = call(GetInventoryItemDurability, slot)
      d, dMax = safe(d), safe(dMax)
      if d and dMax and dMax > 0 then
        cur, max = cur + d, max + dMax
        local pct = math.floor(d / dMax * 100 + 0.5)
        if not lowest or pct < lowest then lowest = pct end
      end
      gear[#gear + 1] = {
        slot = key, id = tonumber(link:match("item:(%d+)")),
        name = safe(name), quality = safe(quality), ilvl = safe(ilvl),
        dur = d, durMax = dMax,
      }
    end
  end
  local avg = max > 0 and math.floor(cur / max * 100 + 0.5) or nil
  return gear, avg, lowest
end

local function readPet()
  if not call(UnitExists, "pet") then return nil end
  return {
    name = safe(call(UnitName, "pet")),
    level = safe(call(UnitLevel, "pet")),
    family = safe(call(UnitCreatureFamily, "pet")),
  }
end

-- Raid and dungeon lockouts of this character, with the time each resets.
readSavedInstances = function()
  local list, now = {}, time()
  for i = 1, (safe(call(GetNumSavedInstances)) or 0) do
    local name, _, reset, _, locked, extended, _, isRaid, maxPlayers, difficultyName = call(GetSavedInstanceInfo, i)
    name, reset = safe(name), safe(reset)
    if name and type(reset) == "number" and reset > 0 and locked then
      list[#list + 1] = { name = name, resetAt = now + reset, raid = isRaid and true or false,
                          size = safe(maxPlayers), difficulty = safe(difficultyName), extended = extended and true or false }
    end
  end
  return list
end

-- Weekly and daily reset times (absolute), when the client tells us.
readResets = function()
  if not db then return end
  local now = time()
  local wk = C_DateAndTime and safe(call(C_DateAndTime.GetSecondsUntilWeeklyReset))
  local dy = C_DateAndTime and safe(call(C_DateAndTime.GetSecondsUntilDailyReset)) or safe(call(GetQuestResetTime))
  db.resets = db.resets or {}
  if type(wk) == "number" and wk > 0 then db.resets.weekly = now + wk end
  if type(dy) == "number" and dy > 0 then db.resets.daily = now + dy end
  db.resets.at = now
end

local function snapshotCharacter()
  if not char then return end
  local className, classFile = call(UnitClass, "player")
  local raceName, raceFile = call(UnitRace, "player")
  local mapID, x, y = currentMap()
  local inInstance, instanceType = call(IsInInstance)

  char.name = safe(call(UnitName, "player")) or char.name
  char.className = safe(className)
  char.classFile = safe(classFile)
  char.race = safe(raceName)
  char.raceFile = safe(raceFile)
  char.faction = safe(call(UnitFactionGroup, "player"))
  char.level = safe(call(UnitLevel, "player"))
  char.xp = safe(call(UnitXP, "player"))
  char.xpMax = safe(call(UnitXPMax, "player"))
  char.rested = safe(call(GetXPExhaustion)) or 0
  char.money = safe(call(GetMoney))
  char.guild = safe(call(GetGuildInfo, "player"))
  char.zone = safe(call(GetRealZoneText))
  char.subzone = safe(call(GetSubZoneText))
  char.mapID = mapID
  char.x, char.y = x, y
  char.inInstance = inInstance and true or false
  char.instanceType = safe(instanceType)
  char.freeBagSlots = freeBagSlots()
  char.professions = readProfessions()
  char.gear, char.durabilityPct, char.durabilityLowest = readGear()
  char.hearth = safe(call(GetBindLocation))
  char.pet = readPet()
  -- For away alerts: rested XP grows 4x faster while resting (inn, city, camp).
  char.isResting = call(IsResting) and true or false
  char.maxLevel = safe(call(GetMaxPlayerLevel)) or MAX_PLAYER_LEVEL or 60
  char.saved = readSavedInstances()
  readResets()
  char.updatedAt = time()
end

----------------------------------------------------------------------
-- Quest log (with "how long since you made progress")
----------------------------------------------------------------------

local function readQuestLog()
  local quests = {}
  if C_QuestLog and C_QuestLog.GetNumQuestLogEntries and C_QuestLog.GetInfo then
    local n = call(C_QuestLog.GetNumQuestLogEntries) or 0
    for i = 1, n do
      local info = call(C_QuestLog.GetInfo, i)
      if info and not info.isHeader and not info.isHidden and info.questID then
        local q = {
          id = info.questID,
          title = safe(info.title),
          level = safe(info.level),
          complete = call(C_QuestLog.IsComplete, info.questID) and true or false,
          objectives = {},
        }
        local objs = call(C_QuestLog.GetQuestObjectives, info.questID)
        if type(objs) == "table" then
          for _, o in ipairs(objs) do
            q.objectives[#q.objectives + 1] = {
              text = safe(o.text), done = o.finished and true or false,
              have = safe(o.numFulfilled), need = safe(o.numRequired),
            }
          end
        end
        quests[#quests + 1] = q
      end
    end
  elseif type(GetNumQuestLogEntries) == "function" then
    -- Older Classic-style API, in case a client still uses it.
    local n = call(GetNumQuestLogEntries) or 0
    for i = 1, n do
      local title, level, _, isHeader, _, isComplete, _, questID = call(GetQuestLogTitle, i)
      if title and not isHeader then
        local q = { id = questID, title = safe(title), level = safe(level),
                    complete = (isComplete == 1), objectives = {} }
        for j = 1, (call(GetNumQuestLeaderBoards, i) or 0) do
          local text, _, finished = call(GetQuestLogLeaderBoard, j, i)
          q.objectives[#q.objectives + 1] = { text = safe(text), done = finished and true or false }
        end
        quests[#quests + 1] = q
      end
    end
  end
  return quests
end

local function progressSignature(q)
  local parts = { q.complete and "C" or "-" }
  for _, o in ipairs(q.objectives) do
    parts[#parts + 1] = tostring(o.have or "") .. "/" .. tostring(o.need or "") .. (o.done and "!" or "")
  end
  return table.concat(parts, ";")
end

local function addEvent(kind, extra)
  if not char then return end
  local mapID, x, y = currentMap()
  local e = {
    t = time(), type = kind,
    level = safe(call(UnitLevel, "player")),
    zone = safe(call(GetRealZoneText)),
    mapID = mapID, x = x, y = y,
  }
  if extra then for k, v in pairs(extra) do e[k] = v end end
  local list = char.events
  list[#list + 1] = e
  while #list > MAX_EVENTS do table.remove(list, 1) end
end

local function scanQuests()
  pendingQuestScan = false
  if not char then return end
  local now = time()
  local quests = readQuestLog()
  local seen = {}
  for _, q in ipairs(quests) do
    local key = tostring(q.id)
    seen[key] = true
    local track = char.questTimes[key]
    local sig = progressSignature(q)
    if not track then
      track = { acceptedAt = now, lastProgressAt = now, sig = sig }
      char.questTimes[key] = track
    elseif track.sig ~= sig then
      track.sig = sig
      track.lastProgressAt = now
    end
    q.acceptedAt = track.acceptedAt
    q.lastProgressAt = track.lastProgressAt
  end
  -- Quests that left the log were turned in or abandoned.
  for key in pairs(char.questTimes) do
    if not seen[key] then char.questTimes[key] = nil end
  end
  char.quests = quests
end

-- Gear and pet events can fire many times in a row; snapshot once.
local function queueSnapshot()
  if pendingSnapshot or not char then return end
  pendingSnapshot = true
  local function run() pendingSnapshot = false; snapshotCharacter() end
  if C_Timer and C_Timer.After then C_Timer.After(1, run) else run() end
end

local function queueQuestScan()
  if pendingQuestScan then return end
  pendingQuestScan = true
  if C_Timer and C_Timer.After then
    C_Timer.After(1, scanQuests)   -- QUEST_LOG_UPDATE fires in bursts
  else
    scanQuests()
  end
end

----------------------------------------------------------------------
-- Setup
----------------------------------------------------------------------

local function characterKey()
  local guid = safe(call(UnitGUID, "player"))
  if guid then return guid end
  local name = safe(call(UnitName, "player")) or "Unknown"
  local _, classFile = call(UnitClass, "player")
  return name .. ":" .. tostring(safe(classFile) or "?")
end

-- Player-changeable options (/waymark options).
local DEFAULTS = {
  brief = true,        -- Login Brief card
  xpguard = true,      -- XP Guard warnings and tooltip lines
  trade = true,        -- Trade Shield warnings
  giftGold = 10,       -- Trade Shield: gold from a stranger at or above this is "big"
  verses = true,       -- Verses of Azeroth
  pins = true,         -- phone map pins on the world map
  sounds = true,       -- a soft sound with Trade Shield warnings
  tradeConfirm = true, -- Trade Shield: risky trades need a second click on Trade
  tradeLock = 3,       -- Trade Shield: seconds Trade / COD pay stays locked after a risky change (0 = off)
  blockStrangers = false, -- Trade Shield: decline trades opened by strangers (not friends/guild/group/own)
  mailclock = true,    -- Mail Clock chat lines (letters are still tracked for your phone)
  minimap = true,      -- the Waymark button on the minimap
  -- 0.6.0
  people = true,       -- People Book: remember who you grouped with, notes, tooltip lines
  peopleEndorse = true,  -- People Book: ask to endorse your group after a dungeon run (positive only)
  peopleTell = true,   -- People Book: let the player you endorsed know (their Waymark only, never chat)
  peopleMet = true,    -- People Book: "you ran with them before" line when someone joins
  chronicle = true,    -- Chronicle: milestones of your journey
  chronicleShots = true, -- Chronicle: take a screenshot at big milestones (for the photo book)
  chronicleEvery = 5,  -- Chronicle: level screenshot every N levels (1 = every level)
  partners = true,     -- Quest partners: find nearby Waymark players with your quests
  partnersMode = "ask",  -- Quest partners: "ask" shows a team-up card, "list" only lists them
  partnersQuiet = 10,  -- Quest partners: minutes between team-up cards
  crew = true,         -- Leveling with friends
  crewGap = 3,         -- Leveling with friends: warn when this many levels ahead of the slowest friend
  crewLimit = true,    -- Leveling with friends: warn before anyone passes the 12-level dungeon XP limit
  crewTasks = true,    -- Leveling with friends: tasks for whoever gets ahead
  crowd = true,        -- Crowd map: count players seen nearby (numbers only, never names)
  market = true,       -- Market: prices for what you carry
  marketRecord = true, -- Market: remember prices you see when you search the auction house yourself
  marketSell = true,   -- Market: sell list in the Login Brief and at the auction house
  duels = true,        -- Ranked duels: record duels and agree a ruleset with the other player
  duelRuleset = "level", -- Ranked duels: the ruleset you offer ("open", "level", "bracket")
  -- 0.7.0
  chains = true,       -- Quest chains: prerequisites, where quests start, your place in the chain
  chainTooltip = true, -- Quest chains: lines on quest givers' tooltips
  chainPins = true,    -- Quest chains: next step, turn-ins and plan quests on the world map
  chainChat = true,    -- Quest chains: a chat line when you take or finish a chain step
  chainPanel = true,   -- Quest chains: the small panel with your chains (and your party's)
  chainParty = true,   -- Quest chains: share your place in each chain with your party's Waymark
  chainQuestView = true, -- Quest chains: the selected quest with every party member's progress and position
}

local function initDB()
  WaymarkDB = WaymarkDB or {}
  db = WaymarkDB
  db.schema = SCHEMA
  db.addonVersion = VERSION
  db.characters = db.characters or {}
  db.mail = db.mail or {}           -- Mail Clock: letters on their way
  db.ledger = db.ledger or {}       -- Trade Shield record: trades, letters, sales
  db.pins = db.pins or {}           -- map pins dropped in game (/waymark pin)
  db.planDone = db.planDone or {}   -- phone plan items you finished in game
  db.hotfixSeen = db.hotfixSeen or {}
  db.verses = db.verses or {}
  db.verses.found = db.verses.found or {}   -- verse id -> { t, char, zone }
  db.verses.solved = db.verses.solved or {} -- riddle id -> { t, char }
  db.settings = db.settings or {}
  for k, v in pairs(DEFAULTS) do
    if db.settings[k] == nil then db.settings[k] = v end
  end
  local version, build, _, interface = call(GetBuildInfo)
  db.client = { version = safe(version), build = safe(build), interface = safe(interface) }
end

local function initCharacter()
  local key = characterKey()
  db.characters[key] = db.characters[key] or {}
  char = db.characters[key]
  char.key = key
  char.events = char.events or {}
  char.questTimes = char.questTimes or {}
  char.quests = char.quests or {}
  char.auctions = char.auctions or {}
  char.visited = char.visited or {}
end

----------------------------------------------------------------------
-- Shared helpers for the other files (ns = this addon's private table)
----------------------------------------------------------------------

ns.VERSION, ns.PREFIX = VERSION, PREFIX
ns.DEFAULTS = DEFAULTS
ns.say, ns.call, ns.safe, ns.isSecret, ns.round = say, call, safe, isSecret, round
ns.currentMap, ns.addEvent = currentMap, addEvent
function ns.db() return db end
function ns.char() return char end
function ns.setting(k) return db and db.settings and db.settings[k] end

-- Change an option (from /waymark options or the options window) and tell whoever listens.
local settingListeners = {}
function ns.onSetting(fn) settingListeners[#settingListeners + 1] = fn end
function ns.setSetting(k, v)
  if not (db and db.settings) then return end
  db.settings[k] = v
  for _, fn in ipairs(settingListeners) do pcall(fn, k, v) end
end
function ns.inCombat() return (InCombatLockdown and InCombatLockdown()) or (call(UnitAffectingCombat, "player") and true) or false end

-- "Andrei", "Andrei-Ruleset" or "Andrei Stormvale" -> "andrei"
function ns.firstName(name)
  if type(name) ~= "string" then return nil end
  return (name:match("^([^%s%-]+)") or name):lower()
end

-- Characters on this WoW account (all share this SavedVariables file).
function ns.isOwnCharacter(name)
  local want = ns.firstName(name)
  if not want or not db then return false end
  for _, c in pairs(db.characters) do
    if ns.firstName(c.name) == want then return true end
  end
  return false
end

function ns.money(copper)
  copper = tonumber(copper) or 0
  local g, s, c = math.floor(copper / 10000), math.floor(copper / 100) % 100, copper % 100
  local parts = {}
  if g > 0 then parts[#parts + 1] = g .. "g" end
  if s > 0 then parts[#parts + 1] = s .. "s" end
  if c > 0 or #parts == 0 then parts[#parts + 1] = c .. "c" end
  return table.concat(parts, " ")
end

-- 3725 -> "1 h 2 min"
function ns.duration(sec)
  sec = math.max(0, math.floor(tonumber(sec) or 0))
  if sec < 60 then return "under a minute" end
  local d, h, m = math.floor(sec / 86400), math.floor(sec / 3600) % 24, math.floor(sec / 60) % 60
  if d > 0 then return d .. " d " .. h .. " h" end
  if h > 0 then return h .. " h " .. m .. " min" end
  return m .. " min"
end

function ns.clock(t)
  return (type(date) == "function" and date("%H:%M", t)) or tostring(t)
end

-- Record for Trade Shield (trades, letters, sales). Kept to the last 1500;
-- the PC app archives older ones, so an export can go back further.
local ledgerSeq = 0
function ns.ledger(entry)
  if not db then return end
  ledgerSeq = ledgerSeq + 1
  entry.t = entry.t or time()
  entry.id = entry.id or (entry.t .. "-" .. ledgerSeq)
  entry.char = entry.char or (char and char.name)
  entry.zone = entry.zone or safe(call(GetRealZoneText))
  db.ledger[#db.ledger + 1] = entry
  while #db.ledger > 1500 do table.remove(db.ledger, 1) end
  return entry
end

-- Other files add Login Brief sections: fn(char, now) -> title, { lines }
ns.briefSections = {}
function ns.briefSection(fn) ns.briefSections[#ns.briefSections + 1] = fn end

-- Data the PC app put in Inbox.lua (plan, hotfixes, your verses). Never nil.
function ns.inbox()
  return type(WaymarkInbox) == "table" and WaymarkInbox or {}
end

----------------------------------------------------------------------
-- Events: one frame; every file adds handlers with ns.on(event, fn)
----------------------------------------------------------------------

local frame = CreateFrame("Frame")
local handlers = {}
ns.frame = frame

function ns.on(event, fn)
  if not handlers[event] then
    handlers[event] = {}
    pcall(frame.RegisterEvent, frame, event)   -- skip events a client doesn't have
  end
  local list = handlers[event]
  list[#list + 1] = fn
end

frame:SetScript("OnEvent", function(_, event, ...)
  if not (char or event == "ADDON_LOADED" or event == "PLAYER_LOGIN") then return end
  for _, fn in ipairs(handlers[event] or {}) do
    local ok, err = pcall(fn, ...)
    if not ok and db and db.settings and db.settings.debug then say("error in " .. event .. ": " .. tostring(err)) end
  end
end)

-- After a delay, without C_Timer on very old clients.
function ns.after(sec, fn)
  if C_Timer and C_Timer.After then C_Timer.After(sec, fn) else fn() end
end

-- Calls fn after the original function runs (never changes what it does).
function ns.hook(tbl, name, fn)
  if type(tbl) == "string" then tbl, name, fn = _G, tbl, name end
  if type(tbl) == "table" and type(tbl[name]) == "function" and hooksecurefunc then
    pcall(hooksecurefunc, tbl, name, fn)
    return true
  end
  return false
end

----------------------------------------------------------------------
-- Slash commands (other files add theirs with ns.command)
----------------------------------------------------------------------

local commands, commandOrder = {}, {}
function ns.command(name, help, fn)
  commands[name] = fn
  if help then commandOrder[#commandOrder + 1] = { name, help } end
end

function ns.runCommand(name, rest)
  local fn = commands[name]
  if fn and char then fn(rest) end
end

local function printHelp()
  say("commands (/wm works too):")
  for _, c in ipairs(commandOrder) do say("  /waymark " .. c[1] .. " - " .. c[2]) end
end

ns.command("link CODE", "link this game account to your phone (code from the app)")
ns.command("sync", "save now and update your phone (reloads the UI)")
ns.command("status", "show what was last saved")

commands.link = function(rest)
  local code = (rest or ""):upper():gsub("%s", "")
  if not code:match("^[A-Z0-9][A-Z0-9%-]+$") or #code < 6 or #code > 12 then
    say("that code doesn't look right. Open the app: Journey > Live Sync > Connect PC addon.")
    return
  end
  db.link = { code = code, at = time() }
  say("linked with code " .. code .. ". Type /waymark sync to send your first update.")
end

ns.command("unlink", "stop linking to the app", function()
  db.link = nil
  say("unlinked. Your phone will stop receiving updates after the next save.")
end)

commands.sync = function()
  if InCombatLockdown and InCombatLockdown() then
    say("you're in combat. Try again when the fight is over.")
    return
  end
  snapshotCharacter()
  scanQuests()
  db.lastSaveAt = time()
  say("saving and updating your phone...")
  ReloadUI()
end

commands.status = function()
  snapshotCharacter()
  scanQuests()
  say(string.format("%s, level %s %s in %s. %d quests tracked, %d events stored.",
    tostring(char.name or "?"), tostring(char.level or "?"), tostring(char.className or ""),
    tostring(char.zone or "?"), #char.quests, #char.events))
  say(db.link and ("linked with code " .. db.link.code) or "not linked yet (/waymark link CODE)")
  local ib = ns.inbox()
  if ib.writtenAt then
    say("PC app data from " .. ns.duration(time() - ib.writtenAt) .. " ago (plan, hotfixes, verses).")
  else
    say("no data from the Waymark PC app yet. Start Waymark on your PC, then log in again or /reload.")
  end
end

local OPTION_HELP
OPTION_HELP = {
  brief = "Login Brief card", xpguard = "XP Guard", trade = "Trade Shield warnings",
  verses = "Verses of Azeroth", pins = "phone map pins on the world map", sounds = "warning sounds",
  giftGold = "gold from a stranger that counts as a big gift",
  tradeConfirm = "click Trade twice on risky trades", tradeLock = "seconds Trade or COD pay stays locked after a risky change",
  blockStrangers = "decline trades opened by strangers", mailclock = "Mail Clock messages in chat",
  minimap = "the Waymark button on the minimap",
  people = "People Book", peopleEndorse = "endorse your group after a run", peopleTell = "let endorsed players know",
  peopleMet = "'you ran with them before' lines", chronicle = "Chronicle", chronicleShots = "screenshots at big milestones",
  chronicleEvery = "level screenshot every N levels", partners = "Quest partners", partnersMode = "ask or list",
  partnersQuiet = "minutes between team-up cards", crew = "Leveling with friends", crewGap = "levels ahead before a warning",
  crewLimit = "warn before the 12-level XP limit", crewTasks = "tasks while you wait for friends", crowd = "Crowd map",
  market = "Market", marketRecord = "remember auction prices you see", marketSell = "sell list",
  duels = "Ranked duels", duelRuleset = "duel rules you offer (open, level, bracket)",
  chains = "Quest chains", chainTooltip = "quest lines on quest givers' tooltips", chainPins = "next chain step on the world map",
  chainChat = "chat line when you take or finish a chain step", chainPanel = "the Quest chains panel",
  chainParty = "share your place in each chain with your party",
  chainQuestView = "selected quest: every party member's progress and where they are",
}
ns.CHOICES = {
  partnersMode = { "ask", "list" },
  duelRuleset = { "open", "level", "bracket" },
}

ns.OPTION_HELP = OPTION_HELP

ns.command("options", "show or change options, e.g. /waymark options trade off", function(rest)
  local key, val = (rest or ""):match("^(%S*)%s*(%S*)")
  if key == "" then
    for k in pairs(DEFAULTS) do
      local v = db.settings[k]
      say(string.format("  %s = %s  (%s)", k, tostring(v), OPTION_HELP[k] or ""))
    end
    say("change one: /waymark options verses off   or   /waymark options giftGold 25")
    return
  end
  local match
  for k in pairs(DEFAULTS) do if k:lower() == key:lower() then match = k end end
  if not match then say("no option called " .. key .. ". Type /waymark options to see them.") return end
  if ns.CHOICES[match] then
    local pick
    for _, c in ipairs(ns.CHOICES[match]) do if c == val:lower() then pick = c end end
    if not pick then say("choose one of: " .. table.concat(ns.CHOICES[match], ", ")) return end
    ns.setSetting(match, pick)
  elseif type(DEFAULTS[match]) == "number" then
    local n = tonumber(val)
    if not n or n < 0 then say("give a number, e.g. /waymark options " .. match .. " 25") return end
    ns.setSetting(match, n)
  else
    local v = val:lower()
    if v == "on" or v == "1" or v == "true" then ns.setSetting(match, true)
    elseif v == "off" or v == "0" or v == "false" then ns.setSetting(match, false)
    else ns.setSetting(match, not db.settings[match]) end
  end
  say(match .. " is now " .. tostring(db.settings[match]) .. ".")
end)

ns.command("privacy", "what this addon stores", function()
  say("stores only YOUR characters: level, XP and rested XP, gold, zone and map position, quest log,")
  say("professions, equipped gear and durability, hearthstone, pet, free bag slots, guild name,")
  say("lockouts, auctions you posted, letters you sent (Mail Clock), level-up/death/quest times,")
  say("and Trade Shield's record of your own trades, letters and sales, which names the other player.")
  say("No chat, no combat log, nothing about other players except the name and gold/items of a")
  say("trade or letter you were part of. Nothing leaves your PC unless you link the Waymark PC app.")
end)

ns.command("wipe", "delete everything this addon stored", function()
  local keep = db and db.settings
  WaymarkDB = { schema = SCHEMA, addonVersion = VERSION, characters = {} }
  db = WaymarkDB
  initDB()
  if keep then db.settings = keep end
  initCharacter()
  say("all stored data deleted. It is removed from disk at your next logout or /reload.")
end)

local function handleSlash(msg)
  msg = msg or ""
  local cmd, rest = msg:match("^%s*(%S*)%s*(.-)%s*$")
  cmd = (cmd or ""):lower()
  if not db then return end
  if cmd == "" and ns.openOptions then ns.openOptions(); say("options window open. /waymark help lists the commands.") return end
  local fn = commands[cmd]
  if fn and cmd ~= "" then
    if not char and cmd ~= "wipe" then say("one moment, still loading.") return end
    fn(rest)
  else
    printHelp()
  end
end

SLASH_WAYMARK1 = "/waymark"
SLASH_WAYMARK2 = "/wm"
SlashCmdList.WAYMARK = handleSlash

----------------------------------------------------------------------
-- Core events
----------------------------------------------------------------------

ns.on("ADDON_LOADED", function(name)
  if name ~= ADDON_NAME then return end
  initDB()
end)

ns.on("PLAYER_LOGIN", function()
  if not db then initDB() end
  initCharacter()
  snapshotCharacter()
  scanQuests()
  addEvent("login")
  ns.loggedInAt = time()
  if db.link then
    say("linked to your phone. /waymark sync sends an update now.")
  else
    say("type /waymark for the options window, /waymark help for commands. /waymark link CODE connects your phone.")
  end
end)

ns.on("PLAYER_LOGOUT", function()   -- also fires on /reload, right before saving
  snapshotCharacter()
  scanQuests()
  addEvent("logout")
  db.lastSaveAt = time()
end)

ns.on("PLAYER_LEVEL_UP", function(newLevel) addEvent("level", { newLevel = safe(newLevel) }) end)
ns.on("PLAYER_DEAD", function() addEvent("death", { subzone = safe(call(GetSubZoneText)) }) end)
ns.on("ZONE_CHANGED_NEW_AREA", function() addEvent("zone"); snapshotCharacter() end)

ns.on("QUEST_ACCEPTED", function(...)
  local questID = select(select("#", ...), ...)   -- last argument on every client
  addEvent("quest_accepted", { questID = safe(questID) })
  queueQuestScan()
end)

ns.on("QUEST_TURNED_IN", function(questID)
  addEvent("quest_turned_in", { questID = safe(questID) })
  queueQuestScan()
end)

ns.on("QUEST_LOG_UPDATE", queueQuestScan)
ns.on("PLAYER_EQUIPMENT_CHANGED", queueSnapshot)
ns.on("UPDATE_INVENTORY_DURABILITY", queueSnapshot)
ns.on("SKILL_LINES_CHANGED", queueSnapshot)
ns.on("PLAYER_LEVEL_CHANGED", queueSnapshot)
ns.on("PLAYER_UPDATE_RESTING", function() if char then char.isResting = call(IsResting) and true or false end end)
ns.on("UPDATE_INSTANCE_INFO", function() if char then char.saved = readSavedInstances() end end)
ns.on("UNIT_PET", function(unit) if unit == "player" then queueSnapshot() end end)
ns.on("PLAYER_MONEY", function() if char then char.money = safe(call(GetMoney)) end end)
