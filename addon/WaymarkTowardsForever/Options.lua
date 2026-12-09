--[[
  Waymark towards Forever: the options window.

  Every feature with an on/off box and a short line on what it does, plus the
  feature's own settings, in sections (Every day, Safety, Friends and groups,
  Your journey, Gold). It scrolls. The same settings as /waymark options.

  Open it with:
    - /waymark (or /wm) with nothing after it
    - the Waymark button on the minimap (left-click; drag to move it)
    - the game's options: Options > AddOns > Waymark towards Forever
]]
local _, ns = ...
local C = ns.C or {}

local TITLE = "Waymark towards Forever"

-- What the window shows, in order. kind: "toggle" (true/false) or "stepper" (a number).
-- parent: shown indented under a feature and greyed out while that feature is off.
local ROWS = {
  { section = "Every day" },
  { key = "brief", kind = "toggle", title = "Login Brief",
    text = "A card when you log in: hotfixes for your class and professions, mail, auctions, resets, your plan.",
    action = { "Show", "brief" } },
  { key = "xpguard", kind = "toggle", title = "XP Guard",
    text = "Warns before a group member makes enemies give 0 XP, and on tooltips.", action = { "Dungeons", "xp" } },
  { key = "mailclock", kind = "toggle", title = "Mail Clock",
    text = "Chat lines for when letters and auction gold arrive. Letters are still tracked for your phone.",
    action = { "Letters", "mail" } },
  { key = "pins", kind = "toggle", title = "Phone map pins",
    text = "Pins from your phone's plan on the world map.", action = { "Plan", "plan" } },
  { key = "chains", kind = "toggle", title = "Quest chains",
    text = "Can you take a quest, where it starts (NPC, zone, coordinates), the whole chain and your step in it.",
    action = { "Chains", "chains" } },
  { key = "chainPanel", kind = "toggle", parent = "chains", title = "Chains panel",
    text = "A small panel with your chains. Click a quest in your quest log to see its chain; click a line for every step." },
  { key = "chainParty", kind = "toggle", parent = "chains", title = "Share with your party",
    text = "Your party's Waymark sees your step in each chain, and you see theirs. Quest givers new in Forever are shared too." },
  { key = "chainQuestView", kind = "toggle", parent = "chains", title = "Party on one quest",
    text = "The quest you select: each party member's progress (objectives, done, can take it), where they are, and map pins." },
  { key = "chainTooltip", kind = "toggle", parent = "chains", title = "Quest givers' tooltips",
    text = "Which quests an NPC gives you now or later, and what you can turn in there." },
  { key = "chainPins", kind = "toggle", parent = "chains", title = "Next step on the map",
    text = "Pins for your chains' next steps, turn-ins, and the quests on your phone plan." },
  { key = "chainChat", kind = "toggle", parent = "chains", title = "Chat line for each step",
    text = "When you take or finish a chain step: where you are and where the next one starts." },
  { key = "verses", kind = "toggle", title = "Verses of Azeroth",
    text = "Short verses when you discover places, light a campfire or solve a riddle.", action = { "Book", "book" } },

  { section = "Safety" },
  { key = "trade", kind = "toggle", title = "Trade Shield",
    text = "Warnings on risky trades and strange COD letters, and a record of your trades.", action = { "Record", "ledger" } },
  { key = "tradeConfirm", kind = "toggle", parent = "trade", title = "Second click on risky trades",
    text = "With a stranger, or after they change the trade, your first click on Trade only shows what you give and get." },
  { key = "tradeLock", kind = "stepper", parent = "trade", title = "Cool-down after a risky change",
    text = "Seconds the Trade button (and a suspicious COD pay button) stays locked. 0 turns it off.",
    steps = { 0, 1, 2, 3, 4, 5, 7, 10 }, unit = " s" },
  { key = "blockStrangers", kind = "toggle", parent = "trade", title = "Decline trades from strangers",
    text = "Trades opened by anyone who isn't a friend, guildmate, group member or your character. Trades you start are kept." },
  { key = "giftGold", kind = "stepper", parent = "trade", title = "Big gift from a stranger",
    text = "Gold from a stranger at or above this gets a loud warning.",
    steps = { 1, 5, 10, 25, 50, 100, 250, 500, 1000 }, unit = "g" },

  { section = "Friends and groups" },
  { key = "people", kind = "toggle", title = "People Book",
    text = "Remembers who you grouped with, your private notes, and endorsements. Search it on your phone.",
    action = { "Endorse", "endorse" } },
  { key = "peopleEndorse", kind = "toggle", parent = "people", title = "Endorse after a dungeon run",
    text = "A small window after each run. Only good things: Kind, Skilled, Teacher, Leader, Fair loot, Lifesaver." },
  { key = "peopleTell", kind = "toggle", parent = "people", title = "Let them know",
    text = "Their Waymark records your endorsement (never in chat). Waymark online checks it against both records." },
  { key = "peopleMet", kind = "toggle", parent = "people", title = "\"You ran with them before\"",
    text = "A chat line when someone you know joins your group, with your note." },
  { key = "partners", kind = "toggle", title = "Quest partners",
    text = "Finds Waymark players nearby with your quests. Shares zone, level, class and quest IDs with them only.",
    action = { "Nearby", "partners" } },
  { key = "partnersMode", kind = "choice", parent = "partners", title = "Team-up card",
    text = "ask: one card with XP Guard and crowd check. list: only /waymark partners.", choices = { "ask", "list" } },
  { key = "partnersQuiet", kind = "stepper", parent = "partners", title = "Minutes between cards",
    text = "Waymark asks at most this often.", steps = { 5, 10, 15, 30, 60 }, unit = " min" },
  { key = "crew", kind = "toggle", title = "Leveling with friends",
    text = "Your crew's levels, session votes from the phone, and a warning before the 12-level XP limit.",
    action = { "Crew", "crew" } },
  { key = "crewGap", kind = "stepper", parent = "crew", title = "Ahead of the slowest friend",
    text = "Levels ahead before Waymark says so and offers crew tasks.", steps = { 1, 2, 3, 4, 5, 6, 8, 10 }, unit = " lvl" },
  { key = "crewLimit", kind = "toggle", parent = "crew", title = "Warn before the 12-level limit",
    text = "Before your next level would make dungeon enemies give your crew no kill XP. Also when a friend is close." },
  { key = "crewTasks", kind = "toggle", parent = "crew", title = "Tasks while you wait",
    text = "Help a friend's quests, professions, the crew's shopping list, an alt with full rested XP." },
  { key = "duels", kind = "toggle", title = "Ranked duels",
    text = "Records duels and agrees a ruleset with the other Waymark. Ladders and tournaments on your phone.",
    action = { "Record", "duels" } },
  { key = "duelRuleset", kind = "choice", parent = "duels", title = "Duel rules you offer",
    text = "open: anyone. level: at most 2 levels apart. bracket: same 10-level bracket.", choices = { "open", "level", "bracket" } },

  { section = "Your journey" },
  { key = "chronicle", kind = "toggle", title = "Chronicle",
    text = "Milestones of your journey for the photo book, share cards and the monthly saga.", action = { "Pages", "chronicle" } },
  { key = "chronicleShots", kind = "toggle", parent = "chronicle", title = "Screenshots at big milestones",
    text = "Levels, first boss kills, profession ranks. The same as pressing Print Screen." },
  { key = "chronicleEvery", kind = "stepper", parent = "chronicle", title = "Level screenshot every",
    text = "Levels between screenshots (the last level always gets one).", steps = { 1, 2, 5, 10 }, unit = " lvl" },
  { key = "crowd", kind = "toggle", title = "Crowd map",
    text = "Counts players seen nearby (numbers only, never names) for the quiet and busy hours on your phone.",
    action = { "Here", "crowd" } },

  { section = "Gold" },
  { key = "market", kind = "toggle", title = "Market",
    text = "Prices for what's in your bags and bank, from Blizzard's auction data and your own searches.",
    action = { "Sell list", "sell" } },
  { key = "marketSell", kind = "toggle", parent = "market", title = "Sell list",
    text = "In the Login Brief, and a line at the auction house and at vendors." },
  { key = "marketRecord", kind = "toggle", parent = "market", title = "Remember prices you see",
    text = "When you search the auction house yourself. Waymark never searches, bids or buys." },

  { section = "Waymark" },
  { key = "sounds", kind = "toggle", title = "Warning sounds", text = "A short sound with loud Trade Shield warnings." },
  { key = "minimap", kind = "toggle", title = "Minimap button", text = "Left-click opens this window. Drag it around the minimap." },
}
-- Only the settings (section headers are for the window)
local SETTINGS = {}
for _, r in ipairs(ROWS) do if r.key then SETTINGS[#SETTINGS + 1] = r end end
ns.OPTION_ROWS = SETTINGS
ns.OPTION_LAYOUT = ROWS

local views = {}   -- every built copy of the rows (window, game options panel)

local function rowByKey(key)
  for _, r in ipairs(SETTINGS) do if r.key == key then return r end end
end

local function valueText(r, v)
  if r.kind == "choice" then return tostring(v or r.choices[1]) end
  return tostring(v or 0) .. (r.unit or "")
end

-- The next choice in the list (wraps around)
local function nextChoice(r)
  local v = ns.setting(r.key)
  for i, c in ipairs(r.choices) do if c == v then return r.choices[i % #r.choices + 1] end end
  return r.choices[1]
end

-- The next step up or down from the current value.
local function step(r, dir)
  local v = tonumber(ns.setting(r.key)) or r.steps[1]
  if dir > 0 then
    for _, s in ipairs(r.steps) do if s > v then return s end end
    return r.steps[#r.steps]
  end
  for i = #r.steps, 1, -1 do if r.steps[i] < v then return r.steps[i] end end
  return r.steps[1]
end
ns.optionStep = step

local function refreshView(view)
  for _, w in ipairs(view.widgets) do
    local r = w.row
    local active = not r.parent or ns.setting(r.parent) ~= false
    if r.kind == "toggle" and w.check.SetChecked then w.check:SetChecked(ns.setting(r.key) and true or false) end
    if r.kind == "stepper" then w.value:SetText(valueText(r, ns.setting(r.key))) end
    if r.kind == "choice" then w.choice:SetText(valueText(r, ns.setting(r.key))) end
    w.state = r.kind == "toggle" and (ns.setting(r.key) and "on" or "off") or valueText(r, ns.setting(r.key))
    if w.frame.SetAlpha then w.frame:SetAlpha(active and 1 or 0.45) end
  end
end

local function refreshAll() for _, v in ipairs(views) do refreshView(v) end end
ns.refreshOptions = refreshAll

local function makeButton(parent, text, width, onClick)
  local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
  b:SetSize(width or 70, 20)
  b:SetText(text)
  b:SetScript("OnClick", onClick)
  return b
end

-- Builds the rows into `parent` (a scroll child or a plain frame). Returns the view.
local function buildRows(parent, width)
  local view = { widgets = {} }
  local y = 0
  for _, r in ipairs(ROWS) do
    if r.section then
      local h = parent:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
      h:SetPoint("TOPLEFT", parent, "TOPLEFT", 0, -(y + 6))
      h:SetText(r.section)
      if h.SetTextColor then h:SetTextColor(0.95, 0.66, 0.23) end
      y = y + 30
    else
      local indent = r.parent and 28 or 0
      local f = CreateFrame("Frame", nil, parent)
      f:SetPoint("TOPLEFT", parent, "TOPLEFT", indent, -y)
      f:SetSize(width - indent, r.parent and 40 or 44)
      local w = { row = r, frame = f }

      local label = f:CreateFontString(nil, "OVERLAY", r.parent and "GameFontHighlight" or "GameFontNormal")
      label:SetPoint("TOPLEFT", 30, -2)
      label:SetText(r.title)
      local desc = f:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
      desc:SetPoint("TOPLEFT", label, "BOTTOMLEFT", 0, -3)
      desc:SetWidth(width - indent - 30 - (r.action and 84 or 0) - ((r.kind == "stepper" or r.kind == "choice") and 96 or 0))
      desc:SetJustifyH("LEFT")
      desc:SetText((C.grey or "") .. r.text .. (C.r or ""))

      if r.kind == "toggle" then
        w.check = CreateFrame("CheckButton", nil, f, "UICheckButtonTemplate")
        w.check:SetSize(26, 26)
        w.check:SetPoint("TOPLEFT", 0, 2)
        w.check:SetScript("OnClick", function()
          ns.setSetting(r.key, not ns.setting(r.key))
          if PlaySound then pcall(PlaySound, (SOUNDKIT and SOUNDKIT.IG_MAINMENU_OPTION_CHECKBOX_ON) or 856) end
        end)
      elseif r.kind == "choice" then
        w.choice = makeButton(f, valueText(r, ns.setting(r.key)), 84, function() ns.setSetting(r.key, nextChoice(r)) end)
        w.choice:SetPoint("TOPRIGHT", f, "TOPRIGHT", -4, -4)
      else
        w.minus = makeButton(f, "-", 24, function() ns.setSetting(r.key, step(r, -1)) end)
        w.plus = makeButton(f, "+", 24, function() ns.setSetting(r.key, step(r, 1)) end)
        w.plus:SetPoint("TOPRIGHT", f, "TOPRIGHT", -4, -4)
        w.value = f:CreateFontString(nil, "OVERLAY", "GameFontHighlight")
        w.value:SetPoint("RIGHT", w.plus, "LEFT", -6, 0)
        w.value:SetWidth(40)
        w.minus:SetPoint("RIGHT", w.value, "LEFT", -6, 0)
      end
      if r.action then
        w.action = makeButton(f, r.action[1], 76, function() ns.runCommand(r.action[2]) end)
        w.action:SetPoint("TOPRIGHT", f, "TOPRIGHT", -4, -4)
      end
      view.widgets[#view.widgets + 1] = w
      y = y + (r.parent and 40 or 46)
    end
  end
  view.height = y
  views[#views + 1] = view
  refreshView(view)
  return view
end

-- A scrolling area of the given size inside `parent`; returns the frame to fill.
local function scrollArea(parent, width, height)
  local sf = CreateFrame("ScrollFrame", nil, parent, "UIPanelScrollFrameTemplate")
  sf:SetSize(width, height)
  local child = CreateFrame("Frame", nil, sf)
  child:SetSize(width - 24, 400)
  sf:SetScrollChild(child)
  return sf, child
end

----------------------------------------------------------------------
-- The window
----------------------------------------------------------------------

local win

local function makeWindow()
  local tpl = BackdropTemplateMixin and "BackdropTemplate" or nil
  local f = CreateFrame("Frame", "WaymarkOptionsFrame", UIParent, tpl)
  f:SetSize(540, 606)
  f:SetPoint("CENTER", UIParent, "CENTER", 0, 40)
  f:SetFrameStrata("DIALOG")
  f:SetClampedToScreen(true)
  f:SetMovable(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", f.StopMovingOrSizing)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
                    tile = false, edgeSize = 14, insets = { left = 3, right = 3, top = 3, bottom = 3 } })
    f:SetBackdropColor(0.04, 0.07, 0.13, 0.96)
    f:SetBackdropBorderColor(0.95, 0.66, 0.23, 1)
  end
  f.title = f:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
  f.title:SetPoint("TOPLEFT", 16, -14)
  f.title:SetText(TITLE)
  f.title:SetTextColor(0.95, 0.66, 0.23)
  f.sub = f:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  f.sub:SetPoint("TOPLEFT", f.title, "BOTTOMLEFT", 0, -4)
  f.sub:SetText("Add-on " .. tostring(ns.VERSION) .. ". Turn each feature on or off. Changes apply at once.")
  local close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  close:SetPoint("TOPRIGHT", -2, -2)

  local sf, body = scrollArea(f, 500, 500)
  sf:SetPoint("TOPLEFT", 12, -56)
  f.view = buildRows(body, 470)
  body:SetHeight(f.view.height + 10)
  f:SetHeight(500 + 56 + 50)

  f.help = makeButton(f, "Commands", 96, function() SlashCmdList.WAYMARK("help") end)
  f.help:SetPoint("BOTTOMLEFT", 16, 14)
  f.privacy = makeButton(f, "Privacy", 96, function() ns.runCommand("privacy") end)
  f.privacy:SetPoint("LEFT", f.help, "RIGHT", 8, 0)
  f.done = makeButton(f, "Done", 96, function() f:Hide() end)
  f.done:SetPoint("BOTTOMRIGHT", -16, 14)

  if UISpecialFrames then table.insert(UISpecialFrames, "WaymarkOptionsFrame") end   -- Esc closes it
  f:SetScript("OnShow", function() refreshAll() end)
  f:Hide()
  return f
end

function ns.openOptions()
  win = win or makeWindow()
  refreshAll()
  win:Show()
  return win
end

function ns.toggleOptions()
  if win and win:IsShown() then win:Hide() else ns.openOptions() end
end

----------------------------------------------------------------------
-- The game's own options (Options > AddOns)
----------------------------------------------------------------------

local function registerGameOptions()
  local panel = CreateFrame("Frame", "WaymarkGameOptionsPanel")
  panel.name = TITLE
  local title = panel:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
  title:SetPoint("TOPLEFT", 16, -16)
  title:SetText(TITLE)
  local sf, body = scrollArea(panel, 600, 540)
  sf:SetPoint("TOPLEFT", 12, -48)
  local view = buildRows(body, 560)
  body:SetHeight(view.height + 10)
  panel:SetScript("OnShow", function() refreshAll() end)
  -- changes apply at once, so the game's Okay / Defaults / Cancel have nothing to do
  panel.OnCommit, panel.OnDefault, panel.OnRefresh = function() end, function() end, refreshAll
  panel.okay, panel.cancel, panel.default, panel.refresh = function() end, function() end, function() end, refreshAll
  if Settings and Settings.RegisterCanvasLayoutCategory and Settings.RegisterAddOnCategory then
    local cat = Settings.RegisterCanvasLayoutCategory(panel, TITLE)
    Settings.RegisterAddOnCategory(cat)
    ns.gameOptionsCategory = cat
  elseif InterfaceOptions_AddCategory then
    InterfaceOptions_AddCategory(panel)
  end
  ns.gameOptionsPanel = panel
end

----------------------------------------------------------------------
-- Minimap button
----------------------------------------------------------------------

local mm

local function placeMinimap()
  if not mm then return end
  local a = math.rad(tonumber(ns.db().minimapAngle) or 200)
  local r = ((Minimap.GetWidth and Minimap:GetWidth() or 140) / 2) + 6
  mm:ClearAllPoints()
  mm:SetPoint("CENTER", Minimap, "CENTER", math.cos(a) * r, math.sin(a) * r)
end

local function makeMinimapButton()
  if not Minimap then return end
  local b = CreateFrame("Button", "WaymarkMinimapButton", Minimap)
  b:SetSize(31, 31)
  b:SetFrameStrata("MEDIUM")
  if b.SetFrameLevel and Minimap.GetFrameLevel then b:SetFrameLevel((Minimap:GetFrameLevel() or 1) + 8) end
  b:RegisterForClicks("LeftButtonUp", "RightButtonUp")
  b:RegisterForDrag("LeftButton")
  if b.SetHighlightTexture then b:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight") end
  local bg = b:CreateTexture(nil, "BACKGROUND")
  bg:SetTexture("Interface\\Minimap\\UI-Minimap-Background")
  bg:SetSize(20, 20)
  bg:SetPoint("TOPLEFT", 7, -5)
  local icon = b:CreateTexture(nil, "ARTWORK")
  icon:SetTexture("Interface\\Icons\\INV_Misc_Map_01")
  icon:SetSize(18, 18)
  icon:SetPoint("TOPLEFT", 7, -6)
  if icon.SetTexCoord then icon:SetTexCoord(0.07, 0.93, 0.07, 0.93) end
  local border = b:CreateTexture(nil, "OVERLAY")
  border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
  border:SetSize(53, 53)
  border:SetPoint("TOPLEFT")

  b:SetScript("OnClick", function(_, button)
    if button == "RightButton" then ns.runCommand("brief") else ns.toggleOptions() end
  end)
  b:SetScript("OnDragStart", function(self)
    self:SetScript("OnUpdate", function()
      local mx, my = Minimap:GetCenter()
      local cx, cy = GetCursorPosition()
      local s = (Minimap.GetEffectiveScale and Minimap:GetEffectiveScale()) or 1
      if mx and cx then
        ns.db().minimapAngle = math.deg(math.atan2(cy / s - my, cx / s - mx))
        placeMinimap()
      end
    end)
  end)
  b:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
  b:SetScript("OnEnter", function(self)
    if not GameTooltip then return end
    GameTooltip:SetOwner(self, "ANCHOR_LEFT")
    GameTooltip:AddLine(TITLE)
    GameTooltip:AddLine("Left-click: options", 1, 1, 1)
    GameTooltip:AddLine("Right-click: Login Brief", 1, 1, 1)
    GameTooltip:AddLine("Drag: move this button", 1, 1, 1)
    GameTooltip:Show()
  end)
  b:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
  mm = b
  ns.minimapButton = b
  placeMinimap()
  if ns.setting("minimap") == false then b:Hide() else b:Show() end
end

ns.onSetting(function(key, v)
  if key == "minimap" and mm then if v then mm:Show() else mm:Hide() end end
  if key == "pins" and ns.refreshPins then pcall(ns.refreshPins) end  refreshAll()
end)

ns.on("PLAYER_LOGIN", function()
  if not mm then pcall(makeMinimapButton) end
  if not ns.gameOptionsPanel then pcall(registerGameOptions) end
end)
