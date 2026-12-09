--[[
  Waymark towards Forever: Mail Clock and auction tracking.

  Mail Clock: a countdown for every letter still on its way.
    Forever, December 2026 (Blizzard hotfix 10 Nov 2026 + player tests):
      - letters with only text arrive at once
      - gold or items to OTHER players take 60 minutes (COD too)
      - letters between characters on the SAME WoW account arrive at once
        (player reports since the beta; not confirmed by Blizzard, so the
        Mail Clock says "instant, own character" and you can check it)
      - gold from an auction sale comes by mail "within about an hour"
    Characters on another WoW licence (WoW1/WoW2) of the same Battle.net count as
    other players here, because they keep a separate SavedVariables folder.

  Auctions: remembers what you posted and when it runs out, so the Login Brief
  and the phone can warn you before an auction expires.
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe

local DELAY = 3600                       -- seconds, gold/items to other players
local AH_HOURS = { 12, 24, 48 }          -- Forever's three auction durations (beta client)
local ATTACH_MAX = ATTACHMENTS_MAX_SEND or 12

-- "Your auction of %s has expired." -> Lua pattern
function ns.pattern(fmt)
  if type(fmt) ~= "string" then return nil end
  local p = fmt:gsub("([%%%^%$%(%)%.%[%]%*%+%-%?])", "%%%1")
  p = p:gsub("%%%%s", "(.+)"):gsub("%%%%d", "(%%d+)")
  return "^" .. p .. "$"
end

----------------------------------------------------------------------
-- Sending
----------------------------------------------------------------------

local pending

local function sendMailItems()
  local items = {}
  for i = 1, ATTACH_MAX do
    local name, _, _, count = call(GetSendMailItem, i)
    name = safe(name)
    if name then items[#items + 1] = { name = name, count = safe(count) or 1 } end
  end
  return items
end

ns.hook("SendMail", function(recipient, subject)
  pending = {
    to = safe(recipient), subject = safe(subject),
    money = safe(call(GetSendMailMoney)) or 0, cod = safe(call(GetSendMailCOD)) or 0,
    items = sendMailItems(),
  }
end)
if C_Mail then ns.hook(C_Mail, "SendMail", function(recipient, subject) -- in case a client moved it
  pending = { to = safe(recipient), subject = safe(subject), money = safe(call(GetSendMailMoney)) or 0,
              cod = safe(call(GetSendMailCOD)) or 0, items = sendMailItems() }
end) end

-- Mail Clock's own chat lines (the record for your phone is kept even when they're off).
local function tell(msg) if ns.setting("mailclock") ~= false then say(msg) end end

local seq = 0
local function addLetter(e)
  local db = ns.db()
  seq = seq + 1
  e.id = e.id or ((time()) .. "-m" .. seq)
  db.mail[#db.mail + 1] = e
  while #db.mail > 200 do table.remove(db.mail, 1) end
  local wait = (e.arrivesAt or 0) - time()
  if wait > 0 then
    ns.after(wait + 1, function()
      local me = ns.firstName((ns.char() or {}).name)
      if e.collected then return end
      if e.kind == "ahsale" then
        tell("gold from your auction (" .. tostring(e.item or "item") .. ") should be in your mailbox now.")
      elseif ns.firstName(e.to) == me then
        tell("a letter from " .. tostring(e.fromName) .. " has arrived for you.")
      else
        tell("your letter to " .. tostring(e.to) .. " has arrived.")
      end
    end)
  end
  return e
end
ns.addLetter = addLetter

ns.on("MAIL_SEND_SUCCESS", function()
  local p = pending
  pending = nil
  if not p or not p.to then return end
  local now, me = time(), ns.char()
  local hasStuff = (p.money or 0) > 0 or (p.cod or 0) > 0 or #p.items > 0
  local own = ns.isOwnCharacter(p.to)
  local arrives = now
  if hasStuff and not own then arrives = now + DELAY end
  local e = addLetter({
    kind = "letter", to = p.to, fromName = me and me.name, fromKey = me and me.key,
    subject = p.subject, money = p.money, cod = p.cod, items = p.items,
    sentAt = now, arrivesAt = arrives, own = own,
  })
  ns.ledger({ kind = "mail_sent", partner = p.to, gave = { money = p.money, items = p.items },
              cod = (p.cod or 0) > 0 and p.cod or nil, subject = p.subject, own = own or nil })
  if arrives > now then
    tell(string.format("Mail Clock: your letter to %s arrives at %s (in %s).", p.to, ns.clock(arrives), ns.duration(arrives - now)))
  elseif hasStuff and own then
    tell("Mail Clock: " .. p.to .. " is on this account, so the letter should be there at once.")
  end
  return e
end)
ns.on("MAIL_FAILED", function() pending = nil end)

----------------------------------------------------------------------
-- Receiving: opening the mailbox collects letters for this character
----------------------------------------------------------------------

local function mineArrived(e, me, now)
  return ns.firstName(e.to) == me and (e.arrivesAt or 0) <= now
end

ns.on("MAIL_SHOW", function()
  local db, me, now = ns.db(), ns.firstName((ns.char() or {}).name), time()
  local waiting = {}
  for _, e in ipairs(db.mail) do
    if not e.collected and ns.firstName(e.to) == me then
      if (e.arrivesAt or 0) <= now then
        e.collected = now
      else
        waiting[#waiting + 1] = e
      end
    end
  end
  for _, e in ipairs(waiting) do
    local what = e.kind == "ahsale" and ("gold for " .. tostring(e.item)) or ("a letter from " .. tostring(e.fromName))
    tell(string.format("Mail Clock: still on the way to you: %s (about %s).", what, ns.duration(e.arrivesAt - now)))
  end
  -- forget collected letters after a day
  for i = #db.mail, 1, -1 do
    local e = db.mail[i]
    if e.collected and now - e.collected > 86400 then table.remove(db.mail, i) end
    if not e.collected and (e.arrivesAt or 0) < now - 30 * 86400 then table.remove(db.mail, i) end
  end
end)

-- For the Login Brief and /waymark mail
function ns.mailFor(charName)
  local me, now, arrived, coming = ns.firstName(charName), time(), {}, {}
  for _, e in ipairs(ns.db().mail) do
    if not e.collected and ns.firstName(e.to) == me then
      if (e.arrivesAt or 0) <= now then arrived[#arrived + 1] = e else coming[#coming + 1] = e end
    end
  end
  return arrived, coming
end

function ns.mailSentBy(charName)
  local me, now, list = ns.firstName(charName), time(), {}
  for _, e in ipairs(ns.db().mail) do
    if ns.firstName(e.fromName) == me and (e.arrivesAt or 0) > now then list[#list + 1] = e end
  end
  return list
end

local function letterLine(e, now)
  local what
  if e.kind == "ahsale" then
    what = "gold for " .. tostring(e.item or "an auction") .. " to " .. tostring(e.to)
  else
    local bits = {}
    if (e.money or 0) > 0 then bits[#bits + 1] = ns.money(e.money) end
    if e.items and #e.items > 0 then bits[#bits + 1] = #e.items .. " item" .. (#e.items > 1 and "s" or "") end
    if (e.cod or 0) > 0 then bits[#bits + 1] = "COD " .. ns.money(e.cod) end
    what = tostring(e.fromName) .. " -> " .. tostring(e.to) .. (#bits > 0 and (" (" .. table.concat(bits, ", ") .. ")") or "")
  end
  local left = (e.arrivesAt or 0) - now
  if left > 0 then return what .. ": " .. ns.duration(left) .. " left (" .. ns.clock(e.arrivesAt) .. ")" end
  return what .. ": arrived"
end
ns.letterLine = letterLine

ns.command("mail", "Mail Clock: letters still on their way", function()
  local now, any = time(), false
  for _, e in ipairs(ns.db().mail) do
    if not e.collected and (e.arrivesAt or 0) > now - 3600 then
      say("  " .. letterLine(e, now))
      any = true
    end
  end
  if not any then say("Mail Clock: no letters on their way.") end
  say("letters to your own characters on this account arrive at once; to other players gold and items take 60 minutes.")
end)

----------------------------------------------------------------------
-- Auctions
----------------------------------------------------------------------

local function postAuction(name, hoursIndex, count)
  local c = ns.char()
  if not c or not name then return end
  local hours = AH_HOURS[tonumber(hoursIndex) or 0]
  local now = time()
  c.auctions[#c.auctions + 1] = {
    item = name, count = count or 1, postedAt = now,
    expiresAt = hours and (now + hours * 3600) or nil, exact = false,
  }
  while #c.auctions > 100 do table.remove(c.auctions, 1) end
end

local function itemNameFromLocation(loc)
  if C_Item and loc then
    return safe(call(C_Item.GetItemName, loc)) or safe(call(C_Item.GetItemLink, loc))
  end
end

if C_AuctionHouse then
  ns.hook(C_AuctionHouse, "PostItem", function(loc, duration, quantity)
    postAuction(itemNameFromLocation(loc), duration, quantity)
  end)
  ns.hook(C_AuctionHouse, "PostCommodity", function(loc, duration, quantity)
    postAuction(itemNameFromLocation(loc), duration, quantity)
  end)
end
-- Classic-style auction house
local function classicPost(_, _, runTime, stackSize, numStacks)
  local name, _, count = call(GetAuctionSellItemInfo)
  name = safe(name)
  for _ = 1, math.max(1, tonumber(numStacks) or 1) do postAuction(name, runTime, tonumber(stackSize) or safe(count)) end
end
if not ns.hook("PostAuction", classicPost) then ns.hook("StartAuction", classicPost) end

-- Exact list when you open "Auctions" at the auction house.
local function ownedRetail()
  local c = ns.char()
  local n = safe(call(C_AuctionHouse.GetNumOwnedAuctions))
  if not c or type(n) ~= "number" then return end
  local now, list = time(), {}
  for i = 1, n do
    local a = call(C_AuctionHouse.GetOwnedAuctionInfo, i)
    if type(a) == "table" and a.status ~= 1 then   -- 1 = sold, waiting for the mail
      local link = safe(a.itemLink)
      local name = link and link:match("%[(.-)%]") or (a.itemKey and safe(call(C_Item.GetItemNameByID, a.itemKey.itemID)))
      local left = safe(a.timeLeftSeconds)
      list[#list + 1] = { item = name or "item", count = safe(a.quantity) or 1, postedAt = now,
                          expiresAt = type(left) == "number" and (now + left) or nil, exact = type(left) == "number" }
    end
  end
  c.auctions = list
end

-- Classic buckets: 1 = under 30 min, 2 = 30 min to 2 h, 3 = 2 to 12 h, 4 = over 12 h
local BUCKET = { { 0, 1800 }, { 1800, 7200 }, { 7200, 43200 }, { 43200, 172800 } }
local function ownedClassic()
  local c = ns.char()
  local n = safe(call(GetNumAuctionItems, "owner"))
  if not c or type(n) ~= "number" then return end
  local now, list, old = time(), {}, {}
  for _, a in ipairs(c.auctions) do old[#old + 1] = a end
  for i = 1, n do
    local name, _, count, _, _, _, _, _, _, _, _, _, _, _, _, saleStatus = call(GetAuctionItemInfo, "owner", i)
    name = safe(name)
    if name and saleStatus ~= 1 then
      local b = BUCKET[safe(call(GetAuctionItemTimeLeft, "owner", i)) or 0]
      local entry = { item = name, count = safe(count) or 1, postedAt = now, exact = false }
      -- keep the time we know from posting when it fits the bucket the game shows
      for j, o in ipairs(old) do
        if o.item == name and o.expiresAt then
          local left = o.expiresAt - now
          if not b or (left >= b[1] and left <= b[2]) then entry.expiresAt, entry.postedAt = o.expiresAt, o.postedAt end
          table.remove(old, j)
          break
        end
      end
      if not entry.expiresAt and b then entry.expiresAt = now + b[2]; entry.latest = true end
      list[#list + 1] = entry
    end
  end
  c.auctions = list
end

ns.on("OWNED_AUCTIONS_UPDATED", ownedRetail)
ns.on("AUCTION_OWNED_LIST_UPDATE", ownedClassic)

local SOLD = ns.pattern(ERR_AUCTION_SOLD_S or "A buyer has been found for your auction of %s.")
local EXPIRED = ns.pattern(ERR_AUCTION_EXPIRED_S or "Your auction of %s has expired.")

local function removeAuction(name)
  local c = ns.char()
  if not c then return end
  for i, a in ipairs(c.auctions) do
    if a.item == name then table.remove(c.auctions, i) return end
  end
end

ns.on("CHAT_MSG_SYSTEM", function(msg)
  if type(msg) ~= "string" or ns.isSecret(msg) then return end
  local sold = SOLD and msg:match(SOLD)
  if sold then
    removeAuction(sold)
    local c, now = ns.char(), time()
    addLetter({ kind = "ahsale", item = sold, to = c and c.name, fromName = "Auction House",
                sentAt = now, arrivesAt = now + DELAY, estimate = true })
    ns.ledger({ kind = "ah_sold", item = sold })
    tell("Mail Clock: " .. sold .. " sold. The gold comes by mail, usually within an hour (by " .. ns.clock(now + DELAY) .. ").")
    return
  end
  local expired = EXPIRED and msg:match(EXPIRED)
  if expired then removeAuction(expired) end
end)

-- For the Login Brief: auctions that end within `withinSec`, and ones that already ended.
function ns.auctionsEnding(c, withinSec)
  local now, soon, ended = time(), {}, {}
  for _, a in ipairs((c or {}).auctions or {}) do
    if a.expiresAt then
      if a.expiresAt <= now then ended[#ended + 1] = a
      elseif a.expiresAt - now <= withinSec then soon[#soon + 1] = a end
    end
  end
  return soon, ended
end

ns.command("auctions", "your auctions and when they run out", function()
  local c, now = ns.char(), time()
  if #c.auctions == 0 then say("no auctions remembered for this character. Open Auctions at the auction house to refresh.") return end
  for _, a in ipairs(c.auctions) do
    local when = a.expiresAt and (a.expiresAt > now and ("ends in " .. (a.exact and "" or "about ") .. ns.duration(a.expiresAt - now))
                                  or "ended, check your mailbox") or "end time unknown"
    say(string.format("  %s x%s: %s", tostring(a.item), tostring(a.count or 1), when))
  end
end)
