-- Fake WoW API to run the Waymark addon outside the game (Lua 5.1).
-- Loads every file in the .toc in order, fires events like the game would, and
-- checks what the addon stored and showed. run_addon_test.py drives it.
local T = 1733390000
function time() return T end
local function advance(sec) T = T + sec end
local printed, alerts, sounds = {}, {}, 0
DEFAULT_CHAT_FRAME = { AddMessage = function(_, m) printed[#printed+1] = m end }
UIErrorsFrame = { AddMessage = function(_, m) alerts[#alerts+1] = m end }
function PlaySound() sounds = sounds + 1 end
SOUNDKIT = { RAID_WARNING = 8959, IG_QUEST_LOG_OPEN = 844 }
function date(fmt, t) return os.date(fmt, t or T) end
function GetTime() return T end
function issecretvalue(v) return v == "SECRET" end
math.randomseed(1)

-- ---------------------------------------------------------------- frames
local function mockObject(kind)
  local o = { kind = kind, shown = false, scripts = {}, points = {}, text = nil }
  return setmetatable(o, { __index = function(t, k)
    if k == "Show" then return function(s) s.shown = true end end
    if k == "Hide" then return function(s) s.shown = false end end
    if k == "IsShown" then return function(s) return s.shown end end
    if k == "SetText" then return function(s, x) s.text = x end end
    if k == "GetText" then return function(s) return s.text end end
    if k == "GetStringHeight" then return function(s) local n = 1; for _ in tostring(s.text or ""):gmatch("\n") do n = n + 1 end; return n * 14 end end
    if k == "SetScript" then return function(s, e, fn) s.scripts[e] = fn end end
    if k == "HookScript" then return function(s, e, fn) s.scripts[e] = fn end end
    if k == "CreateFontString" or k == "CreateTexture" then return function() return mockObject(k) end end
    if k == "GetWidth" then return function() return 1000 end end
    if k == "GetHeight" then return function() return 700 end end
    if k == "SetPoint" then return function(s, ...) s.points[#s.points+1] = { ... } end end
    return function() end
  end })
end
UIParent = mockObject("UIParent")
UISpecialFrames = {}
local registered, onEvent = {}, nil
local frames = {}
function CreateFrame(kind, name)
  local f = mockObject(kind)
  f.RegisterEvent = function(_, e) registered[e] = true end
  f.SetScript = function(s, e, fn) s.scripts[e] = fn; if e == "OnEvent" then onEvent = fn end end
  if name then _G[name] = f end
  frames[#frames+1] = f
  return f
end
BackdropTemplateMixin = {}
GameTooltip = mockObject("GameTooltip")
GameTooltip.lines = {}
GameTooltip.AddLine = function(s, l) s.lines[#s.lines+1] = l end
GameTooltip.HookScript = function(s, e, fn) s.scripts[e] = fn end

-- hooksecurefunc: post-hooks like the game
function hooksecurefunc(t, name, fn)
  if type(t) == "string" then t, name, fn = _G, t, name end
  local orig = t[name]
  t[name] = function(...) local r = { orig(...) }; fn(...); return unpack(r) end
end

-- ---------------------------------------------------------------- player
local level = 14
local units = {
  player = { name = "Andrei", level = 14, guid = "Player-0000-0A1B2C3D" },
  pet = { name = "Wolf", level = 14 },
}
function UnitName(u) local x = units[u]; return x and x.name end
function UnitGUID(u) local x = units[u]; return x and x.guid end
function UnitLevel(u) if u == "player" then return level end local x = units[u]; return x and x.level end
function UnitExists(u) return units[u] ~= nil end
function UnitIsPlayer(u) local x = units[u]; return x and (x.player or u == "player" or u:find("^party")) and true or false end
function UnitCanAttack(_, u) local x = units[u]; return x and x.enemy or false end
function UnitIsDead() return false end
function UnitIsUnit(a, b) return a == b end
function UnitInParty(u) return u:find("^party") ~= nil end
function UnitIsInMyGuild(u) local x = units[u]; return x and x.guild or false end
function UnitAffectingCombat() return false end
function UnitClass() return "Hunter", "HUNTER" end
function UnitRace() return "Human", "Human" end
function UnitFactionGroup() return "Alliance" end
function UnitCreatureFamily() return "Wolf" end
function GetBindLocation() return "Goldshire" end
function UnitXP() return 4200 end
function UnitXPMax() return 12900 end
function GetXPExhaustion() return 1500 end
local resting = false
function IsResting() return resting end
function GetMaxPlayerLevel() return 60 end
function GetMoney() return 34567 end
function GetGuildInfo() return "Lanternwatch" end
local zone, subzone = "Westfall", "SECRET"     -- pretend a secret value at first
function GetRealZoneText() return zone end
function GetSubZoneText() return subzone end
local instance = { false, "none" }
function IsInInstance() return instance[1], instance[2] end
function GetInstanceInfo() return instance.name end
function IsInRaid() return false end
function GetRealmName() return "Normal" end
function GetBuildInfo() return "1.60.1", "71139", "Nov 25 2026", 16001 end
function InCombatLockdown() return false end
local reloaded = false
function ReloadUI() reloaded = true end
function GetNumSavedInstances() return 1 end
function GetSavedInstanceInfo(i) return "Onyxia's Lair", 1234, 3 * 86400, 9, true, false, false, true, 40, "Normal" end
C_DateAndTime = { GetSecondsUntilWeeklyReset = function() return 30 * 3600 end, GetSecondsUntilDailyReset = function() return 5 * 3600 end }
local pos = { 0.45678, 0.61234 }
local mapID = 1436
C_Map = {
  GetBestMapForUnit = function() return mapID end,
  GetPlayerMapPosition = function() return { GetXY = function() return pos[1], pos[2] end } end,
}
local bags = { [0] = {}, {}, {}, {}, {} }
C_Container = {
  GetContainerNumFreeSlots = function(bag) return bag == 0 and 4 or 2 end,
  GetContainerNumSlots = function(bag) return 4 end,
  GetContainerItemInfo = function(bag, slot) local it = bags[bag][slot]; if it then return { hyperlink = it[1], stackCount = it[2] } end end,
}
function GetProfessions() return 1, 2 end
function GetProfessionInfo(i) if i == 1 then return "Skinning", nil, 72, 150 else return "Leatherworking", nil, 60, 150 end end
local ITEMS = {
  [5]  = { "|cffffffff|Hitem:2300::::::::14:::::::|h[Embossed Leather Vest]|h|r", "Embossed Leather Vest", 1, 12, 52, 70 },
  [16] = { "|cffffffff|Hitem:15925::::::::14:::::::|h[Quarter Staff]|h|r", "Quarter Staff", 1, 13, 20, 75 },
  [18] = { "|cffffffff|Hitem:3027::::::::14:::::::|h[Laminated Recurve Bow]|h|r", nil, nil, nil, 60, 60 }, -- not cached yet
  [2]  = { "SECRET" },                                                                                  -- hidden value
}
function GetInventoryItemLink(_, slot) local i = ITEMS[slot]; return i and i[1] end
local SELL = { [2589] = 13 }   -- Linen Cloth sells for 13c
C_Item = { GetItemInfo = function(link)
  if type(link) == "number" then return "Item" .. link, nil, 1, 5, nil, nil, nil, nil, nil, nil, SELL[link] end
  for _, i in pairs(ITEMS) do if i[1] == link and i[2] then return i[2], link, i[3], i[4] end end
end }
function GetInventoryItemDurability(slot) local i = ITEMS[slot]; if i and i[5] then return i[5], i[6] end end
local objHave = 3
local questLog = { { isHeader = true, title = "Westfall" }, { questID = 101, title = "The Killing Fields", level = 14 },
                   { questID = 102, title = "Red Leather Bandanas", level = 15 } }
C_QuestLog = {
  GetNumQuestLogEntries = function() return #questLog end,
  GetInfo = function(i) return questLog[i] end,
  IsComplete = function(id) return id == 101 end,
  GetQuestObjectives = function(id)
    if id == 101 then return { { text = "Harvest Watcher slain", finished = true, numFulfilled = 20, numRequired = 20 } } end
    return { { text = "Red Leather Bandana", finished = false, numFulfilled = objHave, numRequired = 15 } }
  end,
  AddQuestWatch = function(id) WATCHED = id end,
}
local timers = {}
C_Timer = {
  After = function(sec, fn) timers[#timers+1] = { at = T + sec, fn = fn } end,
  NewTicker = function(sec, fn) local tk = { sec = sec, fn = fn, Cancel = function(s) s.dead = true end }; TICKERS[#TICKERS+1] = tk; return tk end,
}
TICKERS = {}
local function runTimers()
  local ran = true
  while ran do
    ran = false
    table.sort(timers, function(a, b) return a.at < b.at end)
    for i, t in ipairs(timers) do
      if t.at <= T then table.remove(timers, i); t.fn(); ran = true; break end
    end
  end
end
local function tick() for _, tk in ipairs(TICKERS) do if not tk.dead then tk.fn() end end end
SlashCmdList = {}

-- mail
local sendSlots, sendMoney, sendCOD = {}, 0, 0
function GetSendMailItem(i) local s = sendSlots[i]; if s then return s[1], nil, nil, s[2] end end
function GetSendMailMoney() return sendMoney end
function GetSendMailCOD() return sendCOD end
function SendMail() end
local hasNewMail = false
function HasNewMail() return hasNewMail end
function GetLatestThreeSenders() return "Ana" end
local inbox = {}
function GetInboxNumItems() return #inbox end
function GetInboxHeaderInfo(i) local m = inbox[i]; return nil, nil, m.sender, m.subject, m.money, m.cod, 30, m.items and #m.items > 0 end
function GetInboxItem(i, a) local it = (inbox[i].items or {})[a]; if it then return it[1], it[3], nil, it[2] end end
function TakeInboxMoney() end
function TakeInboxItem() end
function AutoLootMailItem() end
MailFrame = mockObject("MailFrame")
ERR_AUCTION_SOLD_S = "A buyer has been found for your auction of %s."
ERR_AUCTION_EXPIRED_S = "Your auction of %s has expired."
ERR_TRADE_COMPLETE = "Trade complete."
C_FriendList = { IsFriend = function() return false end, GetFriendInfo = function() return nil end }
-- auction house (retail style)
local owned = {}
C_AuctionHouse = {
  PostItem = function() end, PostCommodity = function() end,
  GetNumOwnedAuctions = function() return #owned end,
  GetOwnedAuctionInfo = function(i) return owned[i] end,
}
C_Item.GetItemName = function(loc) return loc.name end
-- trade
local trade = { mine = { money = 0, items = {} }, theirs = { money = 0, items = {} } }
function GetPlayerTradeMoney() return trade.mine.money end
function GetTargetTradeMoney() return trade.theirs.money end
function GetTradePlayerItemInfo(i) local it = trade.mine.items[i]; if it then return it[1], nil, it[2], 1 end end
function GetTradeTargetItemInfo(i) local it = trade.theirs.items[i]; if it then return it[1], nil, it[2], 1 end end
function GetTradePlayerItemLink() return nil end
function GetTradeTargetItemLink() return nil end
local accepts, cancels = 0, 0
function AcceptTrade() accepts = accepts + 1 end
function CancelTrade() cancels = cancels + 1 end
function InitiateTrade() end
function UnitInRaid() return nil end
-- the game's Trade button: its own OnClick calls AcceptTrade (needs your click)
local function button(name)
  local b = { enabled = true, scripts = {} }
  function b:Enable() self.enabled = true end
  function b:Disable() self.enabled = false end
  function b:IsEnabled() return self.enabled end
  function b:GetScript(e) return self.scripts[e] end
  function b:SetScript(e, fn) self.scripts[e] = fn end
  function b:Click() if self.enabled and self.scripts.OnClick then self.scripts.OnClick(self, "LeftButton") end end
  if name then _G[name] = b end
  return b
end
local tradeBtn = button("TradeFrameTradeButton")
local gameTradeClick = function() AcceptTrade() end
tradeBtn.scripts.OnClick = gameTradeClick
-- StaticPopup (COD "pay?" box)
local popup = { text = mockObject("FontString"), button1 = button(), shown = false }
function popup:IsShown() return self.shown end
function StaticPopup_Show(which) popup.which, popup.shown = which, true; popup.text:SetText("Pay 50g COD?"); popup.button1:Enable(); return popup end
function StaticPopup_FindVisible(which) if popup.shown and popup.which == which then return popup end end
function StaticPopup_Resize() end
InboxFrame = { openMailID = nil }
-- minimap and the game's options (Options > AddOns)
Minimap = mockObject("Minimap")
Settings = { RegisterCanvasLayoutCategory = function(panel, name) Settings.registered = name; Settings.panel = panel; return { name = name } end,
             RegisterAddOnCategory = function(cat) Settings.addon = cat end }
-- party
function InviteUnit() end
C_PartyInfo = { InviteUnit = function() end }
WorldMapFrame = mockObject("WorldMapFrame")
WorldMapFrame.GetMapID = function() return mapID end
WorldMapFrame.GetCanvas = function() return mockObject("canvas") end
WorldMapFrame.OnMapChanged = function() end
function GetSpellInfo(id) if id == 818 then return "Basic Campfire" end end

-- 0.6: add-on messages, channels, screenshots, duels, auction search, bank
SENT = {}
C_ChatInfo = { RegisterAddonMessagePrefix = function(p) C_ChatInfo.prefix = p end,
               SendAddonMessage = function(prefix, text, kind, target) SENT[#SENT+1] = { prefix = prefix, text = text, kind = kind, target = target } end }
function JoinTemporaryChannel(name) JOINED = name end
function LeaveChannelByName(name) if JOINED == name then JOINED = nil end end
function GetChannelName(name) if name == JOINED then return 5, name end return 0 end
function Ambiguate(name) return (name:gsub("%-.*$", "")) end
SHOTS = 0
function Screenshot() SHOTS = SHOTS + 1 end
function IsInGroup() return UnitExists("party1") end
function IsInGuild() return true end
function StartDuel(unit) DUEL_STARTED = unit end
DUEL_WINNER = "%1$s has defeated %2$s in a duel"
DUEL_WINNER_RETREAT = "%2$s has fled from %1$s in a duel"
AH_LIST = {}
function GetNumAuctionItems() return #AH_LIST end
function GetAuctionItemInfo(_, i) local a = AH_LIST[i]; return a[1], nil, a[2], 1, true, 1, nil, 0, 0, a[3], 0, nil, nil, "Seller", nil, 0, a[4] end
INVITED = nil
C_PartyInfo.InviteUnit = function(n) INVITED = n end

function SelectQuestLogEntry() end   -- Classic quest log click
-- ---------------------------------------------------------------- load the addon
local ns = {}
for _, file in ipairs(ADDON_FILES) do
  local chunk = assert(loadfile(file))
  chunk("WaymarkTowardsForever", ns)
end

local function fire(e, ...)
  assert(registered[e], "not registered: " .. e)
  onEvent(nil, e, ...)
end
local function said(pat)
  for _, m in ipairs(printed) do if m:find(pat) then return m end end
end
local function alerted(pat)
  for _, m in ipairs(alerts) do if m:find(pat) then return m end end
end
local function wm(cmd) SlashCmdList.WAYMARK(cmd) end
local function check(cond, msg) assert(cond, "CHECK FAILED: " .. msg) end
local passed = {}
local function ok(name) passed[#passed+1] = name end

-- ---------------------------------------------------------------- 0. existing behaviour
fire("ADDON_LOADED", "WaymarkTowardsForever")
fire("PLAYER_LOGIN")
advance(60); fire("QUEST_ACCEPTED", 102)
objHave = 5
advance(60); fire("QUEST_LOG_UPDATE"); runTimers()
fire("PLAYER_DEAD")
level = 15
fire("PLAYER_LEVEL_UP", 15)
fire("PLAYER_EQUIPMENT_CHANGED", 5, false); runTimers()
wm("link wmf-7k3q"); wm("link bad"); wm("status")
local c = WaymarkDB.characters["Player-0000-0A1B2C3D"]
check(WaymarkDB.addonVersion == "0.7.0" and WaymarkDB.schema == 4, "version/schema")
check(#c.gear == 3, "3 visible items expected, got " .. #c.gear)
check(c.gear[1].slot == "chest" and c.gear[1].id == 2300 and c.gear[1].ilvl == 12, "gear 1")
check(c.gear[3].slot == "ranged" and c.gear[3].id == 3027 and c.gear[3].name == nil, "gear 3")
check(c.durabilityLowest == 27 and c.durabilityPct == 64, "durability")
check(c.hearth == "Goldshire" and c.pet.family == "Wolf" and c.money == 34567 and #c.professions == 2, "basics")
check(c.subzone == nil, "secret subzone skipped")
check(c.saved[1].name == "Onyxia's Lair" and c.saved[1].resetAt == T + 3 * 86400, "lockouts")
check(WaymarkDB.resets.weekly == T + 30 * 3600, "weekly reset " .. tostring(WaymarkDB.resets.weekly) .. " vs " .. (T + 30*3600))
check(c.isResting == false and c.maxLevel == 60, "resting fields")
ok("snapshot, quests, gear, lockouts and resets")

-- ---------------------------------------------------------------- 5. Mail Clock
-- an alt on this account already exists in the save file
WaymarkDB.characters["Player-0000-ALT"] = { name = "Bela", level = 20, xpMax = 20000, rested = 30000, isResting = true, updatedAt = T - 3600, maxLevel = 60 }
sendSlots = { { "Linen Cloth", 20 } }; sendMoney = 0
SendMail("Bela", "cloth", "")
fire("MAIL_SEND_SUCCESS")
check(said("Bela is on this account"), "own alt: instant")
sendSlots = {}; sendMoney = 50000
SendMail("Ana", "for the run", "")
fire("MAIL_SEND_SUCCESS")
local toAna = WaymarkDB.mail[#WaymarkDB.mail]
check(toAna.to == "Ana" and toAna.arrivesAt == T + 3600 and toAna.money == 50000 and not toAna.own, "letter to other player: 60 min")
check(said("arrives at"), "countdown message")
sendMoney = 0; SendMail("Ana", "hi", ""); fire("MAIL_SEND_SUCCESS")
check(WaymarkDB.mail[#WaymarkDB.mail].arrivesAt == T, "text-only letter is instant")
SendMail("Nobody", "x", ""); fire("MAIL_FAILED")
check(WaymarkDB.mail[#WaymarkDB.mail].to ~= "Nobody", "failed mail not recorded")
wm("mail")
check(said("Andrei %-> Ana %(5g%): 1 h 0 min left"), "/wm mail countdown")
ok("Mail Clock")

-- ---------------------------------------------------------------- auctions
C_AuctionHouse.PostItem({ name = "Linen Cloth" }, 1, 20)          -- 12 hours
check(c.auctions[1].item == "Linen Cloth" and c.auctions[1].expiresAt == T + 12 * 3600, "auction posted 12h")
owned = { { itemLink = "|Hitem:2589|h[Linen Cloth]|h", quantity = 20, timeLeftSeconds = 7000, status = 0 },
          { itemLink = "|Hitem:2592|h[Wool Cloth]|h", quantity = 5, timeLeftSeconds = 100000, status = 0 } }
fire("OWNED_AUCTIONS_UPDATED")
check(#c.auctions == 2 and c.auctions[1].exact and c.auctions[1].expiresAt == T + 7000, "exact owned auctions")
fire("CHAT_MSG_SYSTEM", "A buyer has been found for your auction of Wool Cloth.")
check(#c.auctions == 1, "sold auction removed")
local sale = WaymarkDB.mail[#WaymarkDB.mail]
check(sale.kind == "ahsale" and sale.arrivesAt == T + 3600 and sale.to == "Andrei", "AH gold on its way")
ok("auctions and AH sale gold")

-- ---------------------------------------------------------------- 6. Trade Shield
units.NPC = { name = "Goldbuyer", level = 5, guid = "Player-1-STRANGER" }
fire("TRADE_SHOW")
check(said("not a friend or guildmate"), "stranger notice")
trade.theirs.money = 2000000
fire("TRADE_MONEY_CHANGED")
check(said("200g from Goldbuyer, a stranger"), "big gold gift warning")
check(alerted("Trade Shield"), "loud gift warning")
-- second click: the first click on a stranger's trade only explains, the second accepts
check(tradeBtn:GetScript("OnClick") ~= gameTradeClick, "Trade button guarded")
check(said("click Trade twice"), "stranger notice mentions the second click")
check(not tradeBtn:IsEnabled(), "cool-down after the stranger put gold in")
advance(3); runTimers()
tradeBtn:Click()
check(accepts == 0 and said("Click Trade again to accept"), "first click held back")
check(said("You get: 200g"), "first click shows what you get")
tradeBtn:Click()
check(accepts == 1, "second click accepts (your own click)")
fire("TRADE_ACCEPT_UPDATE", 1, 0)
trade.theirs.money = 1000000
fire("TRADE_MONEY_CHANGED")
check(said("CHANGED the trade after you accepted"), "changed after accept")
-- cool-down after their change
check(not tradeBtn:IsEnabled(), "Trade button locked after a stranger's change")
tradeBtn.enabled = true; tradeBtn:Click(); tradeBtn.enabled = false   -- even if the game re-enabled it
check(accepts == 1 and said("Trade button held for 3 s"), "click during cool-down held back")
advance(3); runTimers()
check(tradeBtn:IsEnabled(), "Trade button unlocked after the cool-down")
tradeBtn:Click()
check(accepts == 1 and said("they changed this trade after you accepted it"), "changed trade needs a fresh second click")
tradeBtn:Click()
check(accepts == 2, "then your second click accepts")
fire("TRADE_REQUEST_CANCEL")
-- a friendly trade that completes
units.NPC = { name = "Ana", level = 27, guid = "Player-1-ANA", guild = true }
trade = { mine = { money = 0, items = { { "Linen Cloth", 20 } } }, theirs = { money = 0, items = {} } }
fire("TRADE_SHOW"); fire("TRADE_PLAYER_ITEM_CHANGED", 1)
check(said("getting nothing back"), "giving for nothing")
trade.theirs.money = 4000; fire("TRADE_MONEY_CHANGED")
check(tradeBtn:IsEnabled(), "no lock for a guildmate's change")
tradeBtn:Click()
check(accepts == 3, "guildmate trade accepts on the first click")
fire("TRADE_ACCEPT_UPDATE", 1, 1)
fire("UI_INFO_MESSAGE", 0, "Trade complete.")
fire("TRADE_CLOSED")
local L = WaymarkDB.ledger[#WaymarkDB.ledger]
check(L.kind == "trade" and L.partner == "Ana" and L.got.money == 4000 and L.gave.items[1].name == "Linen Cloth", "trade recorded")
-- COD check in the mailbox
inbox = { { sender = "Scammer", subject = "cheap cloth", money = 0, cod = 500000, items = { { "Linen Cloth", 1, 2589 } } } }
MailFrame.shown = true
fire("MAIL_SHOW"); advance(2); runTimers()
check(said("COD letter from Scammer asks 50g"), "strange COD warning")
check(said("times what a vendor pays"), "COD vs vendor price")
-- the game's "pay COD?" box gets the warning and a held pay button
InboxFrame.openMailID = 1
StaticPopup_Show("COD_CONFIRMATION")
check(popup.text:GetText():find("Trade Shield: careful"), "COD box shows the warning")
check(not popup.button1:IsEnabled() and said("pay button unlocks in 3 s"), "COD pay button held")
advance(3); runTimers()
check(popup.button1:IsEnabled(), "COD pay button unlocks")
popup.shown = false
TakeInboxItem(1, 1)
check(WaymarkDB.ledger[#WaymarkDB.ledger].kind == "cod_paid", "COD payment recorded")
inbox = { { sender = "Auction House", subject = "Auction successful: Wool Cloth", money = 9000, cod = 0 } }
TakeInboxMoney(1)
check(WaymarkDB.ledger[#WaymarkDB.ledger].kind == "ah_gold", "AH gold recorded")
-- decline strangers (off by default)
check(WaymarkDB.settings.blockStrangers == false, "blockStrangers off by default")
units.NPC = { name = "Spammer", level = 1, guid = "Player-1-SPAM" }
trade = { mine = { money = 0, items = {} }, theirs = { money = 0, items = {} } }
fire("TRADE_SHOW"); check(cancels == 0, "no decline while off"); fire("TRADE_CLOSED"); advance(2); runTimers()
wm("options blockStrangers on")
fire("TRADE_SHOW")
check(cancels == 1, "stranger's trade declined")
fire("TRADE_CLOSED"); advance(2); runTimers()
check(said("declined a trade from Spammer") and WaymarkDB.ledger[#WaymarkDB.ledger].kind == "trade_declined", "decline reported and recorded")
units.target = units.NPC
InitiateTrade("target"); fire("TRADE_SHOW")
check(cancels == 1, "a trade you started is never declined")
fire("TRADE_CLOSED"); advance(2); runTimers()
wm("options blockStrangers off")
-- if the game ever refuses the guard, the Trade button goes back to normal
fire("ADDON_ACTION_BLOCKED", "WaymarkTowardsForever", "AcceptTrade()")
check(tradeBtn:GetScript("OnClick") == gameTradeClick and said("button is back to normal"), "guard removed when refused")
ok("Trade Shield")

-- ---------------------------------------------------------------- 2. XP Guard
units.party1 = { name = "Ana", level = 27 }
check(ns.greyLevel(14) == 8 and ns.greyLevel(27) == 20 and ns.greyLevel(45) == 35 and ns.greyLevel(60) == 47, "grey levels")
units.target = { name = "Defias Thug", level = 14, enemy = true, guid = "Creature-1" }
instance = { true, "party", name = "The Deadmines" }
fire("PLAYER_TARGET_CHANGED")
check(alerted("0 XP to everyone: Ana is 13 levels above it"), "dungeon 13-level rule")
instance = { false, "none" }
units.target = { name = "Murloc", level = 18, enemy = true, guid = "Creature-2" }
fire("PLAYER_TARGET_CHANGED")
check(alerted("0 XP for Ana %(grey to them%)"), "open world grey for Ana")
local share = ns.dungeonShare(ns.findDungeon("Wailing Caverns"), ns.groupMembers())
check(share > 0 and share < 1, "Wailing Caverns share " .. share)
wm("xp")
check(said("1%. "), "/wm xp lists dungeons")
units.party1 = nil
units.big = { name = "Rich", level = 60, player = true }
local eff = ns.inviteEffect("Rich", 60)
check(eff and eff:find("level 47 or lower give 0 XP"), "invite effect: " .. tostring(eff))
ok("XP Guard")

-- ---------------------------------------------------------------- 3. phone plan (Inbox.lua from the PC app)
WaymarkInbox = {
  version = 1, writtenAt = T - 120, author = "Victor",
  plan = { chars = {
    andrei = {
      quests = { { id = "q1", questID = 102, title = "Red Leather Bandanas" }, { id = "q2", title = "The Defias Brotherhood" } },
      shopping = { { id = "s1", name = "Linen Cloth", count = 10 } },
      pins = { { id = "p1", mapID = 1436, x = 0.45, y = 0.61, zone = "Westfall", label = "Meet Ana here", at = T + 3600 } },
      notes = { { id = "n1", text = "Repair before Deadmines" } },
    },
    ["*"] = { notes = { { id = "n2", text = "Guild event Friday" } } },
  } },
  hotfixes = {
    { id = "h1", date = "December 7, 2026", category = "Classes", text = "Hunter's Mark now grants 90 Ranged Attack Power.", classes = { "HUNTER" } },
    { id = "h2", date = "December 7, 2026", category = "Classes", text = "Rupture damage increased by 18%.", classes = { "ROGUE" } },
    { id = "h3", date = "December 1, 2026", category = "Professions", text = "Skinning yields more leather.", professions = { "Skinning" } },
  },
  verses = { author = "Victor", list = {
    { id = "v-moon", kind = "place", zone = "Westfall", subzone = "Moonbrook", title = "Moonbrook", text = "Victor's line one\nline two" },
  } },
  backup = { at = T - 7200 },
}
local plan = ns.planFor("Andrei")
check(#plan.quests == 2 and #plan.notes == 2 and #plan.pins == 1, "plan merge")
check(ns.questStatus(plan.quests[1]) == "in your quest log", "quest status")
bags[0][1] = { "|Hitem:2589|h[Linen Cloth]|h", 6 }
check(ns.bagCount("Linen Cloth") == 6, "bag count")
wm("plan")
check(said("%[buy%] Linen Cloth 6/10"), "/wm plan")
bags[1][1] = { "|Hitem:2589|h[Linen Cloth]|h", 4 }
fire("BAG_UPDATE_DELAYED"); advance(3); runTimers()
check(WaymarkDB.planDone.s1, "shopping item ticked off")
fire("QUEST_TURNED_IN", 102)
check(WaymarkDB.planDone.q1, "planned quest done")
wm("pin camp here")
check(#WaymarkDB.pins == 1 and WaymarkDB.pins[1].mapID == 1436, "pin from game")
ok("phone plan")

-- ---------------------------------------------------------------- 1. Login Brief
hasNewMail = true
local text = ns.buildBrief()
check(text:find("Hunter's Mark"), "hotfix for class")
check(not text:find("Rupture"), "other class hotfix filtered out")
check(text:find("Skinning yields"), "hotfix for profession")
check(text:find("New mail from Ana"), "new mail")
check(text:find("On its way: gold for Wool Cloth"), "AH gold on its way")
check(text:find("You sent: Andrei %-> Ana"), "letter sent countdown")
check(text:find("Linen Cloth x20 ends in 1 h"), "auction ending")
check(text:find("Weekly reset in 1 d [56] h"), "weekly reset")
check(text:find("Onyxia's Lair: you're saved"), "lockout")
check(text:find("Quest: The Defias Brotherhood"), "plan quest")
check(text:find("Pin: Meet Ana here"), "plan pin")
check(text:find("Note: Guild event Friday"), "plan note for all characters")
check(text:find("Rested XP is full on Bela"), "alt rested full")
ns.showBrief(true)
check(_G.WaymarkCard_brief and _G.WaymarkCard_brief.shown, "brief card shown")
local again = ns.buildBrief()
check(not again:find("Hunter's Mark"), "hotfix shown only once")
ok("Login Brief")

-- ---------------------------------------------------------------- 4. away-alert data
local alt = WaymarkDB.characters["Player-0000-ALT"]; check(ns.restedFullAt(alt) == alt.updatedAt, "rested already full")
local me = WaymarkDB.characters["Player-0000-0A1B2C3D"]
local fullAt = ns.restedFullAt(me)
local expect = me.updatedAt + (12900 * 1.5 - 1500) / (12900 * 0.05 / 28800 / 4)
check(math.abs(fullAt - expect) < 1, "rested prediction outside an inn")
ok("away alert data")

-- ---------------------------------------------------------------- 8. Verses of Azeroth
subzone = "Moonbrook"
fire("ZONE_CHANGED")
check(_G.WaymarkCard_verse and _G.WaymarkCard_verse.title.text == "Moonbrook", "your own verse on discovery")
check(WaymarkDB.verses.found["v-moon"], "verse in the book")
_G.WaymarkCard_verse.title.text = nil
fire("ZONE_CHANGED")
check(rawget(_G.WaymarkCard_verse.title, "text") == nil, "verse only on first visit")
fire("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-1", 818); advance(5); runTimers()
local fv = WaymarkDB.verses.found
check(fv["s-camp-1"] or fv["s-camp-2"] or fv["s-camp-3"], "campfire verse")
local campTitle = rawget(_G.WaymarkCard_verse.title, "text")
fire("UNIT_SPELLCAST_SUCCEEDED", "player", "cast-2", 818); advance(5); runTimers()
local n = 0; for _, k in ipairs({ "s-camp-1", "s-camp-2", "s-camp-3" }) do if fv[k] then n = n + 1 end end
check(n == 1, "campfire verses wait 15 minutes between fires")
-- riddle: walk to the Westfall lighthouse
subzone = "The Dagger Hills"; fire("ZONE_CHANGED")
pos = { 0.30, 0.86 }; tick()
check(WaymarkDB.verses.solved["s-riddle-lighthouse"], "riddle solved at the spot")
wm("book")
check(said("poetry book: %d of"), "/wm book")
ok("Verses of Azeroth")

-- ---------------------------------------------------------------- options, sync, logout
wm("options trade off")
check(WaymarkDB.settings.trade == false, "option off")
wm("options giftGold 25")
check(WaymarkDB.settings.giftGold == 25, "number option")
wm("options trade on")
wm("sync")
check(reloaded, "sync should reload UI")
fire("PLAYER_LOGOUT")
ok("options, sync and logout")

-- ---------------------------------------------------------------- 9. options window
check(Settings.registered == "Waymark towards Forever" and Settings.addon, "listed in the game's AddOns options")
local mmb = _G.WaymarkMinimapButton
check(mmb and mmb.shown, "minimap button shown")
wm("")
local win = _G.WaymarkOptionsFrame
check(win and win.shown and said("options window open"), "/waymark opens the options window")
local function widget(key) for _, w in ipairs(win.view.widgets) do if w.row.key == key then return w end end end
check(#win.view.widgets == #ns.OPTION_ROWS and #ns.OPTION_ROWS >= 12, "every feature and setting listed")
for k in pairs(ns.DEFAULTS) do check(widget(k), "option in the window: " .. k) end
widget("xpguard").check.scripts.OnClick(widget("xpguard").check)
check(WaymarkDB.settings.xpguard == false and widget("xpguard").state == "off", "feature off from the window")
widget("xpguard").check.scripts.OnClick(widget("xpguard").check)
check(WaymarkDB.settings.xpguard == true and widget("xpguard").state == "on", "and back on")
widget("blockStrangers").check.scripts.OnClick(widget("blockStrangers").check)
check(WaymarkDB.settings.blockStrangers == true, "decline strangers from the window")
wm("options blockStrangers off")
check(widget("blockStrangers").state == "off", "window follows /waymark options")
local lock = widget("tradeLock")
lock.plus.scripts.OnClick(lock.plus); check(WaymarkDB.settings.tradeLock == 4 and lock.value.text == "4 s", "cool-down up")
lock.minus.scripts.OnClick(lock.minus); lock.minus.scripts.OnClick(lock.minus); lock.minus.scripts.OnClick(lock.minus)
lock.minus.scripts.OnClick(lock.minus); lock.minus.scripts.OnClick(lock.minus)
check(WaymarkDB.settings.tradeLock == 0, "cool-down down to off")
lock.plus.scripts.OnClick(lock.plus); lock.plus.scripts.OnClick(lock.plus); lock.plus.scripts.OnClick(lock.plus)
check(WaymarkDB.settings.tradeLock == 3, "cool-down back to 3")
local gift = widget("giftGold")
gift.plus.scripts.OnClick(gift.plus); check(WaymarkDB.settings.giftGold == 50 and gift.value.text == "50g", "big gift up a step")
-- Mail Clock chat lines can be turned off; letters are still tracked
local function count(pat) local n = 0; for _, m in ipairs(printed) do if m:find(pat) then n = n + 1 end end; return n end
widget("mailclock").check.scripts.OnClick(widget("mailclock").check)
local before, letters = count("arrives at"), #WaymarkDB.mail
sendSlots = {}; sendMoney = 10000; SendMail("Ana", "quiet", ""); fire("MAIL_SEND_SUCCESS")
check(count("arrives at") == before and #WaymarkDB.mail == letters + 1, "Mail Clock quiet but still tracking")
wm("options mailclock on")
-- minimap button: hide from the window, left-click toggles the window
widget("minimap").check.scripts.OnClick(widget("minimap").check)
check(not mmb.shown, "minimap button hidden")
wm("options minimap on"); check(mmb.shown, "minimap button back")
mmb.scripts.OnClick(mmb, "LeftButton"); check(not win.shown, "minimap click closes the window")
mmb.scripts.OnClick(mmb, "LeftButton"); check(win.shown, "and opens it again")
-- the copy in the game's options follows the same settings
local gameView = Settings.panel and true
check(gameView, "game options panel built")
wm("help"); check(said("commands %(/wm works too%)"), "/waymark help lists commands")
ok("options window")

-- ---------------------------------------------------------------- 10. People Book (0.6)
local function lastSent(kind) for i = #SENT, 1, -1 do if SENT[i].text:find("^1|" .. kind .. "|") or SENT[i].text == "1|" .. kind then return SENT[i] end end end
local function addonMsg(from, text, kind) fire("CHAT_MSG_ADDON", "WMTF", text, kind or "WHISPER", from) end
fire("PLAYER_LOGIN")   -- registers the add-on message prefix like the game would at login
check(C_ChatInfo.prefix == "WMTF", "message prefix registered")
units.party1 = { name = "Ana", level = 15, guid = "Player-1-ANA" }
units.party2 = { name = "Bela", level = 14, guid = "Player-1-BELA" }
instance = { true, "party", name = "The Deadmines" }
fire("PLAYER_ENTERING_WORLD"); fire("GROUP_ROSTER_UPDATE")
check(ns.currentRun() and ns.currentRun().instance == "The Deadmines", "dungeon run started")
advance(600)
local shotsBefore = SHOTS
fire("ENCOUNTER_END", 1, "Edwin VanCleef", 1, 5, 1)
advance(2); runTimers()
check(SHOTS == shotsBefore + 1, "screenshot at a first boss kill")
local chron = WaymarkDB.chronicle.entries
check(chron[#chron].title == "Defeated Edwin VanCleef" and chron[#chron].shot, "chronicle: boss page with photo")
instance = { false, "none" }
fire("PLAYER_ENTERING_WORLD")
local runs = WaymarkDB.people.runs
check(#runs == 1 and #runs[1].roster == 2 and runs[1].bosses == 1, "run stored with roster")
check(chron[#chron].kind == "run" and chron[#chron].text:find("Ana, Bela"), "chronicle: run page with who was there")
advance(3); runTimers()
local ew = _G.WaymarkEndorseFrame
check(ew and ew.shown, "endorse window after the run")
check(#ns.ENDORSEMENTS == 6, "six positive endorsements, nothing negative")
ew.rows[1].buttons[1].scripts.OnClick(ew.rows[1].buttons[1])     -- Ana: Kind
ew.send.scripts.OnClick(ew.send)
local g = WaymarkDB.people.given
check(#g == 1 and g[1].to == "Ana" and g[1].kind == "kind" and g[1].run == runs[1].id, "endorsement stored")
local m = lastSent("E")
check(m and m.kind == "WHISPER" and m.target == "Ana" and m.text:find("|kind|The Deadmines|"), "Ana's Waymark is told quietly")
check(ns.endorse("Ana", "kind", runs[1]) == false, "one endorsement per person per run")
check(ns.endorse("Ana", "toxic", runs[1]) == false, "no negative endorsements")
addonMsg("Ana-Lanternwatch", "1|E|lifesaver|The Deadmines|r-ana")
check(said("Ana endorsed you: Lifesaver") and WaymarkDB.people.got[1].checked == false, "endorsement received, not checked yet")
addonMsg("Troll", "1|E|toxic|x|r-x")
check(#WaymarkDB.people.got == 1, "negative kinds from others are dropped")
wm("note Ana great healer, patient")
check(WaymarkDB.people.players.Ana.note == "great healer, patient", "private note")
local pl = ns.personLine("Ana")
check(pl:find("1 run together") and pl:find("you endorsed: Kind") and pl:find("endorsed you: Lifesaver") and pl:find("great healer"), "person line: " .. pl)
wm("people deadmines")
check(said("People Book: 2 matches"), "search by place")
units.party1, units.party2 = nil, nil; fire("GROUP_ROSTER_UPDATE")
units.party1 = { name = "Ana", level = 15, guid = "Player-1-ANA" }; fire("GROUP_ROSTER_UPDATE")
check(said("you ran 1 time with Ana") and said("your note: great healer"), "met before line")
units.party1 = nil; fire("GROUP_ROSTER_UPDATE")
ok("People Book")

-- ---------------------------------------------------------------- 11. Chronicle
local shots0 = SHOTS
level = 16; fire("PLAYER_LEVEL_UP", 16); advance(2); runTimers()
check(SHOTS == shots0 and chron[#chron].title == "Reached level 16" and not chron[#chron].shot, "level page, no photo off-step")
level = 20; fire("PLAYER_LEVEL_UP", 20); advance(2); runTimers()
check(SHOTS == shots0 + 1 and chron[#chron].shot, "photo every 5 levels")
wm("options chronicleShots off")
level = 25; fire("PLAYER_LEVEL_UP", 25); advance(2); runTimers()
check(SHOTS == shots0 + 1, "no photo with screenshots off")
wm("options chronicleShots on")
level = 15
zone = "Duskwood"; fire("ZONE_CHANGED_NEW_AREA")
local nDusk = 0; for _, e in ipairs(chron) do if e.title == "First steps in Duskwood" then nDusk = nDusk + 1 end end
fire("ZONE_CHANGED_NEW_AREA")
local nDusk2 = 0; for _, e in ipairs(chron) do if e.title == "First steps in Duskwood" then nDusk2 = nDusk2 + 1 end end
check(nDusk == 1 and nDusk2 == 1, "first steps only once")
zone = "Westfall"; fire("ZONE_CHANGED_NEW_AREA")
wm("chronicle")
check(said("Chronicle of Andrei") and said("%[photo%]"), "/waymark chronicle")
ok("Chronicle")

-- ---------------------------------------------------------------- 12. Crowd map
units.nameplate1 = { name = "Stranger", guid = "Player-1-S1", player = true }
units.nameplate2 = { name = "Walker", guid = "Player-1-S2", player = true }
units.nameplate3 = { name = "Harvest Golem", guid = "Creature-0-4469-0-1234-480-000012AB34" }
units.nameplate4 = { name = "Defias Bandit", guid = "Creature-0-4469-0-1234-116-000012AB35" }
for i = 1, 4 do fire("NAME_PLATE_UNIT_ADDED", "nameplate" .. i) end
check(ns.crowdNow() == 2, "two players nearby, creatures not counted")
local lay, sure = ns.currentLayer()
check(lay == "1234" and sure, "layer from two different creatures")
advance(700); fire("NAME_PLATE_UNIT_ADDED", "nameplate1")
local samples = WaymarkDB.crowd.samples
check(#samples == 1 and samples[1].n == 2 and samples[1].zone == "Westfall", "10-minute sample saved")
local svNames = false
for k, v in pairs(samples[1]) do if tostring(v):find("Stranger") or tostring(v):find("Player%-") then svNames = true end end
check(not svNames, "no names or player IDs saved")
wm("crowd"); check(said("players? seen here in the last 2 minutes") and said("your layer: 1234"), "/waymark crowd")
ok("Crowd map")

-- ---------------------------------------------------------------- 13. Quest partners
check(ns.partnersBroadcast(), "presence broadcast")
local pm = lastSent("P")
check(pm.kind == "CHANNEL" and pm.target == 5 and pm.text:find("^1|P|1436|15|HUNTER|1234|102"), "presence: zone, level, class, layer, quests " .. pm.text)
addonMsg("Mira-Lanternwatch", "1|P|1436|16|MAGE|1234|102,555", "CHANNEL")
local pc = _G.WaymarkCard_partners
check(pc and pc.shown and pc.title.text == "Team up with Mira?", "team-up card")
check(pc.body.text:find("Red Leather Bandanas") and pc.body.text:find("XP Guard") and pc.body.text:find("Crowd") and pc.body.text:find("Same layer"), "card: quests, XP Guard, crowd, layer")
pc.buttons[1].scripts.OnClick(pc.buttons[1])
local tm = lastSent("T")
check(tm and tm.target == "Mira" and tm.kind == "WHISPER", "ask sends a quiet request")
check(INVITED == nil, "asking never invites by itself")
addonMsg("Mira", "1|P|1436|16|MAGE|1234|102", "CHANNEL")
check(not pc.shown, "asks only once per player")
addonMsg("Old", "1|P|1436|40|WARRIOR|999|102", "CHANNEL")
local summary = ns.partnerSummary("Old", { level = 40, quests = { [102] = true }, layer = "999" })
check(summary:find("grey for Old") and summary:find("Other layer"), "XP Guard grey check and other layer")
addonMsg("Kol", "1|T|15|102|1234")
check(pc.shown and pc.title.text == "Kol asks to team up", "request card on the other side")
pc.buttons[1].scripts.OnClick(pc.buttons[1])
check(INVITED == "Kol", "your click on Invite invites")
wm("partners"); check(said("Mira %(16 mage%): 1 shared quest"), "/waymark partners")
wm("options partners off")
check(not ns.partnersBroadcast() and JOINED == nil, "off: no broadcast, channel left")
wm("options partners on")
ok("Quest partners")

-- ---------------------------------------------------------------- 14. Leveling with friends
wm("crew add bela")
check(WaymarkDB.crew.members[1] == "Bela", "crew member added")
check(lastSent("S") and lastSent("S").target == "Bela", "status sent to the crew")
addonMsg("Bela", "1|S|3|50|102,7")
check(WaymarkDB.crew.status.Bela.level == 3, "friend's level received")
local gap, low = ns.crewGap()
check(gap == 12 and low.name == "Bela", "12 levels ahead of the slowest")
local realXP = UnitXP
UnitXP = function() return 11500 end
fire("PLAYER_XP_UPDATE", "player")
check(alerted("next level puts you 13 above Bela"), "warning before passing the 12-level limit")
UnitXP = realXP
wm("crew tasks")
check(said("Group with Bela") and said("Raise Skinning"), "crew tasks")
addonMsg("Bela", "1|S|2|10|7")
wm("crew")
check(said("past the 12%-level limit"), "past the limit")
WaymarkInbox.crew = { members = { "ana" }, sessions = { { id = "s1", at = T + 7200, title = "Deadmines night", by = "Victor", votes = { Ana = "yes" } } } }
check(#ns.crewMembers() == 2, "crew from the phone merged")
wm("crew vote 1 yes")
check(WaymarkDB.crew.votes.s1.Andrei == "yes" and lastSent("VV"), "vote stored and shared")
addonMsg("Ana", "1|VS|g99|" .. (T + 86400) .. "|Gnomeregan")
check(#ns.crewSessions() == 2 and said("Ana proposes Gnomeregan"), "session proposed in game")
addonMsg("Stranger", "1|VS|g98|" .. (T + 86400) .. "|spam")
check(#ns.crewSessions() == 2, "only crew members can propose")
local bt = ns.buildBrief()
check(bt:find("Leveling with friends") and bt:find("Deadmines night") and bt:find("ahead of Bela"), "crew in the Login Brief")
ok("Leveling with friends")

-- ---------------------------------------------------------------- 15. Market
local realInfo = C_Item.GetItemInfo
C_Item.GetItemInfo = function(x)
  if x == 9999 then return "Broken Fang", nil, 0, 5, nil, nil, nil, nil, nil, nil, 50 end
  if x == 2589 then return "Linen Cloth", nil, 1, 5, nil, nil, nil, nil, nil, nil, 13 end
  if x == 2592 then return "Wool Cloth", nil, 1, 15, nil, nil, nil, nil, nil, nil, 33 end
  return realInfo(x)
end
bags[2][1] = { "|Hitem:9999|h[Broken Fang]|h", 3 }
bags[-1] = { { "|Hitem:2592|h[Wool Cloth]|h", 7 } }
for b = 5, 10 do bags[b] = {} end
WaymarkInbox.market = { prices = { [2589] = { p = 120, t = T - 600, src = "auction house data" } },
                        alerts = { { text = "Linen Cloth sells for 1s 20c (over your 1s)" } } }
ns.scanBags(); fire("BANKFRAME_OPENED"); advance(1); runTimers()
local me2 = WaymarkDB.characters["Player-0000-0A1B2C3D"]
check(me2.items[2589] == 10 and me2.items[9999] == 3 and me2.bank[2592] == 7, "bags and bank")
AH_LIST = { { "Wool Cloth", 5, 2000, 2592 }, { "Wool Cloth", 10, 3500, 2592 } }
fire("AUCTION_ITEM_LIST_UPDATE")
check(WaymarkDB.market.seen[2592].p == 350, "lowest buyout per item from your own search")
local sl = ns.sellList()
local byName = {}; for _, e in ipairs(sl) do byName[e.name] = e end
check(byName["Linen Cloth"] and byName["Linen Cloth"].action == "ah" and byName["Linen Cloth"].total == 1140, "AH sell line")
check(byName["Broken Fang"] and byName["Broken Fang"].action == "vendor" and byName["Broken Fang"].total == 150, "junk to the vendor")
check(byName["Wool Cloth"] and byName["Wool Cloth"].where == "bank", "bank item priced from your search")
local bm = ns.buildBrief()
check(bm:find("Market") and bm:find("Price alert") and bm:find("Sell: Linen Cloth"), "Market in the Login Brief")
wm("sell"); check(said("Linen Cloth x10 %(bags%): auction house"), "/waymark sell")
wm("keep Linen Cloth")
local still = false; for _, e in ipairs(ns.sellList()) do if e.name == "Linen Cloth" then still = true end end
check(not still, "kept items stay off the list")
fire("MERCHANT_SHOW"); advance(3); runTimers()
check(said("to sell to a vendor"), "line at the vendor")
C_Item.GetItemInfo = realInfo
ok("Market")

-- ---------------------------------------------------------------- 16. Ranked duels
units.target = { name = "Ana", level = 16, player = true }
StartDuel("target")
local dm = lastSent("D")
check(DUEL_STARTED == "target" and dm and dm.target == "Ana" and dm.text:find("|level|15|"), "duel offer with ruleset")
local nonce = dm.text:match("^1|D|([^|]+)|")
addonMsg("Ana", "1|DR|" .. nonce .. "|level|16|MAGE|1")
check(said("agreed: level rules, ranked"), "both Waymarks agree")
WaymarkInbox.duels = { tournaments = { { id = "t1", name = "Guild duel night", at = T, ruleset = "level", matches = { { a = "Andrei", b = "Ana" } } } } }
check(ns.buildBrief():find("Your next match: Ana"), "tournament in the Login Brief")
fire("CHAT_MSG_SYSTEM", "Andrei has defeated Ana in a duel")
local dl = WaymarkDB.duels.list
check(dl[#dl].won and dl[#dl].ranked and dl[#dl].nonce == nonce and dl[#dl].ruleset == "level" and dl[#dl].realm == "Normal", "ranked win recorded with the shared code and game ruleset")
check(lastSent("R") and lastSent("R").kind == "GUILD", "tournament result shared with the guild")
addonMsg("Kol", "1|D|abc1|level|40|WARRIOR")
check(lastSent("DR").text:find("|0$"), "doesn't fit the ruleset: unranked")
fire("CHAT_MSG_SYSTEM", "Kol has defeated Andrei in a duel")
check(not dl[#dl].won and not dl[#dl].ranked, "unranked loss")
fire("CHAT_MSG_SYSTEM", "Andrei has fled from Ana in a duel")
check(not dl[#dl].won and dl[#dl].fled and dl[#dl].opp == "Ana", "fleeing is a loss")
fire("CHAT_MSG_SYSTEM", "Bela has defeated Kol in a duel")
check(dl[#dl].opp == "Ana", "other people's duels are not yours")
local rt = ns.duelRatings()
check(rt.level and rt.level > 1500, "rating went up after a ranked win")
addonMsg("Ana", "1|R|n1|Ana|Bela|level|t1", "GUILD")
check(WaymarkDB.duels.heard[1].winner == "Ana", "guild tournament results heard")
wm("duels"); check(said("level: 1 won, 0 lost, rating"), "/waymark duels")
ok("Ranked duels")

-- ---------------------------------------------------------------- 17. 0.6 options
local function widget2(key) for _, w in ipairs(win.view.widgets) do if w.row.key == key then return w end end end
local pmw = widget2("partnersMode")
pmw.choice.scripts.OnClick(pmw.choice)
check(WaymarkDB.settings.partnersMode == "list" and pmw.state == "list", "choice button cycles")
pmw.choice.scripts.OnClick(pmw.choice)
check(WaymarkDB.settings.partnersMode == "ask", "and wraps around")
wm("options duelRuleset bracket"); check(WaymarkDB.settings.duelRuleset == "bracket" and widget2("duelRuleset").state == "bracket", "/waymark options for a choice")
wm("options duelRuleset nonsense"); check(said("choose one of: open, level, bracket"), "bad choice refused")
local sections = 0; for _, r in ipairs(ns.OPTION_LAYOUT) do if r.section then sections = sections + 1 end end
check(sections >= 5, "options in sections")
for _, k in ipairs({ "people", "chronicle", "partners", "crew", "crowd", "market", "duels" }) do
  local w = widget2(k)
  check(w and w.row.kind == "toggle", "on/off switch for " .. k)
end
wm("options crowd off")
units.nameplate5 = { name = "Late", guid = "Player-1-S5", player = true }
local before5 = ns.crowdNow(); fire("NAME_PLATE_UNIT_ADDED", "nameplate5")
check(ns.crowdNow() == before5, "Crowd map off: nothing counted")
wm("options crowd on")
wm("options people off")
instance = { true, "party", name = "Wailing Caverns" }; units.party1 = { name = "Ana", level = 15 }
fire("PLAYER_ENTERING_WORLD")
check(ns.currentRun() == nil, "People Book off: no run tracking")
instance = { false, "none" }; units.party1 = nil; fire("PLAYER_ENTERING_WORLD"); fire("GROUP_ROSTER_UPDATE")
wm("options people on")
ok("0.6 options")

-- ---------------------------------------------------------------- 18. Quest chains (0.7)
do
  check(ns.QD and ns.QD.q[783] and ns.QD.count > 4000, "quest data loaded")
  local cc = ns.char(); cc.level = 15; level = 15
  COMPLETED = {}
  C_QuestLog.IsQuestFlaggedCompleted = function(id) return COMPLETED[id] or false end
  C_QuestLog.GetAllCompletedQuestIDs = function() local t = {}; for id in pairs(COMPLETED) do t[#t+1] = id end; return t end
  local st, why, missing = ns.canTake(7)
  check(st == "locked" and missing[1] == 783 and why[1]:find("A Threat Within"), "prerequisite missing: " .. tostring(st) .. " " .. tostring(why[1]))
  COMPLETED[783] = true
  check(ns.canTake(7) == "available", "prerequisite done: available")
  local ch = ns.chainOf(15)
  check(table.concat(ch.steps, ",") == "783,7,15,21,54" and ch.pos == 3, "chain of Investigate Echo Ridge: " .. table.concat(ch.steps, ","))
  for _, b in ipairs(ch.branches) do check(ns.questFits(b.id), "branches only list quests for you") end
  local s2, w2 = ns.canTake(3100)
  check(s2 == "notforyou" and w2[1] == "Warrior only", "class/race letters: " .. tostring(w2[1]))
  local s3, w3 = ns.canTake(823)
  check(s3 == "notforyou" and w3[1]:find("Horde"), "Horde quest: " .. tostring(w3[1]))
  check(ns.findQuest("kobold camp cleanup") == 7 and ns.findQuest("Investigate Echo") == 15 and ns.findQuest("15") == 15, "find by name or ID")
  local facts = table.concat(ns.questFacts(7), "\n")
  check(facts:find("Starts: Marshal McBride, Elwynn Forest 48.9, 41.6") and facts:find("Opens: 'Investigate Echo Ridge'"), "facts: start and follow-ups")
  check(#ns.leadsTo(54) > 0 and table.concat(ns.questFacts(54), "\n"):find("Leads you to"), "breadcrumb: Report to Goldshire leads on")
  local bcTo = ns.leadsTo(54)[1]
  local into = ns.breadcrumbsTo(bcTo); local hasIt = false
  for _, x in ipairs(into) do if x == 54 then hasIt = true end end
  check(hasIt, "breadcrumb seen from the other side")
  -- XP Guard: grey quests
  cc.level = 30
  check(table.concat(ns.questFacts(7), "\n"):find("grey to you"), "XP Guard: grey quest noted")
  cc.level = 15
  -- tooltip on a quest giver
  units.mouseover = { name = "Marshal McBride", guid = "Creature-0-1-2-3-197-00001" }
  local tl = table.concat(ns.chainTooltipLines("mouseover"), "\n")
  check(tl:find("Quest: Kobold Camp Cleanup %(chain step 2 of 5%)"), "tooltip: " .. tl)
  -- in the log: pins for the next step
  table.insert(questLog, { questID = 7, title = "Kobold Camp Cleanup", level = 2 })
  fire("QUEST_LOG_UPDATE"); advance(2); runTimers()
  local pins = ns.chainPins(); local nextPin
  for _, p in ipairs(pins) do if p.label == "Next: Investigate Echo Ridge" then nextPin = p end end
  check(nextPin and nextPin.mapID == 1429 and math.abs(nextPin.x - 0.489) < 0.001, "pin for the next step in Elwynn")
  local mine = ns.myChains()
  check(#mine >= 1 and mine[1].nextID == 15, "chains you're on")
  -- phone plan: a quest that needs an earlier one
  WaymarkInbox.plan = { chars = { andrei = { quests = { { id = "qx1", title = "Skirmish at Echo Ridge" } } } } }
  local pq = ns.planFor("Andrei").quests[1]
  check(ns.questStatus(pq):find("not yet: first finish 'Investigate Echo Ridge'"), "plan quest checked: " .. ns.questStatus(pq))
  local planPin
  for _, p in ipairs(ns.chainPins()) do if p.label == "Plan: Investigate Echo Ridge" then planPin = p end end
  check(planPin == nil, "needed quest not yet open: no plan pin")
  -- learning what Forever changed: a new quest and its follow-up
  local qid, qtitle = 990001, "Wings over Westfall"
  function GetQuestID() return qid end
  function GetTitleText() return qtitle end
  units.questnpc = { name = "Skyborne Herald", guid = "Creature-0-1-2-3-99001-00001" }
  fire("QUEST_DETAIL")
  local nq = ns.questRecord(990001)
  check(nq and nq.forever and nq.start.name == "Skyborne Herald" and nq.start.mapID == 1436, "new Forever quest learned")
  fire("QUEST_COMPLETE"); fire("QUEST_TURNED_IN", 990001)
  qid, qtitle = 990002, "Wings over the Barrens"
  fire("QUEST_DETAIL")
  local lch = ns.chainOf(990002)
  check(table.concat(lch.steps, ",") == "990001,990002", "follow-up learned from the same NPC")
  qid, qtitle = 18, "Brotherhood of Thieves"
  units.questnpc = { name = "Deputy Forever", guid = "Creature-0-1-2-3-77777-00001" }
  fire("QUEST_DETAIL")
  local f18 = table.concat(ns.questFacts(18), "\n")
  check(f18:find("Deputy Forever") and f18:find("Forever changed it"), "changed quest giver shown")
  units.questnpc = nil
  -- chat line after a step
  COMPLETED[7] = true
  table.remove(questLog)
  fire("QUEST_TURNED_IN", 7)
  check(said("step 2 of 5 done%. Next: Investigate Echo Ridge"), "turn-in line with the next step")
  fire("QUEST_ACCEPTED", 15)
  check(said("Investigate Echo Ridge is step 3 of 5"), "accept line")
  -- commands
  wm("chain Kobold Camp Cleanup")
  check(ns.cardShown("chain") and said("A Threat Within: step 2 of 5"), "/waymark chain card")
  wm("prereq Simple Letter"); check(said("Simple Letter: not for you, Warrior only"), "/waymark prereq")
  wm("chain Nothing Like This Quest"); check(said("no quest found called"), "unknown quest")
  wm("chains here"); check(said("quests you can take in this zone") or said("no quests left to take"), "/waymark chains here")
  -- phone snapshot
  table.insert(questLog, { questID = 15, title = "Investigate Echo Ridge", level = 3 })
  fire("QUEST_LOG_UPDATE"); advance(2); runTimers()
  ns.chainSnapshot()
  local inChain
  for _, e in ipairs(cc.chains) do if e.id == 15 then inChain = e end end
  check(inChain and inChain.step == 3 and inChain.next and inChain.next.id == 21, "chain from the quest log in the snapshot")
  local found
  for _, e in ipairs(cc.chains) do if e.title == "Skirmish at Echo Ridge" then found = e end end
  check(found and found.planned and found.needs and found.needs.title == "Investigate Echo Ridge" and found.chain == "A Threat Within", "snapshot for the phone")
  check(ns.buildBrief() and true, "brief still builds")
  -- options
  local wch = widget2("chains")
  check(wch and wch.row.kind == "toggle" and widget2("chainPins") and widget2("chainTooltip") and widget2("chainChat"), "on/off switches in the options window")
  wm("options chains off")
  check(#ns.chainPins() == 0 and #ns.chainTooltipLines("mouseover") == 0, "off: no pins, no tooltip lines")
  wm("chain 7"); check(said("Quest chains are off"), "off: command says so")
  wm("options chains on")
  wm("options chainTooltip off"); check(#ns.chainTooltipLines("mouseover") == 0, "tooltip switch")
  wm("options chainTooltip on")
  units.mouseover = nil
  ok("Quest chains")
end

-- ---------------------------------------------------------------- 19. Quest chains panel and party (0.7)
do
  local function lines() local t = {}; for _, l in ipairs(ns.chainPanelLines()) do t[#t + 1] = l[1]:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "") end; return table.concat(t, "\n") end
  ns.refreshChainPanel()
  local pl = lines()
  check(pl:find("A Threat Within  5 steps") and pl:find("You: step 3/5 Investigate Echo Ridge %- in log"), "panel solo: " .. pl)
  check(WaymarkChainPanel and WaymarkChainPanel:IsShown(), "panel on screen")
  SelectQuestLogEntry(4)   -- click Investigate Echo Ridge in the quest log
  check(lines():find("%(selected%)"), "quest log click selects the chain")
  -- a party member with Waymark
  units.party1 = { name = "Ana", level = 15, guid = "Player-1-ANA" }
  fire("GROUP_ROSTER_UPDATE"); advance(2); runTimers(); advance(3); runTimers()
  local qc = lastSent("QC")
  check(qc and qc.kind == "PARTY" and qc.text:find("783,15,l,2,5"), "your place shared with the party: " .. tostring(qc and qc.text))
  check(lines():find("Ana: no Waymark"), "member without Waymark yet")
  addonMsg("Ana", "1|QC|783,15,a,2,5;12,13,l,1,3", "PARTY"); advance(3); runTimers(); advance(3); runTimers()
  pl = lines()
  check(pl:find("Ana: step 3/5 Investigate Echo Ridge %- can take it"), "Ana's step: " .. pl)
  check(pl:find("Ana can take Investigate Echo Ridge too: share it"), "share hint")
  check(pl:find("The People's Militia") and pl:find("You: step 1/3 The People's Militia %- can take it"), "Ana's other chain with your place in it")
  qc = lastSent("QC")
  check(qc.text:find("12,12,a,0,3"), "and you answer with your place in her chain: " .. qc.text)
  local before = #SENT
  addonMsg("Ana", "1|QC|783,15,a,2,5;12,13,l,1,3", "PARTY"); advance(3); runTimers(); advance(3); runTimers()
  check(#SENT == before, "no answer when nothing changed")
  -- givers new in Forever, shared both ways
  addonMsg("Ana", "1|QG|990777|Skyborne Scout|88001|1436|0.500|0.400|Westfall|Feathers for the Nest", "PARTY")
  local g = ns.questRecord(990777)
  check(g and g.start.name == "Skyborne Scout" and g.start.mapID == 1436 and ns.placeText(g.start):find("seen by Ana"), "giver learned from Ana")
  check(not ns.learnGiver(990001, "Ana", "Someone Else", 1, 1436, 0.1, 0.1, "Westfall", "x"), "what you saw yourself wins")
  function GetQuestID() return 990003 end
  function GetTitleText() return "Feathers for the Nest II" end
  units.questnpc = { name = "Skyborne Elder", guid = "Creature-0-1-2-3-88002-00001" }
  fire("QUEST_DETAIL")
  local qg = lastSent("QG")
  check(qg and qg.kind == "PARTY" and qg.text:find("990003|Skyborne Elder|88002|1436"), "your new giver shared: " .. tostring(qg and qg.text))
  units.questnpc = nil
  -- clicking a line opens the chain card; folding; combat; commands
  ns.hideCard("chain")
  WaymarkChainPanel.fold.scripts.OnClick(WaymarkChainPanel.fold)
  check(WaymarkDB.chainPanelFolded and WaymarkChainPanel.title:GetText():find("Quest chains %(%d+%)"), "panel folds")
  WaymarkChainPanel.fold.scripts.OnClick(WaymarkChainPanel.fold)
  ns.showChain(15); check(ns.cardShown("chain"), "line click opens the card")
  wm("party"); check(said("Ana: step 3/5"), "/waymark party")
  fire("PLAYER_REGEN_DISABLED"); check(not WaymarkChainPanel:IsShown(), "panel hides in combat")
  fire("PLAYER_REGEN_ENABLED"); advance(2); runTimers(); check(WaymarkChainPanel:IsShown(), "and comes back")
  wm("options chainParty off"); check(ns.chainShareNow(true) == false, "sharing off: nothing sent")
  wm("options chainParty on")
  wm("panel"); check(not WaymarkChainPanel:IsShown(), "/waymark panel hides it")
  wm("panel"); check(WaymarkChainPanel:IsShown(), "/waymark panel shows it")
  check(widget2("chainPanel") and widget2("chainParty"), "panel and party switches in the options window")
  ns.chainSnapshot()
  local e15; for _, e in ipairs(ns.char().chains) do if e.id == 15 then e15 = e end end
  check(e15 and e15.party and e15.party[1].name == "Ana" and e15.party[1].step == 3 and e15.party[1].status == "can take it", "party places saved for the phone")
  units.party1 = nil; fire("GROUP_ROSTER_UPDATE"); advance(3); runTimers()
  check(ns.partyChains().Ana == nil and not lines():find("Ana"), "left the group: gone from the panel")
  ok("Quest chains panel and party")
end

-- ---------------------------------------------------------------- 20. Party on one quest (0.7)
do
  local function strip(t) return (t:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")) end
  local function view(id) local t = {}; for _, l in ipairs(ns.questViewLines(id)) do t[#t + 1] = strip(l[1]) end; return table.concat(t, "\n") end
  C_Map.GetMapInfo = function(id) if id == 1436 then return { name = "Westfall" } end end
  units.party1 = { name = "Ana", level = 15, guid = "Player-1-ANA" }
  units.party2 = { name = "Bela", level = 14, guid = "Player-1-BELA" }
  fire("GROUP_ROSTER_UPDATE"); advance(2); runTimers(); advance(3); runTimers()
  ns.chainViewQuest(15)
  local qq, qo = lastSent("QQ"), lastSent("QO")
  check(qq and qq.kind == "PARTY" and qq.text == "1|QQ|15", "asks the party about the quest")
  check(qo and qo.kind == "PARTY" and qo.text:find("^1|QO|15:%d+/15:0"), "your log shared, viewed quest first: " .. tostring(qo and qo.text))
  addonMsg("Ana", "1|QO|15:3/8:0;101:20/20:1", "PARTY")
  addonMsg("Bela", "1|QA|15|w|first finish 'Kobold Camp Cleanup'", "WHISPER")
  local v = view(15)
  check(v:find("Quest: Investigate Echo Ridge") and v:find("You: on it"), "your line: " .. v)
  check(v:find("Ana: on it 3/8 %- Westfall 30%.0, 86%.0"), "Ana progress and position: " .. v:gsub(string.char(10), " // "))
  check(v:find("Bela: not yet first finish 'Kobold Camp Cleanup'"), "Bela's answer: " .. v)
  local pl = {}; for _, l in ipairs(ns.chainPanelLines()) do pl[#pl + 1] = strip(l[1]) end
  check(pl[1] == "Quest: Investigate Echo Ridge", "quest view on top of the panel")
  local anaPin, belaPin
  for _, prov in ipairs(ns.pinProviders) do
    for _, p in ipairs(prov() or {}) do
      if p.id == "partyAna" then anaPin = p end
      if p.id == "partyBela" then belaPin = p end
    end
  end
  check(anaPin and anaPin.mapID == 1436 and anaPin.label == "Ana: Investigate Echo Ridge" and anaPin.lines[1]:find("3/8"), "map pin where Ana is")
  check(not belaPin, "no pin for someone not on it")
  addonMsg("Ana", "1|QO|15:8/8:1", "PARTY")
  check(view(15):find("Ana: ready to turn in 8/8"), "Ana ready")
  -- they ask you
  addonMsg("Ana", "1|QQ|7", "PARTY")
  local qa = lastSent("QA")
  check(qa and qa.kind == "WHISPER" and qa.target == "Ana" and qa.text:find("^1|QA|7|d|"), "you answer: done")
  addonMsg("Ana", "1|QQ|3100", "PARTY")
  check(lastSent("QA").text:find("^1|QA|3100|x|Warrior only"), "you answer: not for you, and why")
  -- by command
  advance(1); wm("quest Kobold Camp Cleanup")
  check(said("Quest: Kobold Camp Cleanup") and lastSent("QQ").text == "1|QQ|7", "/waymark quest NAME")
  wm("options chainQuestView off")
  check(#ns.questViewLines(15) == 0, "option off: no quest view")
  wm("options chainQuestView on")
  units.party1, units.party2 = nil, nil; fire("GROUP_ROSTER_UPDATE"); advance(3); runTimers()
  check(not view(15):find("Ana"), "left the group: gone")
  ok("Party on one quest")
end

-- ---------------------------------------------------------------- 21. Party members without Waymark (0.7)
do
  local function strip(t) return (t:gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", "")) end
  local function view(id) local t = {}; for _, l in ipairs(ns.questViewLines(id)) do t[#t + 1] = strip(l[1]) end; return table.concat(t, " // ") end
  wm("share 102"); check(said("can't share .*: you're not in a group"), "share needs a group")
  units.party1 = { name = "Cara", level = 15, guid = "Player-1-CARA" }
  fire("GROUP_ROSTER_UPDATE"); advance(3); runTimers()
  C_QuestLog.IsUnitOnQuest = function(unit, id) return unit == "party1" and id == 15 end
  check(view(15):find("Cara: on it %(no Waymark: progress unknown%)"), "game says Cara has it: " .. view(15))
  check(view(102):find("Cara: not on it %(no Waymark: /wm share"), "game says Cara doesn't: " .. view(102))
  check(view(7):find("Cara: no Waymark"), "a quest not in your log: unknown")
  function GetQuestLogIndexByID(id) for i, q in ipairs(questLog) do if q.questID == id then return i end end return 0 end
  PUSHED = 0; function QuestLogPushQuest() PUSHED = PUSHED + 1 end
  wm("share 102")
  check(PUSHED == 1 and said("sharing Red Leather Bandanas"), "/waymark share uses the game's Share")
  fire("CHAT_MSG_SYSTEM", "Cara has completed that quest.")
  check(view(102):find("Cara: done has done it %(the game says%)"), "the game's answer: done: " .. view(102))
  ERR_QUEST_PUSH_INVALID_S = "%s is not eligible for that quest."
  wm("share Investigate Echo Ridge")
  fire("CHAT_MSG_SYSTEM", "Cara is not eligible for that quest.")
  check(view(15):find("Cara: can't take it level, class, race"), "the game's answer: not eligible: " .. view(15))
  wm("share Kobold Camp Cleanup"); check(said("it isn't in your quest log"), "only quests in your log")
  advance(60); fire("CHAT_MSG_SYSTEM", "Cara has accepted your quest.")
  check(not view(15):find("accepted"), "old shares are not matched to late messages")
  C_QuestLog.IsUnitOnQuest = nil
  units.party1 = nil; fire("GROUP_ROSTER_UPDATE"); advance(3); runTimers()
  ok("Party members without Waymark")
end

CHECKS = "all checks passed (" .. #passed .. " groups): " .. table.concat(passed, "; ")

-- Serialize like WoW writes SavedVariables.
local function ser(v, ind)
  local t = type(v)
  if t == "string" then return string.format("%q", v) end
  if t ~= "table" then return tostring(v) end
  local out, pad = { "{" }, string.rep("\t", ind + 1)
  local n = #v
  for k, val in pairs(v) do
    if not (type(k) == "number" and k >= 1 and k <= n) then
      local ks = type(k) == "string" and string.format("[%q]", k) or "[" .. k .. "]"
      out[#out+1] = pad .. ks .. " = " .. ser(val, ind + 1) .. ","
    end
  end
  for i = 1, n do out[#out+1] = pad .. ser(v[i], ind + 1) .. ", -- [" .. i .. "]" end
  out[#out+1] = string.rep("\t", ind) .. "}"
  return table.concat(out, "\n")
end
SV_OUT = "\nWaymarkDB = " .. ser(WaymarkDB, 0) .. "\n"
CHAT_OUT = table.concat(printed, "\n") .. "\n" .. (CHECKS or "")
