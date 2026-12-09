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
  lastSig = body
  return ns.send("QC", "PARTY", nil, body)
end

local function queueShare()
  if sendQueued then return end
  sendQueued = true
  ns.after(2, function() ns.chainShareNow() end)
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
  ns.refreshChainPanel()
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
