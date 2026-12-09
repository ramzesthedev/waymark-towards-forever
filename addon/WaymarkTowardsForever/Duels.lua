--[[
  Waymark towards Forever: Ranked duels.

  The closest thing to arenas: a duel ladder for each ruleset of the game
  (your realm's ruleset, as the game names it), split by duel rules, with
  seasons and guild tournament nights you can follow on your phone.

    - When you challenge someone (or they challenge you) and both run Waymark,
      the two add-ons agree the duel rules first, quietly:
          open     anyone against anyone
          level    levels at most 2 apart
          bracket  same level bracket (10-19, 20-29 ... 60)
      If you don't fit the rules, the duel still happens but isn't ranked.
    - The result is read from the game's own "X has defeated Y in a duel" line.
    - Each add-on keeps its own record. Waymark online counts a duel on the
      ladder only when BOTH players' records match (same duel code, same winner),
      so results can't be made up. Until then: your own record and a personal
      rating, marked "not checked yet".
  You still accept or decline every duel yourself; Waymark never does.
  /waymark duels
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe
local C = ns.C

local MAX_DUELS = 1000
local START, K = 1500, 24
ns.RULESETS = {
  open = "Open: anyone against anyone",
  level = "Level: at most 2 levels apart",
  bracket = "Bracket: same 10-level bracket",
}

local function store()
  local db = ns.db()
  db.duels = db.duels or {}
  local d = db.duels
  d.list = d.list or {}
  d.heard = d.heard or {}     -- results your guild's Waymarks announced (tournaments)
  return d
end
ns.duelStore = store

function ns.fitsRuleset(ruleset, a, b)
  a, b = tonumber(a), tonumber(b)
  if not a or not b then return false end
  if ruleset == "open" then return true end
  if ruleset == "level" then return math.abs(a - b) <= 2 end
  if ruleset == "bracket" then return math.min(6, math.floor(a / 10)) == math.min(6, math.floor(b / 10)) end
  return false
end

local pending    -- { opp, nonce, ruleset, myLevel, oppLevel, agreed, t }

local function myLevel() return safe(call(UnitLevel, "player")) or 0 end
local function myClass() local _, f = call(UnitClass, "player"); return safe(f) or "" end
local function newNonce() return string.format("%x%04x", time(), math.random(0, 65535)) end

local function offer(opp)
  if not ns.setting("duels") or not opp then return end
  local ruleset = ns.setting("duelRuleset") or "level"
  pending = { opp = opp, nonce = newNonce(), ruleset = ruleset, myLevel = myLevel(), t = time(), mine = true }
  ns.whisper(opp, "D", pending.nonce, ruleset, myLevel(), myClass())
end

-- You challenge: the game's StartDuel("target") runs, then we tell their Waymark.
ns.hook("StartDuel", function(unit)
  local name = unit and safe(call(UnitName, unit)) or nil
  if not name and type(unit) == "string" then name = unit end
  offer(name)
end)

-- They challenge you (the game shows its own accept box; we only add a line).
ns.on("DUEL_REQUESTED", function(name)
  if not ns.setting("duels") then return end
  name = ns.shortName(safe(name))
  if pending and pending.opp == name and pending.ruleset then
    local fits = ns.fitsRuleset(pending.ruleset, myLevel(), pending.oppLevel)
    say(string.format("%sRanked duels:%s %s offers a ranked duel, %s rules (%s).%s", C.gold, C.r, name, pending.ruleset,
      ns.RULESETS[pending.ruleset] or "", fits and " It counts on the ladder if you accept." or " You don't fit them, so it won't be ranked."))
  elseif not pending or pending.opp ~= name then
    pending = { opp = name, t = time() }   -- they may not run Waymark: unranked
  end
end)

ns.commOn("D", function(from, f)
  if not ns.setting("duels") then return end
  local nonce, ruleset, lvl, class = f[1], f[2], tonumber(f[3]), f[4]
  if not ns.RULESETS[ruleset] then return end
  local fits = ns.fitsRuleset(ruleset, myLevel(), lvl)
  pending = { opp = from, nonce = nonce, ruleset = ruleset, oppLevel = lvl, oppClass = class, myLevel = myLevel(),
              agreed = fits, t = time() }
  ns.whisper(from, "DR", nonce, ruleset, myLevel(), myClass(), fits and 1 or 0)
end)

ns.commOn("DR", function(from, f)
  if not pending or pending.opp ~= from or pending.nonce ~= f[1] then return end
  pending.oppLevel, pending.oppClass = tonumber(f[3]), f[4]
  pending.agreed = f[5] == "1" and ns.fitsRuleset(pending.ruleset, myLevel(), pending.oppLevel)
  if pending.agreed then
    say(string.format("%sRanked duels:%s %s's Waymark agreed: %s rules, ranked.", C.gold, C.r, from, pending.ruleset))
  else
    say(string.format("%sRanked duels:%s this duel with %s won't be ranked (outside the %s rules).", C.gold, C.r, from, pending.ruleset))
  end
end)

----------------------------------------------------------------------
-- The result
----------------------------------------------------------------------

local function pattern(fmt, fallback)
  fmt = type(fmt) == "string" and fmt or fallback
  fmt = fmt:gsub("([%.%(%)%-%+%*%?%[%]%^%$])", "%%%1")
  fmt = fmt:gsub("%%(%d)%%%$s", "(.+)"):gsub("%%s", "(.+)")
  return "^" .. fmt .. "$"
end

-- Ratings from your own record (per ruleset): you and everyone you've met
function ns.duelRatings()
  local rating, opp, rec = {}, {}, {}
  for _, d in ipairs(store().list) do
    local rs = d.ranked and d.ruleset or nil
    if rs then
      rating[rs] = rating[rs] or START
      opp[rs] = opp[rs] or {}
      local o = opp[rs][d.opp] or START
      local expect = 1 / (1 + 10 ^ ((o - rating[rs]) / 400))
      local score = d.won and 1 or 0
      rating[rs] = rating[rs] + K * (score - expect)
      opp[rs][d.opp] = o - K * (score - expect)
    end
    local key = rs or "unranked"
    rec[key] = rec[key] or { w = 0, l = 0 }
    if d.won then rec[key].w = rec[key].w + 1 else rec[key].l = rec[key].l + 1 end
  end
  return rating, rec
end

-- Tournament from the PC/phone that is on now (within 4 hours of its start)
function ns.activeTournament()
  for _, t in ipairs(((ns.inbox().duels) or {}).tournaments or {}) do
    if t.at and time() >= t.at - 1800 and time() <= t.at + 4 * 3600 then return t end
  end
end

local function record(winner, loser, fled)
  local me = safe(call(UnitName, "player"))
  if winner ~= me and loser ~= me then
    -- someone else's duel: only interesting for a tournament (heard through the guild)
    return
  end
  local opp = winner == me and loser or winner
  local p = (pending and pending.opp == opp and time() - pending.t < 900) and pending or {}
  local d = { t = time(), opp = opp, won = winner == me, fled = fled or nil, nonce = p.nonce,
              ruleset = p.ruleset or "unranked", ranked = (p.agreed and p.nonce) and true or false,
              realm = safe(call(GetRealmName)), myLevel = myLevel(), oppLevel = p.oppLevel, oppClass = p.oppClass, zone = safe(call(GetRealZoneText)),
              char = (ns.char() or {}).name, checked = false }
  local list = store().list
  list[#list + 1] = d
  while #list > MAX_DUELS do table.remove(list, 1) end
  pending = nil
  local ratings = ns.duelRatings()
  if d.ranked then
    say(string.format("%sRanked duels:%s %s %s (%s). Your %s rating: %d (not checked yet).", C.gold, C.r,
      d.won and "won against" or "lost to", opp, d.ruleset, d.ruleset, math.floor((ratings[d.ruleset] or START) + 0.5)))
    local t = ns.activeTournament()
    if t and (IsInGuild and IsInGuild()) then ns.send("R", "GUILD", nil, d.nonce, winner, loser, d.ruleset, t.id or "") end
  end
  if d.won and ns.chronicleAdd then
    local n = 0
    for i = #list, 1, -1 do if list[i].won then n = n + 1 else break end end
    if n == 5 or n == 10 or n == 25 then ns.chronicleAdd("duel", n .. " duel wins in a row", "the last against " .. opp, nil, true) end
  end
  return d
end
ns.duelRecord = record

ns.on("CHAT_MSG_SYSTEM", function(msg)
  if not ns.setting("duels") then return end
  msg = safe(msg)
  if type(msg) ~= "string" then return end
  local wfmt = type(DUEL_WINNER) == "string" and DUEL_WINNER or "%1$s has defeated %2$s in a duel"
  local w, l = msg:match(pattern(wfmt))
  if w then
    if wfmt:find("%%2") and wfmt:find("%%2") < (wfmt:find("%%1") or 999) then w, l = l, w end
    record(ns.shortName(w), ns.shortName(l))
    return
  end
  local a, b = msg:match(pattern(DUEL_WINNER_RETREAT, "%2$s has fled from %1$s in a duel"))
  if a then
    -- English puts the one who fled first; the format string tells us the order.
    local fmt = type(DUEL_WINNER_RETREAT) == "string" and DUEL_WINNER_RETREAT or "%2$s has fled from %1$s in a duel"
    local fledFirst = fmt:find("%%2") and fmt:find("%%2") < (fmt:find("%%1") or 999)
    local winner, loser = a, b
    if fledFirst then winner, loser = b, a end
    record(ns.shortName(winner), ns.shortName(loser), true)
  end
end)

ns.commOn("R", function(from, f)
  local h = store().heard
  for _, x in ipairs(h) do if x.nonce == f[1] and x.from == from then return end end
  h[#h + 1] = { t = time(), from = from, nonce = f[1], winner = f[2], loser = f[3], ruleset = f[4], tournament = f[5] }
  while #h > 300 do table.remove(h, 1) end
end)

ns.briefSection(function(c, now)
  if not ns.setting("duels") then return end
  local t = ns.activeTournament()
  local lines = {}
  if t then
    lines[#lines + 1] = string.format("%s: %s, %s rules", tostring(t.name or "Tournament"), date("%H:%M", t.at), tostring(t.ruleset or "level"))
    for _, m in ipairs(t.matches or {}) do
      if (m.a == c.name or m.b == c.name) and not m.winner then
        lines[#lines + 1] = "Your next match: " .. (m.a == c.name and m.b or m.a)
        break
      end
    end
  end
  local season = ((ns.inbox().duels) or {}).season
  if season and season.name and season.to and season.to > now and season.to - now < 3 * 86400 then
    lines[#lines + 1] = string.format("%s ends in %s.", season.name, ns.duration(season.to - now))
  end
  return "Ranked duels", lines
end)

ns.command("duels", "Ranked duels: your record and ratings", function()
  local list = store().list
  if #list == 0 then say("Ranked duels: no duels yet. Your duel rules: " .. tostring(ns.setting("duelRuleset")) .. " (change it in /waymark).") return end
  local ratings, rec = ns.duelRatings()
  for rs, r in pairs(rec) do
    say(string.format("  %s: %d won, %d lost%s", rs, r.w, r.l, ratings[rs] and (", rating " .. math.floor(ratings[rs] + 0.5)) or ""))
  end
  for i = #list, math.max(1, #list - 4), -1 do
    local d = list[i]
    say(string.format("  %s %s %s (%s)%s", date("%d %b", d.t), d.won and "won vs" or "lost vs", d.opp, d.ruleset, d.ranked and "" or ", unranked"))
  end
  say("ladders for each game ruleset, seasons and guild tournaments are on your phone (they need Waymark online to be checked).")
end)
