--[[
  Waymark towards Forever: XP Guard.

  Warns before a pull or an invite when kills would give no XP, shows how much of
  a dungeon still gives XP to your group, and which dungeon suits everyone best.

  Rules used (World of Warcraft: Forever, December 2026):
    - Dungeons: since the hotfix of 14 November 2026, enemies give NO kill XP to
      anyone in the party when the highest-level member is 13 or more levels
      above the enemy ("more than 12 levels").
    - Everywhere: a grey enemy gives that player no XP. Grey level follows
      Classic: level 1-5 none; 6-39: level - floor(level/10) - 5;
      40-60: level - floor(level/5) - 1.
    - Quest XP is not affected by either rule.
  Dungeon level ranges are community data (foreverchanges.pro, Dec 2026); the
  nine new Forever dungeons come from Blizzard, the classic ones are not yet
  confirmed for Forever. Mob levels are assumed to spread across the range.
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe

local GAP = 13   -- dungeon rule: top member this many levels above the enemy -> 0 XP for all

ns.DUNGEONS = {
  { "Hall of Thanes", 13, 18, new = true }, { "Ragefire Chasm", 13, 18 }, { "Ruins of Lordaeron", 15, 20, new = true },
  { "Wailing Caverns", 17, 24 }, { "The Deadmines", 17, 26 }, { "Shadowfang Keep", 22, 30 },
  { "Blackfathom Deeps", 24, 32 }, { "The Stockade", 24, 32 }, { "Excavation Site: Wetlands", 26, 31, new = true },
  { "City of Dalaran", 28, 33, new = true }, { "Gnomeregan", 29, 38 }, { "Razorfen Kraul", 29, 38 },
  { "Scarlet Monastery Graveyard", 30, 38 }, { "Scarlet Monastery Library", 33, 41 }, { "The Drowned City", 35, 40, new = true },
  { "Scarlet Monastery Armory", 36, 44 }, { "Razorfen Downs", 37, 46 }, { "Scarlet Monastery Cathedral", 38, 46 },
  { "Krol'dok Stronghold", 40, 45, new = true }, { "Uldaman", 41, 51 }, { "Zul'Farrak", 44, 54 }, { "Maraudon", 46, 55 },
  { "Alcaz Prison", 48, 53, new = true }, { "Sunken Temple", 50, 60 }, { "Blackrock Depths", 52, 60 },
  { "Dire Maul East", 54, 60 }, { "Lower Blackrock Spire", 55, 60 }, { "Blackmaw Hold", 55, 60, new = true },
  { "Dire Maul North", 56, 60 }, { "Dire Maul West", 56, 60 }, { "Scholomance", 58, 60 },
  { "Stratholme Main Gate", 58, 60 }, { "Stratholme Service Gate", 58, 60 }, { "Shaper's Terrace", 58, 60, new = true },
  { "Upper Blackrock Spire", 59, 60 },
}

function ns.greyLevel(level)
  level = tonumber(level) or 0
  if level <= 5 then return 0 end
  if level <= 39 then return level - math.floor(level / 10) - 5 end
  if level <= 60 then return level - math.floor(level / 5) - 1 end
  return level - 9
end

-- You and your party (5-player groups; in a raid XP Guard stays quiet).
function ns.groupMembers()
  local list = {}
  local function add(unit)
    local lvl = safe(call(UnitLevel, unit))
    local name = safe(call(UnitName, unit))
    if type(lvl) == "number" and lvl > 0 and name then list[#list + 1] = { unit = unit, name = name, level = lvl } end
  end
  add("player")
  if not (IsInRaid and IsInRaid()) then
    for i = 1, 4 do if call(UnitExists, "party" .. i) then add("party" .. i) end end
  end
  return list
end

local function top(members)
  local best
  for _, m in ipairs(members) do if not best or m.level > best.level then best = m end end
  return best
end

local function inDungeon()
  local inside, kind = call(IsInInstance)
  return inside and kind == "party"
end

-- Who gets no kill XP from an enemy of this level?
-- returns allZero (bool), topMember, list of members with nothing
function ns.xpCheck(mobLevel, members, dungeon)
  members = members or ns.groupMembers()
  local t = top(members)
  if dungeon == nil then dungeon = inDungeon() end
  if dungeon and t and #members > 1 and t.level - mobLevel >= GAP then
    return true, t, members
  end
  local none = {}
  for _, m in ipairs(members) do if mobLevel <= ns.greyLevel(m.level) then none[#none + 1] = m end end
  return #none == #members and #members > 0, t, none
end

-- Share (0..1) of a dungeon's enemy levels that still give kill XP to EVERY member,
-- and the members who are too low to be safe there.
function ns.dungeonShare(d, members)
  local lo, hi, good = d[2], d[3], 0
  local t = top(members)
  for L = lo, hi do
    local ok = true
    if t and #members > 1 and t.level - L >= GAP then ok = false end
    for _, m in ipairs(members) do if L <= ns.greyLevel(m.level) then ok = false end end
    if ok then good = good + 1 end
  end
  local low = {}
  for _, m in ipairs(members) do if m.level < lo - 2 then low[#low + 1] = m end end
  return good / (hi - lo + 1), low
end

-- Best dungeons for this group: most XP for everyone, nobody far under the range.
function ns.bestDungeons(members, n)
  local sum = 0
  for _, m in ipairs(members) do sum = sum + m.level end
  local avg = #members > 0 and sum / #members or 1
  local scored = {}
  for _, d in ipairs(ns.DUNGEONS) do
    local share, low = ns.dungeonShare(d, members)
    if #low == 0 and share > 0 then
      local mid = (d[2] + d[3]) / 2
      scored[#scored + 1] = { d = d, share = share, score = share - math.abs(mid - avg) / 25 }
    end
  end
  table.sort(scored, function(a, b) return a.score > b.score end)
  local out = {}
  for i = 1, math.min(n or 3, #scored) do out[i] = scored[i] end
  return out
end

local function findDungeon(name)
  if not name then return nil end
  local low = name:lower()
  for _, d in ipairs(ns.DUNGEONS) do
    local dn = d[1]:lower()
    if dn == low or dn:find(low, 1, true) or low:find(dn, 1, true) then return d end
  end
end
ns.findDungeon = findDungeon

local function names(list)
  local out = {}
  for _, m in ipairs(list) do out[#out + 1] = m.name end
  return table.concat(out, ", ")
end

----------------------------------------------------------------------
-- Before a pull: target or mouse over an enemy
----------------------------------------------------------------------

local function enemyLevel(unit)
  if not call(UnitExists, unit) or call(UnitIsPlayer, unit) or not call(UnitCanAttack, "player", unit) then return nil end
  if call(UnitIsDead, unit) then return nil end
  local lvl = safe(call(UnitLevel, unit))
  if type(lvl) ~= "number" or lvl <= 0 then return nil end   -- -1 = "??" (far above you)
  return lvl
end

local function pullLine(mobLevel)
  local members = ns.groupMembers()
  if #members < 2 then
    if mobLevel <= ns.greyLevel(members[1] and members[1].level or 0) then return "this enemy is grey: 0 XP for you" end
    return nil
  end
  local zero, t, none = ns.xpCheck(mobLevel, members)
  if zero and inDungeon() and t.level - mobLevel >= GAP then
    return string.format("this pack gives 0 XP to everyone: %s is %d levels above it", t.name, t.level - mobLevel)
  elseif #none > 0 then
    return "0 XP for " .. names(none) .. " (grey to them)"
  end
end

local lastWarned
ns.on("PLAYER_TARGET_CHANGED", function()
  if not ns.setting("xpguard") then return end
  local lvl = enemyLevel("target")
  if not lvl then return end
  local line = pullLine(lvl)
  local guid = safe(call(UnitGUID, "target"))
  if line and (#ns.groupMembers() > 1) and guid ~= lastWarned then
    lastWarned = guid
    ns.alert("XP Guard: " .. line)
  end
end)

----------------------------------------------------------------------
-- Before an invite
----------------------------------------------------------------------

local seen = {}   -- player name -> level, only while you play (never saved)

local function remember(unit)
  if call(UnitIsPlayer, unit) then
    local n, lvl = safe(call(UnitName, unit)), safe(call(UnitLevel, unit))
    if n and type(lvl) == "number" and lvl > 0 then seen[n] = lvl end
  end
end

-- What changes if this player joins: returns a short sentence or nil
function ns.inviteEffect(name, level)
  local members = ns.groupMembers()
  for _, m in ipairs(members) do if m.name == name then return nil end end
  if not level then return nil end
  local after = {}
  for _, m in ipairs(members) do after[#after + 1] = m end
  after[#after + 1] = { name = name, level = level }
  local t = top(after)
  local lowest
  for _, m in ipairs(after) do if not lowest or m.level < lowest.level then lowest = m end end
  if t.level - lowest.level >= GAP then
    local cutoff = t.level - GAP
    return string.format("with %s (%d) in the group, dungeon enemies of level %d or lower give 0 XP to everyone; %s is level %d.",
      t.name, t.level, cutoff, lowest.name, lowest.level)
  end
  local best = ns.bestDungeons(after, 1)[1]
  if best then
    return string.format("group would be %d-%d. Best dungeon: %s (%d%% of it gives XP to everyone).",
      lowest.level, t.level, best.d[1], math.floor(best.share * 100 + 0.5))
  end
end

local function afterInvite(name)
  if not ns.setting("xpguard") or type(name) ~= "string" then return end
  local short = name:match("^([^%-]+)") or name
  local lvl = seen[name] or seen[short]
  local msg = ns.inviteEffect(short, lvl)
  if msg then say("|cffF2A93BXP Guard:|r " .. msg) end
end

ns.hook("InviteUnit", afterInvite)
if C_PartyInfo then ns.hook(C_PartyInfo, "InviteUnit", afterInvite) end

ns.on("PARTY_INVITE_REQUEST", function(inviter)
  if not ns.setting("xpguard") then return end
  local n = safe(inviter)
  local lvl = n and (seen[n] or seen[n:match("^([^%-]+)") or n])
  local mine = safe(call(UnitLevel, "player")) or 0
  if lvl and lvl - mine >= GAP then
    say(string.format("|cffF2A93BXP Guard:|r %s is level %d, %d levels above you. In dungeons with them, enemies your level give no kill XP to anyone. Quests still give XP.",
      n, lvl, lvl - mine))
  end
end)

ns.on("UPDATE_MOUSEOVER_UNIT", function() remember("mouseover") end)
ns.on("PLAYER_TARGET_CHANGED", function() remember("target") end)

-- Tooltip lines (enemies and players)
local function tooltipLine(tip, unit)
  if not ns.setting("xpguard") or not unit then return end
  local lvl = enemyLevel(unit)
  if lvl then
    local line = pullLine(lvl)
    if line and #ns.groupMembers() > 1 then tip:AddLine("XP Guard: " .. line, 0.95, 0.66, 0.23, true) end
    return
  end
  if call(UnitIsPlayer, unit) and not call(UnitIsUnit, unit, "player") and not call(UnitInParty, unit) then
    remember(unit)
    local eff = ns.inviteEffect(safe(call(UnitName, unit)), safe(call(UnitLevel, unit)))
    if eff and eff:find("0 XP") then tip:AddLine("XP Guard: " .. eff, 0.95, 0.66, 0.23, true) end
  end
end

if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
  pcall(TooltipDataProcessor.AddTooltipPostCall, Enum.TooltipDataType.Unit, function(tip)
    if tip ~= GameTooltip then return end
    local _, unit = call(tip.GetUnit, tip)
    tooltipLine(tip, unit)
  end)
elseif GameTooltip and GameTooltip.HookScript then
  pcall(GameTooltip.HookScript, GameTooltip, "OnTooltipSetUnit", function(tip)
    local _, unit = tip:GetUnit()
    tooltipLine(tip, unit)
  end)
end

----------------------------------------------------------------------
-- Group changes and entering a dungeon
----------------------------------------------------------------------

local lastRoster
ns.on("GROUP_ROSTER_UPDATE", function()
  if not ns.setting("xpguard") then return end
  local members = ns.groupMembers()
  local sig = {}
  for _, m in ipairs(members) do sig[#sig + 1] = m.name .. m.level end
  table.sort(sig)
  sig = table.concat(sig, ",")
  if sig == lastRoster then return end
  lastRoster = sig
  if #members < 2 then return end
  local t = top(members)
  local low = members[1]
  for _, m in ipairs(members) do if m.level < low.level then low = m end end
  if t.level - low.level >= GAP then
    say(string.format("|cffF2A93BXP Guard:|r %s (%d) is %d levels above %s (%d). In dungeons, enemies of level %d or lower give 0 XP to everyone.",
      t.name, t.level, t.level - low.level, low.name, low.level, t.level - GAP))
  end
end)

ns.on("PLAYER_ENTERING_WORLD", function()
  if not ns.setting("xpguard") or not inDungeon() then return end
  local name = safe(call(GetInstanceInfo))
  local d = findDungeon(name)
  local members = ns.groupMembers()
  if not d or #members < 2 then return end
  local share = ns.dungeonShare(d, members)
  say(string.format("|cffF2A93BXP Guard:|r %s (%d-%d): about %d%% of its enemies give kill XP to everyone in this group.",
    d[1], d[2], d[3], math.floor(share * 100 + 0.5)))
end)

ns.command("xp", "XP Guard: which dungeons give XP to your whole group", function()
  local members = ns.groupMembers()
  local list = {}
  for _, m in ipairs(members) do list[#list + 1] = m.name .. " " .. m.level end
  say("XP Guard for: " .. table.concat(list, ", "))
  local best = ns.bestDungeons(members, 3)
  if #best == 0 then say("no dungeon fits everyone. The level gap is too wide, or someone is too low for every dungeon.") end
  for i, b in ipairs(best) do
    say(string.format("  %d. %s (%d-%d): %d%% of enemies give XP to everyone%s", i, b.d[1], b.d[2], b.d[3],
      math.floor(b.share * 100 + 0.5), b.d.new and " (new in Forever)" or ""))
  end
  if #members > 1 then
    local t = top(members)
    say(string.format("in dungeons, enemies of level %d or lower give 0 XP to everyone while %s (%d) is with you.",
      t.level - GAP, t.name, t.level))
  end
  say("dungeon level ranges are community data and may change with hotfixes.")
  if ns.questsHere and ns.setting("chains") then
    local here = ns.questsHere((ns.currentMap()), nil, 50)
    if #here > 0 then
      say(string.format("quest XP is never cut by the group rule: %d quests to take in this zone still give you XP (/waymark chains here).", #here))
    end
  end
end)
