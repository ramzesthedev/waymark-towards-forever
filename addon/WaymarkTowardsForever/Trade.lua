--[[
  Waymark towards Forever: Trade Shield.

  Warns before risky trades and keeps a clean record of your trades, letters and
  sales (the PC app can export it if you ever need to appeal an economy hold).

  Since 0.4.0 it can also stop a risky trade from going through by accident:
    - Second click: on a risky trade (a stranger, or a trade they changed after
      you accepted) your first click on "Trade" only shows what you give and get.
      Click "Trade" again, with nothing changed, to really accept.
    - Cool-down: when a stranger changes their side, the Trade button is locked
      for a few seconds (tradeLock) so a quick swap can't catch a fast click.
    - Decline strangers (off by default, blockStrangers): trades opened by
      players who aren't friends, guildmates, group members or your own
      characters are declined at once. Trades YOU start are never declined.
    - COD: on a suspicious COD letter the game's "pay?" box gets the warning and
      its button stays locked for a few seconds.

  What it never does: it never accepts a trade, never clicks "Trade" for you and
  never pays a COD. Those need your own mouse click; the game enforces that
  (AcceptTrade needs a hardware event). It only holds back, explains, or declines.
  If the game ever refuses what Trade Shield does to the Trade button, it puts
  the button back as it was and tells you.

  Honest limits:
    - When the other player changes the trade after you clicked "Trade", the game
      itself already un-ticks your acceptance. Trade Shield makes that loud and
      shows exactly what changed, so you don't click again without looking.
    - "Stranger" means: not on your friends list, not in your guild, not one of
      your characters on this account.
    - Blizzard doesn't publish how economy holds are decided. The warnings follow
      Blizzard's public advice (be careful with large gold from strangers).
]]
local ADDON_NAME, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe

local SLOTS = 6              -- tradable slots (slot 7 is "will not be traded")
local t                      -- the open trade

local function partnerInfo()
  local name = safe(call(UnitName, "NPC"))
  local guid = safe(call(UnitGUID, "NPC"))
  local friend = false
  if C_FriendList and guid then friend = call(C_FriendList.IsFriend, guid) and true or false end
  if not friend and C_FriendList and name then
    local info = call(C_FriendList.GetFriendInfo, name)
    friend = type(info) == "table"
  end
  local guild = call(UnitIsInMyGuild, "NPC") and true or false
  local group = (call(UnitInParty, "NPC") or call(UnitInRaid, "NPC")) and true or false
  return {
    name = name, level = safe(call(UnitLevel, "NPC")), friend = friend, guild = guild,
    own = ns.isOwnCharacter(name), group = group,
  }
end

local function isStranger(p) return not (p.friend or p.guild or p.own) end

local function side(getInfo, getLink, getMoney)
  local s = { money = safe(call(getMoney)) or 0, items = {} }
  for i = 1, SLOTS do
    local name, _, count, quality = call(getInfo, i)
    name = safe(name)
    if name then
      local link = safe(call(getLink, i))
      s.items[#s.items + 1] = { name = name, count = safe(count) or 1, quality = safe(quality),
                                id = link and tonumber(link:match("item:(%d+)")) or nil }
    end
  end
  return s
end

local function snapshot()
  return {
    mine = side(GetTradePlayerItemInfo, GetTradePlayerItemLink, GetPlayerTradeMoney),
    theirs = side(GetTradeTargetItemInfo, GetTradeTargetItemLink, GetTargetTradeMoney),
  }
end

