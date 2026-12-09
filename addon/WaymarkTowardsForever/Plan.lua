--[[
  Waymark towards Forever: the plan you made on your phone.

  On the phone (Waymark app or the PC app's page) you pick quests, build a
  shopping list, drop map pins ("meet Ana here at 21:00") and write notes.
  The PC app writes them into Inbox.lua in this folder; the game reads that file
  when you log in or type /reload. Add-ons can't go online, so this is the only
  way in, and it's how other desktop companions do it too.

  In game: the Login Brief shows the plan, pins appear on the world map, a
  reminder comes 10 minutes before a pin's time, shopping items tick themselves
  off when the items are in your bags. What you finish goes back to the phone at
  your next save (log out, /reload or /waymark sync).
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe

-- This character's plan: entries for its first name plus entries for "all characters".
function ns.planFor(name)
  local plan = (ns.inbox().plan or {}).chars or {}
  local mine, all = plan[ns.firstName(name) or ""] or {}, plan["*"] or {}
  local out = { quests = {}, shopping = {}, pins = {}, notes = {} }
  for _, src in ipairs({ mine, all }) do
    for k in pairs(out) do
      for _, e in ipairs(src[k] or {}) do out[k][#out[k] + 1] = e end
    end
  end
  for _, p in ipairs(ns.db().pins or {}) do   -- pins you dropped in game
    if ns.firstName(p.char) == ns.firstName(name) or not p.char then out.pins[#out.pins + 1] = p end
  end
  return out
end

function ns.planDone(id) return id and ns.db().planDone[id] end
local function markDone(id) if id then ns.db().planDone[id] = time() end end

----------------------------------------------------------------------
-- Quests
----------------------------------------------------------------------

local function questInLog(q)
  for _, lq in ipairs((ns.char() or {}).quests or {}) do
    if (q.questID and lq.id == q.questID) or (q.title and lq.title and lq.title:lower() == q.title:lower()) then return lq end
  end
end

function ns.questStatus(q)
  if ns.planDone(q.id) then return "done" end
  local lq = questInLog(q)
  if lq then return lq.complete and "ready to turn in" or "in your quest log" end
  -- Quest chains: can you take it yet, and where does it start?
  local id = q.questID or (ns.findQuest and q.title and ns.findQuest(q.title))
  if id and ns.canTake and ns.setting("chains") and ns.questRecord(id) then
    local st, why = ns.canTake(id)
    if st == "done" then return "done" end
    if st == "locked" or st == "notforyou" then return "not yet: " .. table.concat(why, "; ") end
    if st == "available" then return "not picked up yet, starts at " .. ns.placeText(ns.questRecord(id).start) end
  end
  return "not picked up yet"
end

ns.on("QUEST_TURNED_IN", function(questID)
  local c = ns.char()
  for _, q in ipairs(ns.planFor(c and c.name).quests) do
    if q.questID and q.questID == safe(questID) and not ns.planDone(q.id) then
      markDone(q.id)
      say("plan: \"" .. tostring(q.title) .. "\" done.")
    end
  end
end)

-- Put the planned quests that are in your log on the quest tracker.
local function watchPlanned()
  local c = ns.char()
  for _, q in ipairs(ns.planFor(c and c.name).quests) do
    if q.questID and not ns.planDone(q.id) and questInLog(q) then
      if C_QuestLog and C_QuestLog.AddQuestWatch then call(C_QuestLog.AddQuestWatch, q.questID)
      elseif GetQuestLogIndexByID and AddQuestWatch then
        local idx = call(GetQuestLogIndexByID, q.questID)
        if idx and idx > 0 then call(AddQuestWatch, idx) end
      end
    end
  end
end

----------------------------------------------------------------------
-- Shopping list
----------------------------------------------------------------------

function ns.bagCount(itemName)
  if not itemName then return 0 end
  local want, total = itemName:lower(), 0
  for bag = 0, 4 do
    local n = (C_Container and safe(call(C_Container.GetContainerNumSlots, bag))) or safe(call(GetContainerNumSlots, bag)) or 0
    for slot = 1, n do
      local link, count
      if C_Container and C_Container.GetContainerItemInfo then
        local info = call(C_Container.GetContainerItemInfo, bag, slot)
        if type(info) == "table" then link, count = safe(info.hyperlink), safe(info.stackCount) end
      else
        local _, c, _, _, _, _, l = call(GetContainerItemInfo, bag, slot)
        link, count = safe(l), safe(c)
      end
      local nm = link and link:match("%[(.-)%]")
      if nm and nm:lower() == want then total = total + (count or 1) end
    end
  end
  return total
end

local function checkShopping(announce)
  local c = ns.char()
  if not c then return end
  for _, s in ipairs(ns.planFor(c.name).shopping) do
    if not ns.planDone(s.id) then
      local have, need = ns.bagCount(s.name), tonumber(s.count) or 1
      if have >= need then
        markDone(s.id)
        if announce then say(string.format("shopping list: %s %d/%d, done.", tostring(s.name), have, need)) end
      end
    end
  end
end
ns.checkShopping = checkShopping

local bagTimer
ns.on("BAG_UPDATE_DELAYED", function()
  if bagTimer then return end
  bagTimer = true
  ns.after(2, function() bagTimer = nil; checkShopping(true) end)
end)

local function shoppingReminder()
  local c = ns.char()
  local left = {}
  for _, s in ipairs(ns.planFor(c and c.name).shopping) do
    if not ns.planDone(s.id) then
      left[#left + 1] = string.format("%s %d/%d", tostring(s.name), ns.bagCount(s.name), tonumber(s.count) or 1)
    end
  end
  if #left > 0 then say("your shopping list: " .. table.concat(left, ", ")) end
end
ns.on("MERCHANT_SHOW", shoppingReminder)
ns.on("AUCTION_HOUSE_SHOW", shoppingReminder)

----------------------------------------------------------------------
-- Map pins
----------------------------------------------------------------------

local pinFrames = {}

local function canvas()
  if not WorldMapFrame then return nil end
  if WorldMapFrame.GetCanvas then return call(WorldMapFrame.GetCanvas, WorldMapFrame) end
  return WorldMapFrame.ScrollContainer and WorldMapFrame.ScrollContainer.Child
end

function ns.refreshPins()
  for _, f in ipairs(pinFrames) do f:Hide() end
  if not ns.setting("pins") or not WorldMapFrame or not WorldMapFrame:IsShown() then return end
  local cv = canvas()
  local mapID = WorldMapFrame.GetMapID and call(WorldMapFrame.GetMapID, WorldMapFrame)
  if not cv or not mapID then return end
  local w, h = cv:GetWidth(), cv:GetHeight()
  local c, i = ns.char(), 0
  local all = {}
  for _, p in ipairs(ns.planFor(c and c.name).pins) do all[#all + 1] = p end
  for _, provider in ipairs(ns.pinProviders or {}) do   -- Quest chains add theirs
    local ok, extra = pcall(provider)
    if ok and type(extra) == "table" then for _, p in ipairs(extra) do all[#all + 1] = p end end
  end
  for _, p in ipairs(all) do
    if p.mapID == mapID and p.x and p.y and not ns.planDone(p.id) then
      i = i + 1
      local f = pinFrames[i]
      if not f then
        f = CreateFrame("Button", nil, cv)
        f:SetSize(22, 22)
        f.tex = f:CreateTexture(nil, "OVERLAY")
        f.tex:SetAllPoints()
        f.tex:SetTexture("Interface\\Icons\\INV_Misc_Map_01")
        f:SetScript("OnEnter", function(self)
          GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
          GameTooltip:AddLine("Waymark: " .. tostring(self.pin.label or "pin"), 0.95, 0.66, 0.23)
          if self.pin.at then GameTooltip:AddLine("at " .. ns.clock(self.pin.at) .. (self.pin.at < time() and " (passed)" or ""), 1, 1, 1) end
          for _, l in ipairs(self.pin.lines or {}) do GameTooltip:AddLine(l, 1, 1, 1, true) end
          GameTooltip:AddLine(string.format("%.1f, %.1f", self.pin.x * 100, self.pin.y * 100), 0.64, 0.68, 0.8)
          GameTooltip:Show()
        end)
        f:SetScript("OnLeave", function() GameTooltip:Hide() end)
        pinFrames[i] = f
      end
      f:SetParent(cv)
      f:SetFrameLevel(2000)
      f.pin = p
      f.tex:SetTexture(p.icon or "Interface\\Icons\\INV_Misc_Map_01")
      f:ClearAllPoints()
      f:SetPoint("CENTER", cv, "TOPLEFT", p.x * w, -p.y * h)
      f:Show()
    end
  end
end

local function hookMap()
  if not WorldMapFrame or ns.mapHooked then return end
  ns.mapHooked = true
  WorldMapFrame:HookScript("OnShow", ns.refreshPins)
  ns.hook(WorldMapFrame, "OnMapChanged", ns.refreshPins)
end

-- Reminders 10 minutes before a pin's time, and at the time.
local scheduled = {}
local function schedulePins()
  local c, now = ns.char(), time()
  for _, p in ipairs(ns.planFor(c and c.name).pins) do
    if p.at and p.at > now and not scheduled[p.id or p.label] then
      scheduled[p.id or p.label] = true
      local where = string.format("%s %.0f, %.0f", tostring(p.zone or "map"), (p.x or 0) * 100, (p.y or 0) * 100)
      if p.at - now > 600 then
        ns.after(p.at - now - 600, function()
          say("in 10 minutes: " .. tostring(p.label) .. " (" .. where .. ")")
          ns.alert("Waymark: in 10 min, " .. tostring(p.label))
        end)
      end
      ns.after(p.at - now, function() ns.alert("Waymark: now, " .. tostring(p.label) .. " (" .. where .. ")") end)
    end
  end
end

----------------------------------------------------------------------
-- Commands
----------------------------------------------------------------------

local function numbered(c)
  local list = {}
  local plan = ns.planFor(c and c.name)
  for _, q in ipairs(plan.quests) do list[#list + 1] = { q, "quest", tostring(q.title) .. " - " .. ns.questStatus(q) } end
  for _, s in ipairs(plan.shopping) do
    list[#list + 1] = { s, "buy", string.format("%s %d/%d%s", tostring(s.name), ns.bagCount(s.name), tonumber(s.count) or 1,
      ns.planDone(s.id) and " - done" or "") }
  end
  for _, p in ipairs(plan.pins) do
    list[#list + 1] = { p, "pin", string.format("%s (%s %.0f, %.0f)%s%s", tostring(p.label), tostring(p.zone or "?"),
      (p.x or 0) * 100, (p.y or 0) * 100, p.at and (" at " .. ns.clock(p.at)) or "", ns.planDone(p.id) and " - done" or "") }
  end
  for _, n in ipairs(plan.notes) do list[#list + 1] = { n, "note", tostring(n.text) } end
  return list
end

ns.command("plan", "the plan from your phone (quests, shopping, pins, notes)", function()
  local list = numbered(ns.char())
  if #list == 0 then say("no plan yet. Make one on your phone (Waymark > Plan), then log in again or /reload.") return end
  for i, e in ipairs(list) do say(string.format("  %d. [%s] %s", i, e[2], e[3])) end
  say("/waymark done NUMBER ticks something off.")
end)

ns.command("done", "tick off item NUMBER of /waymark plan", function(rest)
  local i = tonumber(rest)
  local list = numbered(ns.char())
  if not i or not list[i] then say("type /waymark plan, then /waymark done with the item's number.") return end
  markDone(list[i][1].id or list[i][3])
  if not list[i][1].id then list[i][1].id = list[i][3] end
  say("done: " .. list[i][3])
  ns.refreshPins()
end)

ns.command("pin", "drop a map pin here, e.g. /waymark pin meet Ana here", function(rest)
  local mapID, x, y = ns.currentMap()
  if not mapID or not x then say("can't read your position here (inside dungeons the game hides it).") return end
  local c = ns.char()
  local p = { id = "g" .. time(), mapID = mapID, x = x, y = y, zone = safe(call(GetRealZoneText)),
              label = (rest and rest ~= "") and rest or "pin", char = c and c.name, at = nil, t = time() }
  table.insert(ns.db().pins, p)
  while #ns.db().pins > 50 do table.remove(ns.db().pins, 1) end
  say(string.format("pin saved: %s (%s %.1f, %.1f). Your phone sees it after your next save.", p.label, p.zone or "?", x * 100, y * 100))
  ns.refreshPins()
end)

ns.on("PLAYER_LOGIN", function()
  hookMap()
  ns.after(3, function() checkShopping(false); watchPlanned(); schedulePins() end)
end)
ns.on("QUEST_ACCEPTED", function() ns.after(2, watchPlanned); ns.after(2, ns.refreshPins) end)
ns.pinProviders = ns.pinProviders or {}
