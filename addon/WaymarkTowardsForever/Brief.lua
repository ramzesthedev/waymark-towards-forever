--[[
  Waymark towards Forever: Login Brief.

  One card a few seconds after you log in, with only what matters now:
    - hotfixes that touch your class, professions or zone (the PC app reads
      Blizzard's hotfix notes and passes them in through Inbox.lua)
    - letters that have arrived or are on their way (Mail Clock)
    - auctions about to run out, and gold from sales on its way
    - upcoming resets and your lockouts
    - the plan you made on your phone
    - alts whose rested XP is full
  Nothing to say -> no card. /waymark brief opens it again.
  /waymark options brief off turns it off.
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe
local C = ns.C

local MAX_HOTFIXES = 5

-- Rested XP: one "bubble" (5% of a level) per 8 hours resting, a quarter of that elsewhere.
-- Full = 150% of a level. Returns the time it is (or was) full, or nil.
function ns.restedFullAt(c)
  if not c or not c.xpMax or c.xpMax <= 0 or not c.updatedAt then return nil end
  if (c.level or 0) >= (c.maxLevel or 60) then return nil end
  local full = c.xpMax * 1.5
  local have = c.rested or 0
  if have >= full then return c.updatedAt end
  local perSec = c.xpMax * 0.05 / (8 * 3600)
  if not c.isResting then perSec = perSec / 4 end
  return c.updatedAt + (full - have) / perSec
end

local function hasValue(list, v)
  if type(list) ~= "table" or not v then return false end
  for _, x in ipairs(list) do if type(x) == "string" and x:lower() == tostring(v):lower() then return true end end
  return false
end

-- Hotfixes for this character that it hasn't seen yet.
function ns.hotfixesFor(c)
  local out = {}
  if not c then return out end
  local profs = {}
  for _, p in ipairs(c.professions or {}) do profs[#profs + 1] = p.name end
  for _, h in ipairs(ns.inbox().hotfixes or {}) do
    if not ns.db().hotfixSeen[(c.key or "") .. ":" .. tostring(h.id)] then
      local why
      if hasValue(h.classes, c.classFile) then why = c.className or c.classFile end
      if not why then for _, p in ipairs(profs) do if hasValue(h.professions, p) then why = p break end end end
      if not why and (hasValue(h.zones, c.zone) or hasValue(h.zones, c.subzone)) then why = c.zone end
      if why then out[#out + 1] = { h = h, why = why } end
    end
  end
  return out
end

local function line(text) return "  " .. text end

function ns.buildBrief()
  local c, now = ns.char(), time()
  if not c then return nil end
  local parts, seenNow = {}, {}

  -- 1. Hotfixes
  local hf = ns.hotfixesFor(c)
  if #hf > 0 then
    parts[#parts + 1] = C.amber .. "Hotfixes for you" .. C.r
    for i = 1, math.min(MAX_HOTFIXES, #hf) do
      local h = hf[i]
      parts[#parts + 1] = line(C.grey .. "[" .. tostring(h.why) .. ", " .. tostring(h.h.date or "") .. "]" .. C.r .. " " .. tostring(h.h.text))
      seenNow[#seenNow + 1] = (c.key or "") .. ":" .. tostring(h.h.id)
    end
    if #hf > MAX_HOTFIXES then parts[#parts + 1] = line(C.grey .. "+" .. (#hf - MAX_HOTFIXES) .. " more in the Waymark app" .. C.r) end
  end

  -- 2. Letters
  local arrived, coming = ns.mailFor(c.name)
  local mailLines = {}
  if call(HasNewMail) then
    local senders = { call(GetLatestThreeSenders) }
    local who = {}
    for _, s in ipairs(senders) do if safe(s) then who[#who + 1] = s end end
    mailLines[#mailLines + 1] = line("New mail" .. (#who > 0 and (" from " .. table.concat(who, ", ")) or "") .. ".")
  end
  for _, e in ipairs(arrived) do mailLines[#mailLines + 1] = line(C.teal .. "Arrived: " .. C.r .. ns.letterLine(e, now)) end
  for _, e in ipairs(coming) do mailLines[#mailLines + 1] = line("On its way: " .. ns.letterLine(e, now)) end
  for _, e in ipairs(ns.mailSentBy(c.name)) do mailLines[#mailLines + 1] = line("You sent: " .. ns.letterLine(e, now)) end
  if #mailLines > 0 then
    parts[#parts + 1] = C.amber .. "Mail" .. C.r
    for i = 1, math.min(6, #mailLines) do parts[#parts + 1] = mailLines[i] end
  end

  -- 3. Auctions
  local soon, ended = ns.auctionsEnding(c, 6 * 3600)
  if #soon + #ended > 0 then
    parts[#parts + 1] = C.amber .. "Auctions" .. C.r
    for _, a in ipairs(soon) do
      parts[#parts + 1] = line(string.format("%s x%s ends in %s%s", tostring(a.item), tostring(a.count or 1),
        a.exact and "" or "about ", ns.duration(a.expiresAt - now)))
    end
    if #ended > 0 then parts[#parts + 1] = line(#ended .. " auction" .. (#ended > 1 and "s" or "") .. " ended: unsold items come back by mail.") end
  end

  -- 4. Resets and lockouts
  local r = ns.db().resets or {}
  local resetLines = {}
  if r.weekly and r.weekly > now and r.weekly - now < 2 * 86400 then
    resetLines[#resetLines + 1] = line("Weekly reset in " .. ns.duration(r.weekly - now) .. " (" .. date("%a %H:%M", r.weekly) .. ").")
  end
  for _, s in ipairs(c.saved or {}) do
    if s.resetAt and s.resetAt > now then
      resetLines[#resetLines + 1] = line(string.format("%s: you're saved, resets in %s.", tostring(s.name), ns.duration(s.resetAt - now)))
    end
  end
  if #resetLines > 0 then
    parts[#parts + 1] = C.amber .. "Resets" .. C.r
    for _, l in ipairs(resetLines) do parts[#parts + 1] = l end
  end

  -- 5. Your plan from the phone
  local plan = ns.planFor(c.name)
  local planLines = {}
  for _, q in ipairs(plan.quests) do
    local st = ns.questStatus(q)
    if st ~= "done" then planLines[#planLines + 1] = line("Quest: " .. tostring(q.title) .. C.grey .. " (" .. st .. ")" .. C.r) end
  end
  for _, s in ipairs(plan.shopping) do
    if not ns.planDone(s.id) then
      planLines[#planLines + 1] = line(string.format("Buy: %s %d/%d", tostring(s.name), ns.bagCount(s.name), tonumber(s.count) or 1))
    end
  end
  for _, p in ipairs(plan.pins) do
    if not ns.planDone(p.id) and (not p.at or p.at > now - 3600) then
      planLines[#planLines + 1] = line(string.format("Pin: %s, %s %.0f, %.0f%s", tostring(p.label), tostring(p.zone or "?"),
        (p.x or 0) * 100, (p.y or 0) * 100, p.at and (" at " .. ns.clock(p.at)) or ""))
    end
  end
  for _, n in ipairs(plan.notes) do planLines[#planLines + 1] = line("Note: " .. tostring(n.text)) end
  if #planLines > 0 then
    parts[#parts + 1] = C.amber .. "Your plan" .. C.r
    for i = 1, math.min(10, #planLines) do parts[#parts + 1] = planLines[i] end
    if #planLines > 10 then parts[#parts + 1] = line(C.grey .. "/waymark plan shows all " .. #planLines .. C.r) end
  end

  -- 6. Sections from the 0.6 features (crew, sell list, market alerts, duels...)
  for _, fn in ipairs(ns.briefSections or {}) do
    local ok, title, lines = pcall(fn, c, now)
    if ok and title and type(lines) == "table" and #lines > 0 then
      parts[#parts + 1] = C.amber .. title .. C.r
      for i = 1, math.min(6, #lines) do parts[#parts + 1] = line(lines[i]) end
      if #lines > 6 then parts[#parts + 1] = line(C.grey .. "+" .. (#lines - 6) .. " more" .. C.r) end
    end
  end

  -- 7. Alts with full rested XP
  local alts = {}
  for _, other in pairs(ns.db().characters) do
    if other ~= c and other.name then
      local full = ns.restedFullAt(other)
      if full and full <= now then alts[#alts + 1] = other.name end
    end
  end
  if #alts > 0 then
    table.sort(alts)
    parts[#parts + 1] = C.amber .. "Alts" .. C.r
    parts[#parts + 1] = line("Rested XP is full on " .. table.concat(alts, ", ") .. ".")
  end

  if #parts == 0 then return nil, seenNow end
  return table.concat(parts, "\n"), seenNow
end

local function foot()
  local ib = ns.inbox()
  local bits = {}
  if ib.backup and ib.backup.at then bits[#bits + 1] = "Safety Net backup " .. ns.duration(time() - ib.backup.at) .. " ago" end
  if not ib.writtenAt then bits[#bits + 1] = "start Waymark on your PC for hotfixes and your phone plan" end
  bits[#bits + 1] = "/waymark brief"
  return table.concat(bits, "  ·  ")
end

function ns.showBrief(force)
  local text, seenNow = ns.buildBrief()
  if not text then
    if force then say("nothing new for this character: no letters, auctions, plan or hotfixes.") end
    return false
  end
  local c = ns.char()
  ns.showCard("brief", "Waymark · " .. tostring(c.name or "") .. "'s brief", text, { style = "brief", point = { "TOP", 0, -140 }, foot = foot() })
  for _, id in ipairs(seenNow or {}) do ns.db().hotfixSeen[id] = time() end
  return true
end

ns.command("brief", "show the Login Brief again", function() ns.showBrief(true) end)

ns.on("PLAYER_LOGIN", function()
  ns.after(5, function()
    if ns.setting("brief") then
      if ns.inCombat() then ns.briefPending = true else ns.showBrief(false) end
    end
  end)
end)
ns.on("PLAYER_REGEN_ENABLED", function()
  if ns.briefPending then ns.briefPending = nil; ns.showBrief(false) end
end)
