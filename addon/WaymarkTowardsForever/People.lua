--[[
  Waymark towards Forever: People Book.

  Remembers the players you group with (name, class, level, guild, where and
  when), your own private notes on them, and the endorsements you give and get.

  Better than a notes add-on alone:
    - search it on your phone: "the priest from Deadmines last Tuesday"
    - endorsements are POSITIVE ONLY (Kind, Skilled, Teacher, Leader, Fair loot,
      Lifesaver). There is no way to rate someone badly, and no warning lists.
    - once Waymark online is running, the server counts an endorsement only when
      both players' own records show the same run, so nobody can fake them.
      Until then they are kept here as "not checked yet".

  What it stores: only players who were in YOUR group, and only what the game
  shows anyone in a group. Your notes stay on your PC and are never sent.
  /waymark people, /waymark note NAME text, /waymark endorse
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe
local C = ns.C

local MAX_PLAYERS, MAX_RUNS, MAX_GOT = 1500, 400, 500
local RUN_MIN_SECONDS = 15 * 60

ns.ENDORSEMENTS = {
  { "kind", "Kind" }, { "skilled", "Skilled" }, { "teacher", "Teacher" },
  { "leader", "Leader" }, { "fair", "Fair loot" }, { "lifesaver", "Lifesaver" },
}
local LABEL = {}
for _, e in ipairs(ns.ENDORSEMENTS) do LABEL[e[1]] = e[2] end
ns.ENDORSE_LABEL = LABEL

local function book()
  local db = ns.db()
  db.people = db.people or {}
  local p = db.people
  p.players = p.players or {}
  p.runs = p.runs or {}
  p.given = p.given or {}
  p.got = p.got or {}
  return p
end
ns.peopleBook = book

local function count(t) local n = 0; for _ in pairs(t) do n = n + 1 end; return n end

local function prune()
  local p = book()
  while #p.runs > MAX_RUNS do table.remove(p.runs, 1) end
  while #p.got > MAX_GOT do table.remove(p.got, 1) end
  if count(p.players) > MAX_PLAYERS then
    -- forget the ones you saw longest ago and never wrote a note about
    local list = {}
    for k, v in pairs(p.players) do if not v.note then list[#list + 1] = { k, v.last or 0 } end end
    table.sort(list, function(a, b) return a[2] < b[2] end)
    for i = 1, count(p.players) - MAX_PLAYERS do if list[i] then p.players[list[i][1]] = nil end end
  end
end

local function where()
  local inside, kind = call(IsInInstance)
  local name = inside and safe(call(GetInstanceInfo)) or nil
  return name or safe(call(GetRealZoneText)), inside and kind or "world"
end

-- Records (or refreshes) one group member. Returns the entry.
local function remember(unit)
  if not call(UnitExists, unit) or not call(UnitIsPlayer, unit) then return nil end
  local name = safe(call(UnitName, unit))
  if not name or name == safe(call(UnitName, "player")) then return nil end
  local p = book()
  local e = p.players[name] or { name = name, first = time(), count = 0, places = {} }
  local _, classFile = call(UnitClass, unit)
  e.class = safe(classFile) or e.class
  e.level = safe(call(UnitLevel, unit)) or e.level
  e.guild = safe(call(GetGuildInfo, unit)) or e.guild
  e.last = time()
  e.lastChar = (ns.char() or {}).name
  local place = where()
  if place then
    e.places[place] = (e.places[place] or 0) + 0   -- known place; runs add to the count
    e.lastPlace = place
  end
  p.players[name] = e
  return e
end

local function groupUnits()
  local list = {}
  if IsInRaid and IsInRaid() then return list end
  for i = 1, 4 do if call(UnitExists, "party" .. i) then list[#list + 1] = "party" .. i end end
  return list
end

----------------------------------------------------------------------
-- Dungeon runs
----------------------------------------------------------------------

local run   -- the run in progress (not saved until it ends)

local function startRun(instance)
  run = { id = tostring(time()) .. "-" .. math.random(1000, 9999), t = time(), instance = instance,
          char = (ns.char() or {}).name, level = safe(call(UnitLevel, "player")), roster = {}, bosses = 0 }
end

local function addToRun(name, e)
  if run and name and not run.roster[name] then
    run.roster[name] = { class = e and e.class, level = e and e.level }
  end
end

local function finishRun()
  local r = run
  run = nil
  if not r then return end
  r.ended = time()
  local others = count(r.roster)
  if others == 0 then return end
  if r.bosses < 1 and r.ended - r.t < RUN_MIN_SECONDS then return end
  local p = book()
  local roster = {}
  for name, info in pairs(r.roster) do
    roster[#roster + 1] = { name = name, class = info.class, level = info.level }
    local e = p.players[name]
    if e then
      e.count = (e.count or 0) + 1
      e.places[r.instance] = (e.places[r.instance] or 0) + 1
      e.lastRun = r.ended
    end
  end
  table.sort(roster, function(a, b) return a.name < b.name end)
  r.roster = roster
  p.runs[#p.runs + 1] = r
  prune()
  if ns.chronicleRun then pcall(ns.chronicleRun, r) end
  if ns.setting("people") and ns.setting("peopleEndorse") then
    ns.after(2, function() ns.openEndorse(r) end)
  end
end
ns.finishRun = finishRun   -- for tests
function ns.currentRun() return run end

local function scanGroup()
  if not ns.setting("people") then return end
  local inside, kind = call(IsInInstance)
  local units = groupUnits()
  if inside and kind == "party" and #units > 0 and not run then startRun(safe(call(GetInstanceInfo)) or "dungeon") end
  for _, u in ipairs(units) do
    local e = remember(u)
    if e and run then addToRun(e.name, e) end
  end
end

local known = {}   -- names already in the group this session (for "met before" lines)
ns.on("GROUP_ROSTER_UPDATE", function()
  scanGroup()
  if not ns.setting("people") then return end
  local now = {}
  for _, u in ipairs(groupUnits()) do
    local n = safe(call(UnitName, u))
    if n then
      now[n] = true
      if not known[n] and ns.setting("peopleMet") then
        local e = book().players[n]
        if e and (e.count or 0) > 0 then
          local bits = { string.format("you ran %d time%s with %s", e.count, e.count > 1 and "s" or "", n) }
          if e.lastRun then bits[#bits + 1] = "last " .. date("%a %d %b", e.lastRun) .. (e.lastPlace and (" in " .. e.lastPlace) or "") end
          if e.note then bits[#bits + 1] = "your note: " .. e.note end
          say(C.teal .. "People Book:" .. C.r .. " " .. table.concat(bits, ", ") .. ".")
        end
      end
    end
  end
  known = now
  if #groupUnits() == 0 and run then finishRun() end
end)

ns.on("PLAYER_ENTERING_WORLD", function()
  local inside, kind = call(IsInInstance)
  if run and not (inside and kind == "party") then finishRun() end
  scanGroup()
end)

ns.on("ENCOUNTER_END", function(_, encounterName, _, _, success)
  if run and (success == 1 or success == true) then
    run.bosses = run.bosses + 1
    run.lastBoss = safe(encounterName)
  end
end)
ns.on("BOSS_KILL", function(_, encounterName)
  if run and not run.bossKillEvent then run.bossKillEvent = true end
end)

----------------------------------------------------------------------
-- Endorsements (positive only)
----------------------------------------------------------------------

-- Gives one endorsement for a run. Returns true when stored.
function ns.endorse(name, kind, r)
  if not LABEL[kind] or not name then return false end
  local p = book()
  r = r or p.runs[#p.runs]
  local runId = r and r.id or "none"
  for _, g in ipairs(p.given) do
    if g.to == name and g.run == runId then return false end   -- one per person per run
  end
  local g = { t = time(), to = name, kind = kind, run = runId, instance = r and r.instance, char = (ns.char() or {}).name }
  p.given[#p.given + 1] = g
  while #p.given > MAX_GOT do table.remove(p.given, 1) end
  local e = p.players[name]
  if e then e.gave = e.gave or {}; e.gave[kind] = (e.gave[kind] or 0) + 1 end
  if ns.setting("peopleTell") then ns.whisper(name, "E", kind, r and r.instance or "", runId) end
  return true
end

ns.commOn("E", function(from, f)
  if not ns.setting("people") then return end
  local kind, instance = f[1], f[2]
  if not LABEL[kind] then return end   -- unknown or negative kinds are dropped
  local p = book()
  for _, g in ipairs(p.got) do
    if g.from == from and g.run == f[3] then return end
  end
  p.got[#p.got + 1] = { t = time(), from = from, kind = kind, instance = instance ~= "" and instance or nil, run = f[3],
                        char = (ns.char() or {}).name, checked = false }
  local e = p.players[from]
  if e then e.endorsedMe = e.endorsedMe or {}; e.endorsedMe[kind] = (e.endorsedMe[kind] or 0) + 1 end
  say(string.format("%sPeople Book:%s %s endorsed you: %s%s.", C.teal, C.r, from, LABEL[kind],
    instance and instance ~= "" and (" (" .. instance .. ")") or ""))
  if ns.chronicleAdd then ns.chronicleAdd("endorsed", from .. " endorsed you: " .. LABEL[kind], nil, { from = from }) end
end)

-- The window after a run: one row per member, pick at most one endorsement each.
local win
local function makeWindow()
  local tpl = BackdropTemplateMixin and "BackdropTemplate" or nil
  local f = CreateFrame("Frame", "WaymarkEndorseFrame", UIParent, tpl)
  f:SetSize(560, 260)
  f:SetPoint("CENTER", UIParent, "CENTER", 0, 80)
  f:SetFrameStrata("DIALOG")
  f:SetMovable(true); f:EnableMouse(true); f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving); f:SetScript("OnDragStop", f.StopMovingOrSizing)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
                    edgeSize = 14, insets = { left = 3, right = 3, top = 3, bottom = 3 } })
    f:SetBackdropColor(0.04, 0.10, 0.11, 0.96)
    f:SetBackdropBorderColor(0.36, 0.78, 0.72, 1)
  end
  f.title = f:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
  f.title:SetPoint("TOPLEFT", 16, -14)
  f.sub = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
  f.sub:SetPoint("TOPLEFT", f.title, "BOTTOMLEFT", 0, -4)
  f.sub:SetText("Only good things: pick one for anyone who earned it, or skip. Nobody sees who didn't get one.")
  f.rows = {}
  for i = 1, 4 do
    local row = CreateFrame("Frame", nil, f)
    row:SetSize(530, 34)
    row:SetPoint("TOPLEFT", 14, -50 - (i - 1) * 38)
    row.label = row:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
    row.label:SetPoint("LEFT", 2, 0)
    row.label:SetWidth(110)
    row.label:SetJustifyH("LEFT")
    row.buttons = {}
    for j, e in ipairs(ns.ENDORSEMENTS) do
      local b = CreateFrame("Button", nil, row, "UIPanelButtonTemplate")
      b:SetSize(68, 22)
      b:SetPoint("LEFT", 112 + (j - 1) * 70, 0)
      b:SetText(e[2])
      b.kind = e[1]
      b:SetScript("OnClick", function()
        row.pick = (row.pick ~= e[1]) and e[1] or nil
        for _, o in ipairs(row.buttons) do
          if o.LockHighlight then if o.kind == row.pick then o:LockHighlight() else o:UnlockHighlight() end end
        end
        row.state = row.pick
      end)
      row.buttons[j] = b
    end
    f.rows[i] = row
  end
  f.send = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
  f.send:SetSize(120, 22); f.send:SetPoint("BOTTOMRIGHT", -16, 14); f.send:SetText("Endorse")
  f.skip = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
  f.skip:SetSize(90, 22); f.skip:SetPoint("RIGHT", f.send, "LEFT", -8, 0); f.skip:SetText("Skip")
  f.skip:SetScript("OnClick", function() f:Hide() end)
  f.send:SetScript("OnClick", function()
    local n = 0
    for _, row in ipairs(f.rows) do
      if row.name and row.pick and ns.endorse(row.name, row.pick, f.run) then n = n + 1 end
    end
    f:Hide()
    if n > 0 then say(string.format("%sPeople Book:%s %d endorsement%s given. Thank you for being kind.", C.teal, C.r, n, n > 1 and "s" or "")) end
  end)
  local close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  close:SetPoint("TOPRIGHT", -2, -2)
  if UISpecialFrames then table.insert(UISpecialFrames, "WaymarkEndorseFrame") end
  f:Hide()
  return f
end

function ns.openEndorse(r)
  r = r or book().runs[#book().runs]
  if not r or not r.roster or #r.roster == 0 then say("no dungeon run with a group to endorse yet.") return end
  win = win or makeWindow()
  win.run = r
  win.title:SetText("Endorse your group · " .. tostring(r.instance or "your run"))
  for i, row in ipairs(win.rows) do
    local m = r.roster[i]
    row.name, row.pick, row.state = m and m.name, nil, nil
    for _, o in ipairs(row.buttons) do if o.UnlockHighlight then o:UnlockHighlight() end end
    if m then
      row.label:SetText(m.name .. (m.level and (" " .. m.level) or ""))
      row:Show()
    else
      row:Hide()
    end
  end
  win:SetHeight(80 + #r.roster * 38 + 30)
  win:Show()
  return win
end

----------------------------------------------------------------------
-- Tooltip lines and commands
----------------------------------------------------------------------

local function kinds(t)
  local out = {}
  for k, n in pairs(t or {}) do out[#out + 1] = (LABEL[k] or k) .. (n > 1 and (" x" .. n) or "") end
  table.sort(out)
  return table.concat(out, ", ")
end

function ns.personLine(name)
  local e = name and book().players[name]
  if not e then return nil end
  local bits = {}
  if (e.count or 0) > 0 then
    bits[#bits + 1] = string.format("%d run%s together", e.count, e.count > 1 and "s" or "")
    if e.lastRun then bits[#bits + 1] = "last " .. date("%d %b", e.lastRun) .. (e.lastPlace and (", " .. e.lastPlace) or "") end
  else
    bits[#bits + 1] = "grouped " .. date("%d %b", e.last or e.first or time())
  end
  if e.gave then bits[#bits + 1] = "you endorsed: " .. kinds(e.gave) end
  if e.endorsedMe then bits[#bits + 1] = "endorsed you: " .. kinds(e.endorsedMe) end
  local line = table.concat(bits, " · ")
  if e.note then line = line .. "\nNote: " .. e.note end
  return line
end

local function tooltip(tip, unit)
  if not (ns.setting("people") and unit and call(UnitIsPlayer, unit)) then return end
  if call(UnitIsUnit, unit, "player") then return end
  local line = ns.personLine(safe(call(UnitName, unit)))
  if line then tip:AddLine("People Book: " .. line, 0.36, 0.78, 0.72, true) end
end

if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType then
  pcall(TooltipDataProcessor.AddTooltipPostCall, Enum.TooltipDataType.Unit, function(tip)
    if tip ~= GameTooltip then return end
    local _, unit = call(tip.GetUnit, tip)
    tooltip(tip, unit)
  end)
elseif GameTooltip and GameTooltip.HookScript then
  pcall(GameTooltip.HookScript, GameTooltip, "OnTooltipSetUnit", function(tip)
    local _, unit = tip:GetUnit()
    tooltip(tip, unit)
  end)
end

function ns.searchPeople(text)
  local want = (text or ""):lower()
  local out = {}
  for name, e in pairs(book().players) do
    local hay = table.concat({ name, e.class or "", e.guild or "", e.note or "", e.lastPlace or "" }, " ")
    for place in pairs(e.places or {}) do hay = hay .. " " .. place end
    local all = true
    for word in want:gmatch("%S+") do if not hay:lower():find(word, 1, true) then all = false end end
    if all then out[#out + 1] = e end
  end
  table.sort(out, function(a, b) return (a.last or 0) > (b.last or 0) end)
  return out
end

ns.command("people", "People Book: players you grouped with, e.g. /waymark people priest deadmines", function(rest)
  local list = ns.searchPeople(rest)
  if #list == 0 then say("People Book: nobody matches. It fills up as you group with players.") return end
  say(string.format("People Book: %d match%s%s", #list, #list > 1 and "es" or "", #list > 10 and " (newest 10)" or ""))
  for i = 1, math.min(10, #list) do
    local e = list[i]
    say(string.format("  %s (%s %s) - %s", e.name, tostring(e.level or "?"), tostring(e.class or ""), ns.personLine(e.name):gsub("\n", " · ")))
  end
  say("on your phone you can search in plain words: \"the priest from Deadmines last Tuesday\".")
end)

ns.command("note", "People Book: private note, e.g. /waymark note Ana great healer", function(rest)
  local name, text = (rest or ""):match("^(%S+)%s*(.-)$")
  if not name or name == "" then say("type /waymark note NAME your note (an empty note removes it).") return end
  name = name:sub(1, 1):upper() .. name:sub(2)
  local p = book()
  local e = p.players[name] or { name = name, first = time(), last = time(), count = 0, places = {} }
  e.note = (text and text ~= "") and text:sub(1, 200) or nil
  p.players[name] = e
  say(e.note and ("note saved for " .. name .. ". Only you can see it.") or ("note for " .. name .. " removed."))
end)

ns.command("endorse", "People Book: endorse your last group", function() ns.openEndorse() end)