local function describe(s)
  local bits = {}
  if (s.money or 0) > 0 then bits[#bits + 1] = ns.money(s.money) end
  for _, it in ipairs(s.items) do bits[#bits + 1] = (it.count and it.count > 1 and (it.count .. "x ") or "") .. it.name end
  return #bits > 0 and table.concat(bits, ", ") or "nothing"
end

local function same(a, b)
  return describe(a) == describe(b)
end

local function warn(key, msg, loud)
  if not t or t.warned[key] then return end
  t.warned[key] = true
  say("|cffF08C72Trade Shield:|r " .. msg)
  if loud then ns.alert("Trade Shield: " .. msg, 1, 0.45, 0.35) end
  if loud and ns.setting("sounds") and PlaySound then
    pcall(PlaySound, (SOUNDKIT and SOUNDKIT.RAID_WARNING) or 8959, "Master")
  end
end

local function evaluate()
  if not t or not ns.setting("trade") then return end
  local s, p = t.now, t.partner
  local stranger = not (p.friend or p.guild or p.own)
  local gift = (ns.setting("giftGold") or 10) * 10000
  if stranger and s.theirs.money >= gift and s.mine.money < s.theirs.money * 0.1 and #s.mine.items == 0 then
    warn("gift", string.format("%s from %s, a stranger, for nothing. Gold from strangers can come from gold sellers, "
      .. "and that can put your account on an economy hold. If you don't know why they're paying you, cancel.",
      ns.money(s.theirs.money), tostring(p.name)), true)
  end
  local giving = s.mine.money > 0 or #s.mine.items > 0
  local getting = s.theirs.money > 0 or #s.theirs.items > 0
  if giving and not getting and not p.own then
    warn("nothing:" .. describe(s.mine), "you're giving " .. describe(s.mine) .. " to " .. tostring(p.name)
      .. " and getting nothing back. That's fine for a gift; if it's a sale, wait for their side first.", stranger)
  end
end

----------------------------------------------------------------------
-- The Trade button guard: second click on risky trades, cool-down after a
-- stranger changes their side. It only ever HOLDS BACK your click; the click
-- that accepts is always your own (the game requires that for AcceptTrade).
----------------------------------------------------------------------

local guard = { lockUntil = 0, armedSig = nil, armedAt = 0, wrapped = nil, orig = nil, disabledByUs = false }
local myRequest = { name = nil, at = 0 }   -- a trade you started yourself (never auto-declined)

local function now() return (GetTime and GetTime()) or time() end

local function riskReason()
  if not t then return nil end
  local p = t.partner
  if t.changedAfterAccept then return "they changed this trade after you accepted it." end
  if isStranger(p) then return tostring(p.name) .. " is not a friend, guildmate or one of your characters." end
  return nil
end

local function signature() return describe(t.now.mine) .. "|" .. describe(t.now.theirs) end

local function tradeButton() return _G.TradeFrameTradeButton end

local function unlockButton()
  local b = tradeButton()
  if guard.disabledByUs and b and b.Enable then pcall(b.Enable, b) end
  guard.disabledByUs = false
end

local function lockButton(sec)
  if not sec or sec <= 0 then return end
  guard.lockUntil = now() + sec
  local b = tradeButton()
  if b and b.Disable and b.IsEnabled and b:IsEnabled() then
    pcall(b.Disable, b); guard.disabledByUs = true
  end
  local until_ = guard.lockUntil
  ns.after(sec, function() if guard.lockUntil == until_ then unlockButton() end end)
end

-- Runs on YOUR click of the Trade button. Returns true to let the click through.
local function allowClick()
  if not t or not ns.setting("trade") then return true end
  local left = guard.lockUntil - now()
  if left > 0 then
    say(string.format("|cffF08C72Trade Shield:|r Trade button held for %d s: %s just changed their side. Look at it again.",
      math.ceil(left), tostring(t.partner.name)))
    return false
  end
  local reason = riskReason()
  if reason and ns.setting("tradeConfirm") then
    local sig = signature()
    if guard.armedSig ~= sig or now() - guard.armedAt > 20 then
      guard.armedSig, guard.armedAt = sig, now()
      local msg = string.format("%s You give: %s. You get: %s. Click Trade again to accept.", reason,
        describe(t.now.mine), describe(t.now.theirs))
      say("|cffF08C72Trade Shield:|r " .. msg)
      ns.alert("Trade Shield: " .. msg, 1, 0.45, 0.35)
      return false
    end
  end
  guard.armedSig = nil
  return true
end

local function wrapTradeButton()
  local b = tradeButton()
  if guard.wrapped or not b or not b.GetScript or not b.SetScript then return end
  local orig = b:GetScript("OnClick")
  if type(orig) ~= "function" then return end
  guard.orig = orig
  guard.wrapped = function(self, ...)
    if allowClick() then return orig(self, ...) end
  end
  b:SetScript("OnClick", guard.wrapped)
end

-- If the game ever refuses our wrapped click, put the button back as it was.
local function restoreTradeButton(why)
  local b = tradeButton()
  if b and guard.orig and b.GetScript and b:GetScript("OnClick") == guard.wrapped then b:SetScript("OnClick", guard.orig) end
  guard.wrapped, guard.orig = false, nil   -- false: don't wrap again this session
  unlockButton()
  say("|cffF08C72Trade Shield:|r the game refused the Trade button guard (" .. tostring(why)
    .. "), so the button is back to normal. Warnings still work.")
end

ns.on("ADDON_ACTION_BLOCKED", function(addon, fn)
  if addon ~= ADDON_NAME then return end
  if fn == "AcceptTrade()" or fn == "AcceptTrade" then restoreTradeButton(fn) end
  if fn == "CancelTrade()" or fn == "CancelTrade" then
    guard.cannotDecline, guard.declining = true, nil
    if guard.wrapped == nil then wrapTradeButton() end
    say("|cffF08C72Trade Shield:|r the game didn't let Waymark decline that trade. Cancel it yourself if you don't know them; "
      .. "the game's own Block Trades option (Interface > Social) stops all trade requests.")
  end
end)
ns.on("ADDON_ACTION_FORBIDDEN", function(addon, fn)
  if addon == ADDON_NAME and (fn == "AcceptTrade()" or fn == "AcceptTrade") then restoreTradeButton(fn) end
end)

ns.hook("InitiateTrade", function(unit)
  myRequest.name, myRequest.at = safe(call(UnitName, unit)), time()
end)

local function declineStranger(p)
  if not ns.setting("blockStrangers") or guard.cannotDecline then return false end
  if not isStranger(p) or p.group then return false end
  if myRequest.at > 0 and time() - myRequest.at < 60 then return false end   -- you asked for this trade
  guard.declining = p
  if not pcall(CancelTrade) then guard.declining = nil; return false end
  return true
end

-- The trade closed after we declined it: now it's certain, so say so.
local function declineDone()
  local p = guard.declining
  if not p then return end
  guard.declining = nil
  ns.ledger({ kind = "trade_declined", partner = p.name, partnerLevel = p.level })
  say("|cffA3AECBTrade Shield:|r declined a trade from " .. tostring(p.name)
    .. " (not a friend, guildmate, group member or your character). To allow these: /waymark options blockStrangers off")
end

ns.on("TRADE_SHOW", function()
  t = { partner = partnerInfo(), warned = {}, openedAt = time() }
  t.now = snapshot()
  guard.armedSig, guard.lockUntil, guard.declining = nil, 0, nil
  unlockButton()
  local p = t.partner
  if not ns.setting("trade") then return end
  if declineStranger(p) then return end
  myRequest.at = 0
  if guard.wrapped == nil then wrapTradeButton() end
  if isStranger(p) then
    say("|cffA3AECBTrade Shield:|r trading with " .. tostring(p.name) .. (p.level and (" (level " .. p.level .. ")") or "")
      .. ", not a friend or guildmate. Check both sides before you click Trade."
      .. (ns.setting("tradeConfirm") and guard.wrapped and " You'll be asked to click Trade twice." or ""))
  end
end)

local function changed(who)
  if not t then return end
  local before = t.now
  t.now = snapshot()
  local theirsChanged = who == "theirs" and not same(before.theirs, t.now.theirs)
  if theirsChanged and (t.accepted or t.everAccepted) then t.changedAfterAccept = true end
  if t.accepted and theirsChanged then
    t.warned.changed = nil
    warn("changed", "they CHANGED the trade after you accepted. Before: " .. describe(t.acceptedSnap.theirs)
      .. ". Now: " .. describe(t.now.theirs) .. ". Check it again before you click Trade.", true)
  end
  if theirsChanged and ns.setting("trade") and riskReason() then lockButton(ns.setting("tradeLock") or 3) end
  evaluate()
end

ns.on("TRADE_TARGET_ITEM_CHANGED", function() changed("theirs") end)
ns.on("TRADE_PLAYER_ITEM_CHANGED", function() changed("mine") end)
ns.on("TRADE_MONEY_CHANGED", function() changed("theirs") end)

ns.on("TRADE_ACCEPT_UPDATE", function(playerAccepted, targetAccepted)
  if not t then return end
  t.now = snapshot()
  if playerAccepted == 1 or playerAccepted == true then
    t.accepted, t.everAccepted = true, true
    t.acceptedSnap = t.now
  else
    t.accepted = false
  end
  t.targetAccepted = (targetAccepted == 1 or targetAccepted == true)
end)

ns.on("TRADE_CLOSED", function()
  declineDone()
  guard.armedSig, guard.lockUntil = nil, 0
  unlockButton()
  local closing = t   -- "Trade complete." can arrive just after the window closes
  ns.after(1, function() if t == closing then t = nil end end)
end)
ns.on("TRADE_REQUEST_CANCEL", function() declineDone(); guard.armedSig = nil; unlockButton(); t = nil end)

-- "Trade complete." comes as an info message
local function tradeDone()
  if not t or t.done then return end
  t.done = true
  local s, p = t.now, t.partner
  ns.ledger({ kind = "trade", partner = p.name, partnerLevel = p.level, friend = p.friend or nil, guild = p.guild or nil,
              gave = { money = s.mine.money, items = s.mine.items }, got = { money = s.theirs.money, items = s.theirs.items } })
end

ns.on("UI_INFO_MESSAGE", function(a, b)
  local msg = type(b) == "string" and b or a
  if ERR_TRADE_COMPLETE and msg == ERR_TRADE_COMPLETE then tradeDone() end
end)
ns.on("CHAT_MSG_SYSTEM", function(msg)
  if ERR_TRADE_COMPLETE and msg == ERR_TRADE_COMPLETE then tradeDone() end
end)

----------------------------------------------------------------------
-- Mailbox: strange COD letters, and the record of what you took
----------------------------------------------------------------------

local codWarned = {}

local function vendorValue(itemID, count)
  if not itemID then return nil end
  local sell = select(11, call(GetItemInfo, itemID))
  if C_Item and C_Item.GetItemInfo then sell = select(11, call(C_Item.GetItemInfo, itemID)) or sell end
  sell = safe(sell)
  return type(sell) == "number" and sell * (count or 1) or nil
end

-- What's suspicious about COD letter i (nil when it isn't a COD letter or looks fine).
local function codCheck(i)
  local _, _, sender, subject, money, cod, _, hasItem = call(GetInboxHeaderInfo, i)
  sender, subject, cod = safe(sender), safe(subject), safe(cod)
  if type(cod) ~= "number" or cod <= 0 then return nil end
  local stranger = not (ns.isOwnCharacter(sender) or (C_FriendList and call(C_FriendList.GetFriendInfo, sender))
                        or (sender and IsGuildMember and call(IsGuildMember, sender)))
  local items, value, unknown = {}, 0, false
  for a = 1, (ATTACHMENTS_MAX_RECEIVE or 16) do
    local name, itemID, _, count = call(GetInboxItem, i, a)
    name = safe(name)
    if name then
      items[#items + 1] = (count and count > 1 and (count .. "x ") or "") .. name
      local v = vendorValue(safe(itemID), safe(count))
      if v then value = value + v else unknown = true end
    end
  end
  local reasons = {}
  if not hasItem or #items == 0 then reasons[#reasons + 1] = "there's nothing attached" end
  if stranger then reasons[#reasons + 1] = "it's from someone who isn't a friend, guildmate or your own character" end
  if #items > 0 and not unknown and value > 0 and cod >= 10000 and cod > value * 50 then
    reasons[#reasons + 1] = "it costs " .. math.floor(cod / value) .. " times what a vendor pays for it"
  end
  if #reasons == 0 then return nil end
  return { sender = sender, subject = subject, cod = cod, items = items, reasons = reasons,
           key = tostring(sender) .. "|" .. tostring(subject) .. "|" .. cod }
end

local function checkCOD()
  if not ns.setting("trade") then return end
  local n = safe(call(GetInboxNumItems)) or 0
  for i = 1, n do
    local c = codCheck(i)
    if c and not codWarned[c.key] then
      codWarned[c.key] = true
      say(string.format("|cffF08C72Trade Shield:|r COD letter from %s asks %s for %s. Careful: %s. "
        .. "You only pay when you take the items; if in doubt, send it back.", tostring(c.sender), ns.money(c.cod),
        #c.items > 0 and table.concat(c.items, ", ") or "nothing", table.concat(c.reasons, "; ")))
    end
  end
end

ns.on("MAIL_INBOX_UPDATE", function() if MailFrame and MailFrame.IsShown and MailFrame:IsShown() then checkCOD() end end)
ns.on("MAIL_SHOW", function() ns.after(1, checkCOD) end)

-- The game asks "pay X COD?" before you take a COD item. On a suspicious letter,
-- Trade Shield adds why to that box and holds its pay button for a few seconds.
-- Paying is still your own click.
local function guardCODPopup(which)
  if which ~= "COD_CONFIRMATION" and which ~= "COD_CONFIRMATION_AUTO_LOOT" then return end
  if not ns.setting("trade") then return end
  local i = InboxFrame and InboxFrame.openMailID
  local c = i and codCheck(i)
  if not c then return end
  local dialog = StaticPopup_FindVisible and StaticPopup_FindVisible(which)
  if not dialog then return end
  local text = dialog.text or (dialog.GetTextFontString and dialog:GetTextFontString())
  if text and text.GetText and text.SetText then
    pcall(text.SetText, text, (text:GetText() or "") .. "\n\n|cffF08C72Trade Shield: careful, " .. table.concat(c.reasons, "; ") .. ".|r")
    if StaticPopup_Resize then pcall(StaticPopup_Resize, dialog, which) end
  end
  local sec = ns.setting("tradeLock") or 3
  local b = dialog.button1 or (dialog.GetButton1 and dialog:GetButton1())
  local held = sec > 0 and b and b.Disable and b.Enable
  if held then
    pcall(b.Disable, b)
    ns.after(sec, function()
      if dialog.which == which or not (dialog.IsShown and dialog:IsShown()) then pcall(b.Enable, b) end
    end)
  end
  say(string.format("|cffF08C72Trade Shield:|r you're about to pay %s COD to %s. Careful: %s.%s",
    ns.money(c.cod), tostring(c.sender), table.concat(c.reasons, "; "),
    held and string.format(" The pay button unlocks in %d s.", sec) or ""))
end
ns.hook("StaticPopup_Show", guardCODPopup)

local function header(i)
  local _, _, sender, subject, money, cod = call(GetInboxHeaderInfo, i)
  return safe(sender), safe(subject), safe(money) or 0, safe(cod) or 0
end

local function inboxItem(i, a)
  local name, itemID, _, count = call(GetInboxItem, i, a or 1)
  name = safe(name)
  return name and { name = name, id = safe(itemID), count = safe(count) or 1 } or nil
end

ns.hook("TakeInboxMoney", function(i)
  local sender, subject, money = header(i)
  if money > 0 then
    local kind = (subject and subject:find("^" .. (AUCTION_SOLD_MAIL_SUBJECT or "Auction successful"):gsub("%%s.*", ""))) and "ah_gold" or "mail_money"
    ns.ledger({ kind = kind, partner = sender, got = { money = money }, subject = subject })
  end
end)

ns.hook("TakeInboxItem", function(i, a)
  local sender, subject, _, cod = header(i)
  local it = inboxItem(i, a)
  if it then
    ns.ledger({ kind = cod > 0 and "cod_paid" or "mail_item", partner = sender, got = { items = { it } },
                gave = cod > 0 and { money = cod } or nil, subject = subject })
  end
end)

ns.hook("AutoLootMailItem", function(i)
  local sender, subject, money, cod = header(i)
  local items = {}
  for a = 1, (ATTACHMENTS_MAX_RECEIVE or 16) do
    local it = inboxItem(i, a)
    if it then items[#items + 1] = it end
  end
  if money > 0 or #items > 0 then
    ns.ledger({ kind = cod > 0 and "cod_paid" or "mail_taken", partner = sender, subject = subject,
                got = { money = money, items = items }, gave = cod > 0 and { money = cod } or nil })
  end
end)

ns.command("ledger", "Trade Shield: your last 10 trades, letters and sales", function()
  local L = ns.db().ledger
  if #L == 0 then say("nothing recorded yet.") return end
  for i = math.max(1, #L - 9), #L do
    local e = L[i]
    local got = e.got and describe({ money = e.got.money or 0, items = e.got.items or {} }) or "nothing"
    local gave = e.gave and describe({ money = e.gave.money or 0, items = e.gave.items or {} }) or "nothing"
    say(string.format("  %s %s %s: gave %s, got %s", ns.clock(e.t), e.kind, e.partner and ("with " .. e.partner) or (e.item or ""), gave, got))
  end
  say("the full record (with dates) is on the Waymark PC app: Trade record > Export.")
end)

ns.tradeDescribe = describe
