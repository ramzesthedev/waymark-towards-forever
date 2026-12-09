--[[
  Waymark towards Forever: the Quest chains panel and party sharing.

  The panel: a small window that stays on screen (drag it anywhere, "-" folds it).
  It lists your quest chains and, in a group, where every Waymark player in your
  party is in each of them. Click a quest in your quest log and the panel shows that
  quest's chain at the top. Click a chain in the panel for the full card with every
  step, where it starts and what it needs. No typing needed.

  Party sharing: Waymark sends your place in each chain to your party (add-on
  messages on the party channel, which only Waymark copies read; nothing shows in
  chat). It sends: the chain's first quest, the step you're on, whether it's in your
  log, ready, open or not yet, and how many steps you've done. When you meet a quest
  giver Waymark doesn't know (new or changed in Forever), it shares that too, so the
  whole party gets exact starts. Nothing is ever clicked, shared or accepted for you.
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe
local C = ns.C or {}

local MAX_CHAINS = 8
local party = {}        -- name -> { t, chains = { [root] = { cur, code, done, total } } }
local focus             -- quest selected in your quest log
local lastSig, sendQueued

local CODE_TEXT = { l = "in log", r = "ready to turn in", a = "can take it", w = "not yet", x = "not for them", d = "chain done" }
local CODE_COLOR = { l = "amber", r = "gold", a = "white", w = "grey", x = "red", d = "teal" }
ns.CHAIN_CODE_TEXT = CODE_TEXT

local function on() return ns.setting("chains") end
local function inGroup() return (IsInGroup and IsInGroup()) or (call(UnitExists, "party1") and true) or false end

local function partyNames()
  local list = {}
  for i = 1, 4 do
    local n = call(UnitExists, "party" .. i) and safe(call(UnitName, "party" .. i))
    if n then list[#list + 1] = n end
  end
  return list
end

-- Roots of every chain that you or a party member is on (yours first).
local function chainRoots()
  local roots, seen = {}, {}
  local function add(r) if r and not seen[r] and #roots < MAX_CHAINS then seen[r] = true; roots[#roots + 1] = r end end
  if focus and ns.questRecord(focus) then add(ns.chainOf(focus).root) end
  for _, e in ipairs(ns.myChains()) do add(e.ch.root) end
  for _, name in ipairs(partyNames()) do
    local p = party[name]
    if p then for r in pairs(p.chains) do add(r) end end
  end
  return roots
end
ns.chainRoots = chainRoots

----------------------------------------------------------------------
-- Sending and hearing chain states
----------------------------------------------------------------------

-- "root,cur,code,done,total" for each chain, joined with ";"
local function myStates()
  local parts = {}
  for _, r in ipairs(chainRoots()) do
    local s = ns.chainState(r)
    if s.total > 1 then parts[#parts + 1] = table.concat({ r, s.cur, s.code, s.done, s.total }, ",") end
  end
  return table.concat(parts, ";")
end

function ns.chainShareNow(force)
  sendQueued = false
  if not (on() and ns.setting("chainParty")) or not inGroup() then return false end
  local body = myStates()
  if body == lastSig and not force then return false end
  local sent = ns.send("QC", "PARTY", nil, body)
  if sent then lastSig = body else ns.after(2, function() ns.chainShareNow() end) end   -- busy second: try again
  return sent
end

local function queueShare()
  if sendQueued then return end
  sendQueued = true
  ns.after(2, function() ns.chainShareNow(); if ns.chainShareLog then ns.chainShareLog() end end)
end
ns.chainQueueShare = queueShare

local function parseStates(body)
  local chains = {}
  for item in (body or ""):gmatch("[^;]+") do
    local r, cur, code, done, total = item:match("^(%d+),(%d+),(%a),(%d+),(%d+)$")
    if r then chains[tonumber(r)] = { cur = tonumber(cur), code = code, done = tonumber(done), total = tonumber(total) } end
  end
  return chains
end

if ns.commOn then
  ns.commOn("QC", function(from, f)
    if not (on() and ns.setting("chainParty")) then return end
    local had = party[from]
    party[from] = { t = time(), chains = parseStates(f[1]) }
    if had == nil then lastSig = nil end   -- someone new: they need ours once
    queueShare()                           -- and our state for any chain they're on that we didn't send
    if ns.refreshChainPanel then ns.refreshChainPanel() end
  end)
  -- A quest giver someone saw: "QG|id|npc|npcID|mapID|x|y|zone|title"
  ns.commOn("QG", function(from, f)
    if not (on() and ns.setting("chainParty")) then return end
    if ns.learnGiver(f[1], from, f[2], f[3], f[4], f[5], f[6], f[7], f[8]) and ns.refreshChainPanel then ns.refreshChainPanel() end
  end)
end

-- You met a giver Waymark didn't know: tell the party (only new or changed ones).
function ns.onGiverLearned(id, e)
  if not (on() and ns.setting("chainParty")) or not inGroup() or e.by then return end
  local r = ns.QD and ns.QD.q[id]
  local classic = r and r[8] and ns.QD.npc[r[8]]
  if classic and classic[1] == e.npc then return end   -- the Classic data already has it right
  ns.send("QG", "PARTY", nil, id, e.npc, e.nid or "", e.mapID or "", e.x and string.format("%.3f", e.x) or "",
    e.y and string.format("%.3f", e.y) or "", e.zone or "", (e.t or ""):sub(1, 60))
end

function ns.partyChains() return party end

-- Where each member is in one chain: list of { name, cur, code, done, total, me }
function ns.chainMembers(root)
  local list = {}
  local s = ns.chainState(root)
  list[1] = { name = "You", me = true, cur = s.cur, code = s.code, done = s.done, total = s.total }
  for _, name in ipairs(partyNames()) do
    local p = party[name]
    local st = p and p.chains[root]
    if st then list[#list + 1] = { name = name, cur = st.cur, code = st.code, done = st.done, total = st.total }
    elseif p then list[#list + 1] = { name = name, code = "n" }
    else list[#list + 1] = { name = name, code = "?" } end
  end
  return list
end

-- A helpful line for the group: who can get a quest shared, who is ahead.
function ns.chainHints(root)
  local hints = {}
  local members = ns.chainMembers(root)
  local mine = members[1]
  for i = 2, #members do
    local m = members[i]
    if m.cur and mine.cur == m.cur and mine.code == "l" and m.code == "a" then
      hints[#hints + 1] = string.format("%s can take %s too: share it from your quest log.", m.name, ns.questTitle(m.cur))
    elseif m.done and mine.done and m.done - mine.done >= 2 then
      hints[#hints + 1] = string.format("%s is %d steps ahead of you.", m.name, m.done - mine.done)
    elseif m.done and mine.done and mine.done - m.done >= 2 then
      hints[#hints + 1] = string.format("You are %d steps ahead of %s: wait or help.", mine.done - m.done, m.name)
    end
  end
  return hints
end

----------------------------------------------------------------------
-- The panel
----------------------------------------------------------------------

local panel
local rows = {}

local function paint(code, text) return (C[CODE_COLOR[code] or "grey"] or "") .. text .. (C.r or "") end

-- The panel's lines (also used by tests): { text, questID to open on click }
function ns.chainPanelLines()
  local out = {}
  if not on() then return out end
  if focus and ns.questViewLines then
    for _, l in ipairs(ns.questViewLines(focus)) do out[#out + 1] = l end
  end
  for _, root in ipairs(chainRoots()) do
    local s = ns.chainState(root)
    if s.total > 1 then
      local tag = (focus and ns.chainOf(focus).root == root) and (C.gold .. " (selected)" .. C.r) or ""
      out[#out + 1] = { (C.amber or "") .. ns.questTitle(root) .. (C.r or "") .. string.format("  %d steps", s.total) .. tag, s.cur, header = true }
      for _, m in ipairs(ns.chainMembers(root)) do
        local text
        if m.code == "?" then text = C.grey .. m.name .. ": no Waymark" .. C.r
        elseif m.code == "n" then text = C.grey .. m.name .. ": not on this chain" .. C.r
        elseif m.code == "d" then text = m.name .. ": " .. paint("d", "all " .. m.total .. " steps done")
        else
          text = string.format("%s: step %d/%d %s - %s", m.name, (m.done or 0) + 1, m.total or 0, ns.questTitle(m.cur), paint(m.code, CODE_TEXT[m.code] or "?"))
        end
        out[#out + 1] = { "  " .. text, m.cur or s.cur }
      end
      for _, h in ipairs(ns.chainHints(root)) do out[#out + 1] = { "  " .. C.teal .. h .. C.r, s.cur } end
    end
  end
  return out
end

local function buildPanel()
  local tpl = BackdropTemplateMixin and "BackdropTemplate" or nil
  local f = CreateFrame("Frame", "WaymarkChainPanel", UIParent, tpl)
  f:SetFrameStrata("MEDIUM")
  f:SetSize(300, 60)
  f:SetClampedToScreen(true)
  f:SetMovable(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", function(self)
    self:StopMovingOrSizing()
    local p, _, rp, x, y = self:GetPoint()
    ns.db().chainPanelPos = { p, rp, x, y }
  end)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
                    edgeSize = 12, insets = { left = 3, right = 3, top = 3, bottom = 3 } })
    f:SetBackdropColor(0.04, 0.07, 0.13, 0.82)
    f:SetBackdropBorderColor(0.95, 0.66, 0.23, 0.9)
  end
  f.title = f:CreateFontString(nil, "OVERLAY", "GameFontNormal")
  f.title:SetPoint("TOPLEFT", 10, -8)
  f.title:SetText("Quest chains")
  f.fold = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
  f.fold:SetSize(20, 18)
  f.fold:SetPoint("TOPRIGHT", -6, -5)
  f.fold:SetScript("OnClick", function()
    ns.db().chainPanelFolded = not ns.db().chainPanelFolded
    ns.refreshChainPanel()
  end)
  local pos = ns.db().chainPanelPos
  if type(pos) == "table" and pos[1] then f:SetPoint(pos[1], UIParent, pos[2], pos[3], pos[4])
  else f:SetPoint("RIGHT", UIParent, "RIGHT", -40, 140) end
  return f
end

local function rowAt(i)
  local b = rows[i]
  if not b then
    b = CreateFrame("Button", nil, panel)
    b:SetSize(284, 14)
    b.text = b:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    b.text:SetAllPoints()
    b.text:SetJustifyH("LEFT")
    b:SetScript("OnClick", function(self) if self.questID then ns.showChain(self.questID) end end)
    rows[i] = b
  end
  return b
end

function ns.refreshChainPanel()
  if not ns.db() then return end
  local lines = (on() and ns.setting("chainPanel")) and ns.chainPanelLines() or {}
  if #lines == 0 or ns.inCombat() then
    if panel then panel:Hide() end
    return
  end
  panel = panel or buildPanel()
  local folded = ns.db().chainPanelFolded
  panel.fold:SetText(folded and "+" or "-")
  for _, b in ipairs(rows) do b:Hide() end
  local shown = folded and 0 or math.min(#lines, 24)
  for i = 1, shown do
    local b = rowAt(i)
    b:ClearAllPoints()
    b:SetPoint("TOPLEFT", panel, "TOPLEFT", 10, -10 - i * 15)
    b.text:SetText(lines[i][1])
    b.questID = lines[i][2]
    b:Show()
  end
  panel.title:SetText("Quest chains" .. (folded and string.format(" (%d)", #lines) or ""))
  panel:SetHeight(32 + shown * 15)
  panel:Show()
  panel.lines = lines
end

----------------------------------------------------------------------
-- Click a quest in your quest log: the panel follows it
----------------------------------------------------------------------

function ns.chainFocus(id)
  id = tonumber(id)
  if not id or id == focus then return end
  focus = id
  if ns.chainViewQuest then ns.chainViewQuest(id) else ns.refreshChainPanel() end
end

local function fromLogIndex(i)
  if type(i) ~= "number" or i <= 0 then return end
  if C_QuestLog and C_QuestLog.GetInfo then
    local info = call(C_QuestLog.GetInfo, i)
    if type(info) == "table" and info.questID then return ns.chainFocus(info.questID) end
  end
  local id = select(8, call(GetQuestLogTitle, i))
  ns.chainFocus(id)
end

ns.hook("SelectQuestLogEntry", fromLogIndex)                       -- Classic quest log
ns.hook("QuestMapFrame_ShowQuestDetails", function(id) ns.chainFocus(id) end)   -- newer quest log
if C_QuestLog then ns.hook(C_QuestLog, "SetSelectedQuest", function(id) ns.chainFocus(id) end) end

----------------------------------------------------------------------
-- Quest view: one quest, every party member (status, objectives, where they are)
----------------------------------------------------------------------

local logs = {}      -- name -> { t, quests = { [id] = { c = complete, o = { {have, need}, ... } } } }
local answers = {}   -- name -> { [id] = { code, why, t } }
local lastLogSig

-- Your quest log as "id:have/need.have/need:c" entries (the viewed quest first)
local function logEntries()
  local list = {}
  local quests = (ns.char() or {}).quests or {}
  local function entry(q)
    local o = {}
    for _, ob in ipairs(q.objectives or {}) do
      o[#o + 1] = (tonumber(ob.have) or (ob.done and 1 or 0)) .. "/" .. (tonumber(ob.need) or 1)
    end
    return q.id .. ":" .. table.concat(o, ".") .. ":" .. (q.complete and "1" or "0")
  end
  for _, q in ipairs(quests) do if q.id == focus then list[#list + 1] = entry(q) end end
  for _, q in ipairs(quests) do if q.id and q.id ~= focus then list[#list + 1] = entry(q) end end
  return list
end

local function parseLog(body)
  local out = {}
  for item in (body or ""):gmatch("[^;]+") do
    local id, objs, c = item:match("^(%d+):([%d/%.]*):([01])$")
    if id then
      local o = {}
      for h, n in objs:gmatch("(%d+)/(%d+)") do o[#o + 1] = { tonumber(h), tonumber(n) } end
      out[tonumber(id)] = { c = c == "1", o = o }
    end
  end
  return out
end

function ns.chainShareLog(force)
  if not (on() and ns.setting("chainParty")) or not inGroup() then return false end
  local body, parts = "", logEntries()
  for _, e in ipairs(parts) do
    if #body + #e + 1 > 220 then break end
    body = body == "" and e or (body .. ";" .. e)
  end
  if body == lastLogSig and not force then return false end
  local sent = ns.send("QO", "PARTY", nil, body)
  if sent then lastLogSig = body else ns.after(2, function() ns.chainShareLog() end) end
  return sent
end

-- Ask your party's Waymark about one quest they may not have in their log.
function ns.askParty(id)
  id = tonumber(id)
  if not id or not (on() and ns.setting("chainParty")) or not inGroup() then return false end
  return ns.send("QQ", "PARTY", nil, id)
end

if ns.commOn then
  ns.commOn("QO", function(from, f)
    if not (on() and ns.setting("chainParty")) then return end
    if not logs[from] then lastLogSig = nil; ns.after(2, function() ns.chainShareLog() end) end
    logs[from] = { t = time(), quests = parseLog(f[1]) }
    if ns.refreshChainPanel then ns.refreshChainPanel() end
  end)
  ns.commOn("QQ", function(from, f)
    if not (on() and ns.setting("chainParty")) then return end
    local id = tonumber(f[1])
    if not id then return end
    local st, why = ns.canTake(id)
    ns.whisper(from, "QA", id, ns.statusCode(st), (table.concat(why or {}, "; ")):sub(1, 90))
  end)
  ns.commOn("QA", function(from, f)
    if not (on() and ns.setting("chainParty")) then return end
    local id = tonumber(f[1])
    if not id then return end
    answers[from] = answers[from] or {}
    answers[from][id] = { code = f[2], why = (f[3] ~= "" and f[3]) or nil, t = time() }
    if ns.refreshChainPanel then ns.refreshChainPanel() end
  end)
end

local function unitOf(name)
  for i = 1, 4 do if safe(call(UnitName, "party" .. i)) == name then return "party" .. i end end
end

-- Where a party member is: mapID, x, y, zone name (nil inside instances, where the game hides it)
function ns.memberPosition(name)
  local unit = unitOf(name)
  if not unit or not C_Map then return nil end
  local mapID = safe(call(C_Map.GetBestMapForUnit, unit))
  if not mapID then return nil end
  local pos = call(C_Map.GetPlayerMapPosition, mapID, unit)
  if not (pos and pos.GetXY) then return nil end
  local x, y = call(pos.GetXY, pos)
  x, y = safe(x), safe(y)
  if not x or (x == 0 and y == 0) then return nil end
  local info = C_Map.GetMapInfo and call(C_Map.GetMapInfo, mapID)
  return mapID, x, y, type(info) == "table" and safe(info.name) or nil
end

local function objText(o)
  local t = {}
  for _, e in ipairs(o or {}) do t[#t + 1] = e[1] .. "/" .. e[2] end
  return table.concat(t, ", ")
end

----------------------------------------------------------------------
-- Party members WITHOUT Waymark: what the game itself can tell
--   - whether they have a quest that is in YOUR log (the game's own check)
--   - when you share a quest (/waymark share), the game's reply: done it,
--     already on it, not eligible, accepted, declined, log full, too far
-- What no add-on can know about them: their objective counts, quests not in
-- your log, and which quests they finished (unless a share tells you).
----------------------------------------------------------------------

local pushed = {}   -- name -> { [id] = { code, why, t } } from the game's replies to a quest share
local pushQuest, pushAt

local function unitOnQuest(unit, id)
  if not unit then return nil end
  local mine = false   -- the game answers reliably only for quests in your own log
  for _, q in ipairs((ns.char() or {}).quests or {}) do if q.id == id then mine = true end end
  if not mine then return nil end
  if C_QuestLog and C_QuestLog.IsUnitOnQuest then
    local v = call(C_QuestLog.IsUnitOnQuest, unit, id)
    if v ~= nil then return safe(v) and true or false end
  end
  if type(UnitIsOnQuest) == "function" and type(GetQuestLogIndexByID) == "function" then
    local idx = call(GetQuestLogIndexByID, id)
    if idx and idx > 0 then local v = safe(call(UnitIsOnQuest, idx, unit)); return v == 1 or v == true end
  end
  return nil
end
ns.unitOnQuest = unitOnQuest

-- One member's state on a quest: code, detail text
function ns.memberOnQuest(name, id)
  local lg = logs[name] and logs[name].quests[id]
  if lg then return lg.c and "r" or "l", objText(lg.o) end
  local a = answers[name] and answers[name][id]
  if a then return a.code, a.why end
  local pr = pushed[name] and pushed[name][id]
  if pr and time() - pr.t < 1800 then return pr.code, pr.why end
  for _, st in pairs((party[name] or {}).chains or {}) do
    if st.cur == id then return st.code end
  end
  local waymark = logs[name] or party[name]
  local onIt = unitOnQuest(unitOf(name), id)
  if onIt then return "l", waymark and nil or "(no Waymark: progress unknown)" end
  if waymark then return nil, "asking..." end
  if onIt == false then return "o", "(no Waymark: /wm share asks the game if they can take it)" end
  return "?", nil
end

-- The game's answers to a quest share, as patterns ("%s has completed that quest." -> "^(.+) has completed that quest%.$")
local PUSH = {
  { "ERR_QUEST_PUSH_ALREADY_DONE_S", "%s has completed that quest.", "d", "has done it (the game says)" },
  { "ERR_QUEST_PUSH_ONQUEST_S", "%s is already on that quest.", "l", "(no Waymark: progress unknown)" },
  { "ERR_QUEST_PUSH_INVALID_S", "%s is not eligible for that quest.", "x", "level, class, race or an earlier quest (the game says)" },
  { "ERR_QUEST_PUSH_ACCEPTED_S", "%s has accepted your quest.", "l", "accepted your share" },
  { "ERR_QUEST_PUSH_DECLINED_S", "%s has declined your quest.", "a", "declined your share" },
  { "ERR_QUEST_PUSH_LOG_FULL_S", "%s's quest log is full.", "a", "quest log is full" },
  { "ERR_QUEST_PUSH_TOO_FAR_S", "%s is too far away to receive your quest.", nil, "too far away to share" },
  { "ERR_QUEST_PUSH_BUSY_S", "%s is busy.", nil, "busy, share again" },
}
local function toPattern(fmt)
  fmt = fmt:gsub("%%%d%$s", "%%s")                      -- "%1$s" -> "%s"
  fmt = fmt:gsub("([%^%$%(%)%.%[%]%*%+%-%?])", "%%%1")  -- escape pattern characters
  fmt = fmt:gsub("%%s", "(.+)")
  return "^" .. fmt .. "$"
end

ns.on("CHAT_MSG_SYSTEM", function(msg)
  msg = safe(msg)
  if type(msg) ~= "string" or not pushQuest or time() - (pushAt or 0) > 30 then return end
  for _, e in ipairs(PUSH) do
    local fmt = type(_G[e[1]]) == "string" and _G[e[1]] or e[2]
    local who = msg:match(toPattern(fmt))
    if who then
      who = ns.shortName(who) or who
      pushed[who] = pushed[who] or {}
      local old = pushed[who][pushQuest]
      pushed[who][pushQuest] = { code = e[3] or (old and old.code) or "o", why = e[4], t = time() }
      if ns.refreshChainPanel then ns.refreshChainPanel() end
      return
    end
  end
end)

-- Share a quest from your log with your party (the game's own Share button).
local function logIndex(id)
  if type(GetQuestLogIndexByID) == "function" then return call(GetQuestLogIndexByID, id) end
  if C_QuestLog and C_QuestLog.GetLogIndexForQuestID then return call(C_QuestLog.GetLogIndexForQuestID, id) end
end

function ns.shareQuest(id)
  id = tonumber(id)
  local inLog = false
  for _, q in ipairs((ns.char() or {}).quests or {}) do if q.id == id then inLog = true end end
  if not id or not inLog then return false, "it isn't in your quest log" end
  if not inGroup() then return false, "you're not in a group" end
  if type(QuestLogPushQuest) ~= "function" then return false, "this game version has no quest sharing" end
  if C_QuestLog and C_QuestLog.SetSelectedQuest then call(C_QuestLog.SetSelectedQuest, id)
  else
    local idx = logIndex(id)
    if idx and idx > 0 then call(SelectQuestLogEntry, idx) end
  end
  pushQuest, pushAt = id, time()
  call(QuestLogPushQuest)
  return true
end

local VIEW_TEXT = { l = "on it", r = "ready to turn in", a = "can take it", w = "not yet", x = "can't take it", d = "done",
                    o = "not on it", ["?"] = "no Waymark" }

-- The quest view's lines: { text, questID }
function ns.questViewLines(id)
  id = tonumber(id)
  local out = {}
  if not id or not on() or not ns.setting("chainQuestView") then return out end
  out[#out + 1] = { (C.gold or "") .. "Quest: " .. ns.questTitle(id) .. (C.r or ""), id, header = true }
  local st = ns.canTake(id)
  local mine
  for _, q in ipairs((ns.char() or {}).quests or {}) do if q.id == id then mine = q end end
  local o = {}
  for _, ob in ipairs((mine or {}).objectives or {}) do if ob.need then o[#o + 1] = { ob.have or 0, ob.need } end end
  local code = ns.statusCode(st)
  out[#out + 1] = { "  You: " .. paint(code, VIEW_TEXT[code] or st) .. ((#o > 0) and (" " .. objText(o)) or ""), id }
  for _, name in ipairs(partyNames()) do
    local c, detail = ns.memberOnQuest(name, id)
    local line = "  " .. name .. ": " .. (c and paint(c, VIEW_TEXT[c] or c) or C.grey .. "asking..." .. C.r)
    if detail and detail ~= "asking..." and detail ~= "" then line = line .. " " .. detail end
    local mapID, x, y, zone = ns.memberPosition(name)
    if mapID then line = line .. C.grey .. string.format(" - %s %.1f, %.1f", zone or ("map " .. mapID), x * 100, y * 100) .. C.r end
    out[#out + 1] = { line, id }
  end
  return out
end
ns.CHAIN_VIEW_TEXT = VIEW_TEXT

function ns.chainViewQuest(id)
  focus = tonumber(id) or focus
  lastLogSig = nil
  ns.askParty(focus)
  ns.chainShareLog()
  ns.refreshChainPanel()
end

-- Pins: party members who are on the viewed quest, where they stand.
table.insert(ns.pinProviders, function()
  local list = {}
  if not (focus and on() and ns.setting("chainQuestView") and ns.setting("chainPins")) then return list end
  for _, name in ipairs(partyNames()) do
    local c, detail = ns.memberOnQuest(name, focus)
    if c == "l" or c == "r" then
      local mapID, x, y, zone = ns.memberPosition(name)
      if mapID then
        list[#list + 1] = { id = "party" .. name, mapID = mapID, x = x, y = y, zone = zone,
                            label = name .. ": " .. ns.questTitle(focus), icon = "Interface\\Icons\\INV_Misc_GroupNeedMore",
                            lines = { (VIEW_TEXT[c] or "") .. ((detail and detail ~= "") and (" " .. detail) or "") } }
      end
    end
  end
  return list
end)

ns.command("share", "share a quest from your log with the party and see who can take it: /waymark share [NAME]", function(rest)
  local id = (rest and rest ~= "") and ns.findQuest(rest) or focus
  local ok, why = ns.shareQuest(id)
  if not ok then say("can't share " .. (id and ns.questTitle(id) or "that") .. ": " .. tostring(why) .. ".") return end
  focus = id
  say("sharing " .. ns.questTitle(id) .. ". The game's answers (done it, on it, not eligible) show in the Quest chains panel.")
  ns.after(3, ns.refreshChainPanel)
end)

ns.command("quest", "one quest, every party member: /waymark quest NAME (or the selected quest)", function(rest)
  local id = (rest and rest ~= "") and ns.findQuest(rest) or focus
  if not id then say("select a quest in your quest log, or type /waymark quest NAME.") return end
  ns.chainViewQuest(id)
  for _, l in ipairs(ns.questViewLines(id)) do say(l[1]) end
  if not inGroup() then say("not in a group: party members show here when you are.") end
end)

-- Keep positions fresh while the panel shows a quest in a group.
if C_Timer and C_Timer.NewTicker then
  C_Timer.NewTicker(5, function()
    if panel and panel:IsShown() and focus and inGroup() and ns.setting("chainQuestView") then ns.refreshChainPanel() end
  end)
end

----------------------------------------------------------------------
-- When to refresh and share
----------------------------------------------------------------------

local refreshQueued
local function soon()
  if refreshQueued then return end
  refreshQueued = true
  ns.after(1.5, function()
    refreshQueued = false
    ns.refreshChainPanel()
    queueShare()
  end)
end

for _, e in ipairs({ "QUEST_LOG_UPDATE", "QUEST_TURNED_IN", "QUEST_ACCEPTED", "PLAYER_LEVEL_UP" }) do ns.on(e, soon) end
ns.on("GROUP_ROSTER_UPDATE", function()
  local now = {}
  for _, n in ipairs(partyNames()) do now[n] = true end
  for n in pairs(party) do if not now[n] then party[n] = nil end end   -- left the group
  for _, t in ipairs({ logs, answers }) do for n in pairs(t) do if not now[n] then t[n] = nil end end end
  lastLogSig = nil
  lastSig = nil
  soon()
end)
ns.on("PLAYER_REGEN_DISABLED", function() if panel then panel:Hide() end end)
ns.on("PLAYER_REGEN_ENABLED", function() ns.after(1, ns.refreshChainPanel) end)
ns.on("PLAYER_LOGIN", function() ns.after(6, soon) end)
if ns.onSetting then
  ns.onSetting(function(k) if k == "chains" or k == "chainPanel" or k == "chainParty" then lastSig = nil; ns.refreshChainPanel() end end)
end

ns.command("panel", "show or hide the Quest chains panel", function()
  ns.setSetting("chainPanel", not ns.setting("chainPanel"))
  say("Quest chains panel " .. (ns.setting("chainPanel") and "on" or "off") .. ".")
  ns.refreshChainPanel()
end)

ns.command("party", "Quest chains: where everyone in your party is in each chain", function()
  if not inGroup() then say("you're not in a group. /waymark chains lists your own chains.") return end
  local lines = ns.chainPanelLines()
  if #lines == 0 then say("no quest chains in your party yet.") return end
  for _, l in ipairs(lines) do say(l[1]) end
end)
