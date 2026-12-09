--[[
  Waymark towards Forever: Quest partners.

  Finds Waymark players near you who have the same unfinished quests, and asks
  once: "team up?". The card already has the answers you'd want first:
    - which quests you share
    - XP Guard: will kills still give XP to both of you (grey enemies, and the
      12-level dungeon rule if you carry on together into a dungeon)
    - how crowded the spot is (Crowd map), so you know if sharing tags helps
    - same layer or not, and who moves if you group
  Nothing happens without your click: "Ask" sends a quiet request to their
  Waymark, and on their side the only button that invites is theirs to press.

  What goes out every 90 seconds while it's on (outside dungeons and groups):
  your zone, level, class, layer guess and the IDs of up to 15 unfinished
  quests, to other Waymark players of your faction only.
  /waymark partners
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe
local C = ns.C

local EVERY = 90
local FORGET = 240
local MAX_QUESTS = 15

local nearby = {}      -- name -> { t, mapID, level, class, layer, quests = {id=true} }
local muted = {}       -- name -> until
local lastCard = 0
local asked = {}       -- name -> time we asked them

local function myQuests()
  local out, list = {}, {}
  for _, q in ipairs((ns.char() or {}).quests or {}) do
    if q.id and not q.complete and #list < MAX_QUESTS then
      out[q.id] = q
      list[#list + 1] = q.id
    end
  end
  return out, list
end

local function inGroup()
  return (IsInGroup and IsInGroup()) or (call(UnitExists, "party1") and true) or false
end

local function shouldBroadcast()
  if not ns.setting("partners") then return false end
  if call(IsInInstance) or inGroup() or ns.inCombat() then return false end
  return true
end

function ns.partnersBroadcast()
  if not shouldBroadcast() then return false end
  local _, list = myQuests()
  if #list == 0 then return false end
  local mapID = ns.currentMap()
  local _, classFile = call(UnitClass, "player")
  local l = ns.currentLayer and ns.currentLayer() or nil
  return ns.broadcast("P", mapID or 0, safe(call(UnitLevel, "player")) or 0, safe(classFile) or "", l or "", table.concat(list, ","))
end

-- What the team-up card says. Returns text, shared quest list.
function ns.partnerSummary(name, info)
  local mine = myQuests()
  local shared = {}
  for id in pairs(info.quests or {}) do if mine[id] then shared[#shared + 1] = mine[id] end end
  table.sort(shared, function(a, b) return (a.title or "") < (b.title or "") end)
  local myLevel = safe(call(UnitLevel, "player")) or 0
  local lines = {}
  local titles = {}
  for i = 1, math.min(4, #shared) do titles[#titles + 1] = tostring(shared[i].title or ("quest " .. shared[i].id)) end
  lines[#lines + 1] = C.amber .. "Same quests: " .. C.r .. table.concat(titles, ", ") .. (#shared > 4 and (" +" .. (#shared - 4)) or "")
  -- XP Guard
  local xp = {}
  for _, q in ipairs(shared) do
    local ql = tonumber(q.level)
    if ql then
      if ql <= ns.greyLevel(info.level) then xp[name] = true end
      if ql <= ns.greyLevel(myLevel) then xp.you = true end
    end
  end
  local gap = math.abs((info.level or myLevel) - myLevel)
  if xp[name] or xp.you then
    local who = {}
    if xp.you then who[#who + 1] = "you" end
    if xp[name] then who[#who + 1] = name end
    lines[#lines + 1] = C.red .. "XP Guard: " .. C.r .. "these enemies are grey for " .. table.concat(who, " and ") .. ": 0 kill XP (quest XP still counts)."
  else
    lines[#lines + 1] = C.teal .. "XP Guard: " .. C.r .. "kills give XP to both of you" ..
      (gap >= 13 and (". In a dungeon together, " .. ns.GAP_TEXT) or ".")
  end
  -- Crowd
  local k = ns.crowdNow and ns.crowdNow() or 0
  local word = ns.crowdWord and ns.crowdWord(k) or "quiet"
  if k >= 5 then
    lines[#lines + 1] = C.amber .. "Crowd: " .. C.r .. word .. " (" .. k .. " players nearby). Grouped, every kill and quest item counts for both."
  else
    lines[#lines + 1] = C.grey .. "Crowd: " .. word .. " here. Teaming up still halves the walking." .. C.r
  end
  -- Layer
  local mine_l = ns.currentLayer and ns.currentLayer()
  if info.layer and info.layer ~= "" and mine_l then
    lines[#lines + 1] = info.layer == mine_l and (C.grey .. "Same layer." .. C.r)
      or (C.grey .. "Other layer: whoever joins moves to the inviter's layer." .. C.r)
  end
  lines[#lines + 1] = string.format("%s%s, level %s %s%s", C.grey, name, tostring(info.level or "?"), tostring(info.class or ""):lower(), C.r)
  return table.concat(lines, "\n"), shared
end
ns.GAP_TEXT = "the 12-level rule would stop kill XP for the lower one."

local function prompt(name, info)
  local text = ns.partnerSummary(name, info)
  ns.showPrompt("partners", "Team up with " .. name .. "?", text, {
    { "Ask " .. name, function()
        asked[name] = time()
        local _, list = myQuests()
        ns.whisper(name, "T", safe(call(UnitLevel, "player")) or 0, table.concat(list, ","), (ns.currentLayer and ns.currentLayer()) or "")
        say(string.format("Quest partners: asked %s. If they say yes, they invite you.", name))
      end },
    { "Not now", nil },
    { "Mute " .. name, function() muted[name] = time() + 3600 * 3 end },
  }, { style = "social", point = { "TOP", 0, -180 }, foot = "Waymark asks once. /waymark partners lists everyone nearby." })
  lastCard = time()
end

local function sharedCount(info)
  local mine, k = myQuests(), 0
  for id in pairs(info.quests or {}) do if mine[id] then k = k + 1 end end
  return k
end

local function parseQuests(s)
  local out = {}
  for id in tostring(s or ""):gmatch("(%d+)") do out[tonumber(id)] = true end
  return out
end

ns.commOn("P", function(from, f)
  if not ns.setting("partners") then return end
  local info = { t = time(), mapID = tonumber(f[1]), level = tonumber(f[2]), class = f[3], layer = f[4], quests = parseQuests(f[5]) }
  nearby[from] = info
  local myMap = ns.currentMap()
  if info.mapID ~= myMap or sharedCount(info) == 0 then return end
  if ns.setting("partnersMode") ~= "ask" or inGroup() or call(IsInInstance) or ns.inCombat() then return end
  if (muted[from] or 0) > time() or asked[from] then return end
  local quiet = (tonumber(ns.setting("partnersQuiet")) or 10) * 60
  if lastCard > 0 and time() - lastCard < quiet then return end
  prompt(from, info)
end)

-- They asked us. Only our click on "Invite" invites them.
ns.commOn("T", function(from, f)
  if not ns.setting("partners") then return end
  if (muted[from] or 0) > time() then return end
  local info = nearby[from] or {}
  info.t = time()
  info.level = tonumber(f[1]) or info.level
  info.quests = parseQuests(f[2])
  info.layer = f[3]
  nearby[from] = info
  local text = ns.partnerSummary(from, info)
  ns.showPrompt("partners", from .. " asks to team up", text, {
    { "Invite " .. from, function()
        if C_PartyInfo and C_PartyInfo.InviteUnit then call(C_PartyInfo.InviteUnit, from) else call(InviteUnit, from) end
      end },
    { "No thanks", function() ns.whisper(from, "TN") end },
    { "Mute " .. from, function() muted[from] = time() + 3600 * 3; ns.whisper(from, "TN") end },
  }, { style = "social", point = { "TOP", 0, -180 }, foot = "If you invite, " .. from .. " joins your layer." })
end)

ns.commOn("TN", function(from)
  if asked[from] then say("Quest partners: " .. from .. " said no thanks this time.") end
end)

function ns.partnersNearby()
  local out, now = {}, time()
  for name, info in pairs(nearby) do
    if now - info.t > FORGET then nearby[name] = nil
    else out[#out + 1] = { name = name, info = info, shared = sharedCount(info) } end
  end
  table.sort(out, function(a, b) return a.shared > b.shared end)
  return out
end

ns.command("partners", "Quest partners: Waymark players nearby with your quests", function()
  if not ns.setting("partners") then say("Quest partners is off. Turn it on in /waymark.") return end
  local list = ns.partnersNearby()
  if #list == 0 then say("Quest partners: no Waymark players with your quests nearby right now.") return end
  for _, p in ipairs(list) do
    say(string.format("  %s (%s %s): %d shared quest%s", p.name, tostring(p.info.level or "?"), tostring(p.info.class or ""):lower(),
      p.shared, p.shared == 1 and "" or "s"))
  end
end)

local ticker
local function start()
  if ticker or not (C_Timer and C_Timer.NewTicker) then return end
  ticker = C_Timer.NewTicker(EVERY, function() pcall(ns.partnersBroadcast) end)
end

ns.on("PLAYER_LOGIN", function()
  if ns.setting("partners") then ns.after(20, function() ns.joinChannel(); start() end) end
end)
ns.onSetting(function(key, v)
  if key ~= "partners" then return end
  if v then ns.joinChannel(); start() else ns.leaveChannel() end
end)
