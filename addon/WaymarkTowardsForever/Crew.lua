--[[
  Waymark towards Forever: Leveling with friends (your crew).

  A crew is up to 8 friends who level together. Each friend's Waymark tells the
  others their level and XP (quiet add-on whispers, only to crew members).

    - Session times: propose them and vote yes / maybe / no on your phone or here
      (/waymark crew vote 1 yes). A reminder comes 15 minutes before.
    - A warning BEFORE anyone passes the 12-level XP limit: in dungeons,
      enemies give no kill XP to anyone once the top member is 13 levels above
      them. Waymark warns when you are near that gap, and tells the crew.
    - Tasks for whoever gets ahead: things that help the crew without pulling
      you further away (help a friend's quests where enemies are grey for you,
      professions, the crew's shopping list, alts with full rested XP).
  /waymark crew, /waymark crew add NAME, /waymark crew tasks
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe
local C = ns.C

local MAX_CREW = 8
local LIMIT = 12          -- 13 levels above an enemy -> 0 kill XP for the group in dungeons
local STALE = 14 * 86400  -- ignore a friend's level after two weeks without news
local SEND_EVERY = 300

local function crew()
  local db = ns.db()
  db.crew = db.crew or {}
  local c = db.crew
  c.members = c.members or {}
  c.status = c.status or {}
  c.sessions = c.sessions or {}
  c.votes = c.votes or {}      -- sessionId -> { name -> answer }
  return c
end
ns.crewData = crew

local function cap(name) return name and (name:sub(1, 1):upper() .. name:sub(2)) end

-- Crew from the game plus the list the PC/phone sent in Inbox.lua.
function ns.crewMembers()
  local out, seen = {}, {}
  for _, n in ipairs(crew().members) do if not seen[n] then seen[n] = true; out[#out + 1] = n end end
  for _, n in ipairs(((ns.inbox().crew) or {}).members or {}) do
    n = cap(n)
    if n and not seen[n] then seen[n] = true; out[#out + 1] = n end
  end
  return out
end

local function isMember(name)
  for _, n in ipairs(ns.crewMembers()) do if n == name then return true end end
  return false
end

-- Sessions: from the phone (Inbox) and proposed in game; votes merged.
function ns.crewSessions()
  local out, byId = {}, {}
  local function add(s, src)
    if not s or not s.id or byId[s.id] then return end
    local e = { id = s.id, at = tonumber(s.at), title = s.title, by = s.by, votes = {} }
    for k, v in pairs(s.votes or {}) do e.votes[k] = v end
    byId[s.id] = e
    out[#out + 1] = e
  end
  for _, s in ipairs(((ns.inbox().crew) or {}).sessions or {}) do add(s) end
  for _, s in ipairs(crew().sessions) do add(s) end
  for id, votes in pairs(crew().votes) do
    if byId[id] then for k, v in pairs(votes) do byId[id].votes[k] = v end end
  end
  table.sort(out, function(a, b) return (a.at or 0) < (b.at or 0) end)
  return out
end

local function myLevel() return safe(call(UnitLevel, "player")) or 0 end
local function xpPct()
  local xp, max = safe(call(UnitXP, "player")), safe(call(UnitXPMax, "player"))
  if xp and max and max > 0 then return math.floor(xp / max * 100) end
  return 0
end

-- Everyone's level (you included). Returns list sorted low -> high.
function ns.crewLevels()
  local out = { { name = (ns.char() or {}).name or "you", level = myLevel(), pct = xpPct(), me = true } }
  local now = time()
  for _, n in ipairs(ns.crewMembers()) do
    local s = crew().status[n]
    if s and s.level and now - (s.t or 0) < STALE then out[#out + 1] = { name = n, level = s.level, pct = s.pct or 0, t = s.t } end
  end
  table.sort(out, function(a, b) return a.level + a.pct / 100 < b.level + b.pct / 100 end)
  return out
end

-- How far you are ahead of the slowest friend, and who that is.
function ns.crewGap()
  local list = ns.crewLevels()
  if #list < 2 then return 0, nil end
  local low = list[1]
  if low.me then return 0, nil end
  return myLevel() - low.level, low
end

----------------------------------------------------------------------
-- Talking to the crew
----------------------------------------------------------------------

local lastSent = {}
function ns.crewSendStatus(force)
  if not ns.setting("crew") then return 0 end
  local list = {}
  for _, q in ipairs((ns.char() or {}).quests or {}) do if q.id and not q.complete and #list < 12 then list[#list + 1] = q.id end end
  local n = 0
  for _, name in ipairs(ns.crewMembers()) do
    if force or time() - (lastSent[name] or 0) > 60 then
      if ns.whisper(name, "S", myLevel(), xpPct(), table.concat(list, ",")) then n = n + 1 end
      lastSent[name] = time()
    end
  end
  return n
end

local warnedNear = {}
ns.commOn("S", function(from, f)
  if not ns.setting("crew") or not isMember(from) then return end
  local s = crew().status[from] or {}
  local before = s.level
  s.level, s.pct, s.t = tonumber(f[1]), tonumber(f[2]) or 0, time()
  s.quests = {}
  for id in tostring(f[3] or ""):gmatch("(%d+)") do s.quests[#s.quests + 1] = tonumber(id) end
  crew().status[from] = s
  if before and s.level and s.level > before then say(string.format("%sCrew:%s %s reached level %d.", C.teal, C.r, from, s.level)) end
  -- friend is about to pass the limit over the slowest member
  if ns.setting("crewLimit") and s.level then
    local list = ns.crewLevels()
    local low = list[1]
    if low and low.name ~= from and s.level - low.level == LIMIT and s.pct >= 80 and not warnedNear[from .. s.level] then
      warnedNear[from .. s.level] = true
      say(string.format("%sCrew:%s %s is %d levels above %s and %d%% into level %d. Their next level passes the 12-level limit: dungeon enemies at %s's level give no kill XP to your group.",
        C.amber, C.r, from, s.level - low.level, low.name, s.pct, s.level, low.name))
    end
  end
  if time() - (lastSent[from] or 0) > 60 then ns.crewSendStatus() end
end)

-- Sessions and votes travel between crew members who are online
ns.commOn("VS", function(from, f)
  if not isMember(from) then return end
  local id = f[1]
  for _, s in ipairs(crew().sessions) do if s.id == id then return end end
  table.insert(crew().sessions, { id = id, at = tonumber(f[2]), title = f[3], by = from })
  say(string.format("%sCrew:%s %s proposes %s, %s. /waymark crew vote to answer.", C.teal, C.r, from, f[3] or "a session", date("%a %H:%M", tonumber(f[2]) or 0)))
end)

ns.commOn("VV", function(from, f)
  if not isMember(from) then return end
  local id, answer = f[1], f[2]
  if answer ~= "yes" and answer ~= "maybe" and answer ~= "no" then return end
  crew().votes[id] = crew().votes[id] or {}
  crew().votes[id][from] = answer
end)

----------------------------------------------------------------------
-- Warnings and tasks
----------------------------------------------------------------------

function ns.crewTasks()
  local tasks = {}
  local gap, low = ns.crewGap()
  local me = ns.char() or {}
  if low then
    local s = crew().status[low.name] or {}
    local greyForMe = low.level <= ns.greyLevel(myLevel()) + 2
    tasks[#tasks + 1] = string.format("Group with %s for their quests (%d open)%s.", low.name, #(s.quests or {}),
      greyForMe and ": enemies there are nearly grey for you, so they level and you barely move" or "")
  end
  for _, p in ipairs(me.professions or {}) do
    local goal = math.min(p.max or 300, myLevel() * 5)
    if p.rank and p.rank < goal then tasks[#tasks + 1] = string.format("Raise %s (%d, good for your level: %d).", p.name, p.rank, goal) end
  end
  local plan = ns.planFor and ns.planFor(me.name) or { shopping = {} }
  local buy = {}
  for _, it in ipairs(plan.shopping) do if not ns.planDone(it.id) then buy[#buy + 1] = it.name end end
  if #buy > 0 then tasks[#tasks + 1] = "Gather or buy for the crew: " .. table.concat(buy, ", ") .. "." end
  if ns.sellList then
    local sell = ns.sellList()
    if #sell > 0 then tasks[#tasks + 1] = "Sell " .. #sell .. " item" .. (#sell > 1 and "s" or "") .. " from your bags (/waymark sell)." end
  end
  for _, other in pairs(ns.db().characters) do
    if other ~= me and other.name and ns.restedFullAt(other) and ns.restedFullAt(other) <= time() then
      tasks[#tasks + 1] = "Play " .. other.name .. " for a while: rested XP is full."
      break
    end
  end
  tasks[#tasks + 1] = "Stock up for the next crew dungeon: food, water, bandages, repairs."
  return tasks
end

local function checkLevel(atLogin)
  if not ns.setting("crew") then return end
  local gap, low = ns.crewGap()
  if not low then return end
  local limit = ns.setting("crewLimit")
  if limit and gap > LIMIT then
    ns.alert(string.format("Crew: you are %d levels above %s, past the 12-level limit.", gap, low.name))
    say(string.format("%sCrew:%s you are %d levels above %s, past the 12-level limit: in a dungeon together, enemies of level %d or lower give nobody kill XP. Quests still do.",
      C.red, C.r, gap, low.name, myLevel() - 13))
  elseif limit and gap == LIMIT then
    say(string.format("%sCrew:%s you are 12 levels above %s, right at the limit. Your next level passes it: /waymark crew tasks while they catch up.",
      C.amber, C.r, low.name))
  elseif gap >= (tonumber(ns.setting("crewGap")) or 3) then
    say(string.format("%sCrew:%s you are %d level%s ahead of %s.%s", C.amber, C.r, gap, gap > 1 and "s" or "", low.name,
      ns.setting("crewTasks") and " /waymark crew tasks has things to do that help the crew." or ""))
  end
end
ns.crewCheck = checkLevel

-- Warn BEFORE the next level would break the limit.
local warnedXP = {}
ns.on("PLAYER_XP_UPDATE", function(unit)
  if unit and unit ~= "player" then return end
  if not (ns.setting("crew") and ns.setting("crewLimit")) then return end
  local gap, low = ns.crewGap()
  if not low or gap ~= LIMIT then return end
  local pct = xpPct()
  local key = myLevel() .. ":" .. low.name
  if pct >= 85 and not warnedXP[key] then
    warnedXP[key] = true
    ns.alert(string.format("Crew: your next level puts you 13 above %s, past the 12-level XP limit.", low.name))
    say(string.format("%sCrew:%s %d%% into level %d. Your next level puts you 13 above %s: past the limit, dungeon enemies at their level would give your group no kill XP. Time for crew tasks?",
      C.amber, C.r, pct, myLevel(), low.name))
  end
end)

ns.on("PLAYER_LEVEL_UP", function()
  ns.after(2, function() ns.crewSendStatus(true); checkLevel(false) end)
end)

ns.briefSection(function(c, now)
  if not ns.setting("crew") or #ns.crewMembers() == 0 then return end
  local lines = {}
  local lv = {}
  for _, e in ipairs(ns.crewLevels()) do lv[#lv + 1] = (e.me and "you " or (e.name .. " ")) .. e.level end
  lines[#lines + 1] = table.concat(lv, " · ")
  local gap, low = ns.crewGap()
  if low and gap >= (tonumber(ns.setting("crewGap")) or 3) then
    lines[#lines + 1] = string.format("You're %d levels ahead of %s%s", gap, low.name, ns.setting("crewTasks") and ": /waymark crew tasks" or ".")
  end
  for _, s in ipairs(ns.crewSessions()) do
    if s.at and s.at > now and s.at - now < 7 * 86400 then
      local yes = 0
      for _, v in pairs(s.votes) do if v == "yes" then yes = yes + 1 end end
      lines[#lines + 1] = string.format("Session: %s, %s (%d yes)", tostring(s.title or "crew night"), date("%a %H:%M", s.at), yes)
    end
  end
  return "Leveling with friends", lines
end)

-- Session reminders, 15 minutes before
local reminded = {}
local function scheduleSessions()
  local now = time()
  for _, s in ipairs(ns.crewSessions()) do
    if s.at and s.at - 900 > now and not reminded[s.id] then
      reminded[s.id] = true
      ns.after(s.at - 900 - now, function()
        ns.alert("Crew: " .. tostring(s.title or "session") .. " starts in 15 minutes")
        say("Crew: " .. tostring(s.title or "session") .. " starts at " .. date("%H:%M", s.at) .. ".")
      end)
    end
  end
end

----------------------------------------------------------------------
-- Commands
----------------------------------------------------------------------

ns.command("crew", "Leveling with friends: /waymark crew [add NAME | remove NAME | tasks | vote N yes|maybe|no | propose DAY HH:MM title]", function(rest)
  local cmd, arg = (rest or ""):match("^(%S*)%s*(.-)$")
  cmd = (cmd or ""):lower()
  local c = crew()
  if cmd == "add" and arg ~= "" then
    local name = cap(arg:match("^(%S+)"))
    if #c.members >= MAX_CREW then say("a crew has room for " .. MAX_CREW .. " friends.") return end
    for _, n in ipairs(c.members) do if n == name then say(name .. " is already in your crew.") return end end
    c.members[#c.members + 1] = name
    say(name .. " joined your crew. Their Waymark shares their level when you are both online.")
    ns.crewSendStatus(true)
    return
  end
  if cmd == "remove" and arg ~= "" then
    local name = cap(arg:match("^(%S+)"))
    for i, n in ipairs(c.members) do if n == name then table.remove(c.members, i); c.status[n] = nil; say(name .. " left your crew.") return end end
    say(name .. " isn't in your crew (friends added on the phone are removed on the phone).")
    return
  end
  if cmd == "tasks" then
    local gap, low = ns.crewGap()
    say(low and string.format("Crew tasks (you're %d ahead of %s):", gap, low.name) or "Crew tasks:")
    for i, t in ipairs(ns.crewTasks()) do say("  " .. i .. ". " .. t) end
    return
  end
  if cmd == "vote" then
    local i, answer = arg:match("^(%d+)%s+(%a+)")
    local list = ns.crewSessions()
    answer = answer and answer:lower()
    if not i or not list[tonumber(i)] or not (answer == "yes" or answer == "maybe" or answer == "no") then
      say("type /waymark crew to see the sessions, then /waymark crew vote 1 yes (or maybe, no).")
      return
    end
    local s = list[tonumber(i)]
    local me = (ns.char() or {}).name or "me"
    c.votes[s.id] = c.votes[s.id] or {}
    c.votes[s.id][me] = answer
    for _, n in ipairs(ns.crewMembers()) do ns.whisper(n, "VV", s.id, answer) end
    say("voted " .. answer .. " for " .. tostring(s.title or "the session") .. ". Your phone sees it after your next save.")
    return
  end
  if cmd == "propose" then
    local day, hh, mm, title = arg:match("^(%a+)%s+(%d%d?):(%d%d)%s*(.*)$")
    local days = { today = 0, tomorrow = 1, mon = 2, tue = 3, wed = 4, thu = 5, fri = 6, sat = 7, sun = 1 }
    if not day then say("e.g. /waymark crew propose tomorrow 20:30 Deadmines run") return end
    local now = time()
    local lt = date("*t", now)
    local add = 0
    day = day:lower():sub(1, 3)
    if day == "tod" then add = 0 elseif day == "tom" then add = 1
    else
      local wd = { sun = 1, mon = 2, tue = 3, wed = 4, thu = 5, fri = 6, sat = 7 }
      if not wd[day] then say("day: today, tomorrow or mon..sun") return end
      add = (wd[day] - lt.wday) % 7
    end
    local at = time({ year = lt.year, month = lt.month, day = lt.day + add, hour = tonumber(hh), min = tonumber(mm), sec = 0 })
    if at <= now then at = at + 7 * 86400 end
    local s = { id = "g" .. now, at = at, title = title ~= "" and title or "crew night", by = (ns.char() or {}).name }
    c.sessions[#c.sessions + 1] = s
    for _, n in ipairs(ns.crewMembers()) do ns.whisper(n, "VS", s.id, s.at, s.title) end
    say("proposed " .. s.title .. ", " .. date("%a %d %b %H:%M", at) .. ". Your crew can vote in game or on the phone.")
    scheduleSessions()
    return
  end
  -- status
  local members = ns.crewMembers()
  if #members == 0 then say("no crew yet. /waymark crew add NAME, or add friends on your phone (Waymark > Leveling with friends).") return end
  say("Your crew:")
  for _, e in ipairs(ns.crewLevels()) do
    say(string.format("  %s %d (%d%%)%s", e.me and "you" or e.name, e.level, e.pct, e.t and (" · news " .. ns.duration(time() - e.t) .. " ago") or ""))
  end
  for _, n in ipairs(members) do if not crew().status[n] then say("  " .. n .. ": no news yet (needs Waymark, and both online)") end end
  for i, s in ipairs(ns.crewSessions()) do
    if s.at and s.at > time() then
      local v = {}
      for who, a in pairs(s.votes) do v[#v + 1] = who .. " " .. a end
      say(string.format("  session %d: %s, %s%s", i, tostring(s.title), date("%a %d %b %H:%M", s.at), #v > 0 and (" (" .. table.concat(v, ", ") .. ")") or ""))
    end
  end
  checkLevel(false)
end)

ns.on("PLAYER_LOGIN", function()
  ns.after(8, function()
    if not ns.setting("crew") then return end
    ns.crewSendStatus(true)
    checkLevel(true)
    scheduleSessions()
  end)
  if C_Timer and C_Timer.NewTicker then C_Timer.NewTicker(SEND_EVERY, function() pcall(ns.crewSendStatus) end) end
end)
