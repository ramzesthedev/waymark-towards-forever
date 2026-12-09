--[[
  Waymark towards Forever: Market.

  Prices for what you carry, and a sell list ready when you log in.

  Where prices come from (no other add-on's data is read or copied):
    1. Blizzard's own auction house data, which Waymark on your PC fetches with
       your Battle.net keys once an hour and passes in through Inbox.lua.
    2. What YOU see at the auction house: when you search, Waymark remembers the
       lowest buyout per item (it never searches, bids or buys by itself).
    3. The vendor price the game itself gives for each item.

  What you carry: bags on every change, the bank when you open it.
  Price alerts ("tell me when Linen Cloth sells for 15s or more") are set on your
  phone; Waymark on your PC checks them every hour and notifies you there.
  /waymark sell, /waymark market, /waymark keep ITEM
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe
local C = ns.C

local FRESH = 3 * 86400      -- a price older than this isn't used for the sell list
local AH_CUT = 0.95          -- the auction house keeps 5%
local MIN_GAIN = 1.3         -- sell on the AH only if it beats the vendor by 30%
local MAX_SEEN = 2000

local function store()
  local db = ns.db()
  db.market = db.market or {}
  local m = db.market
  m.seen = m.seen or {}       -- itemID -> { p = copper per item, t, n = listings } (your own AH searches)
  m.names = m.names or {}     -- itemID -> name
  m.vendor = m.vendor or {}   -- itemID -> vendor price per item
  m.keep = m.keep or {}       -- itemID -> true (never on the sell list)
  return m
end
ns.marketStore = store

local function itemName(id)
  local m = store()
  if m.names[id] then return m.names[id] end
  local name, _, quality, _, _, _, _, _, _, _, sell
  if C_Item and C_Item.GetItemInfo then name, _, quality, _, _, _, _, _, _, _, sell = call(C_Item.GetItemInfo, id)
  else name, _, quality, _, _, _, _, _, _, _, sell = call(GetItemInfo, id) end
  if safe(name) then m.names[id] = name end
  if safe(sell) then m.vendor[id] = sell end
  return safe(name)
end

local function info(id)
  local name, _, quality, _, _, _, _, _, _, _, sell
  if C_Item and C_Item.GetItemInfo then name, _, quality, _, _, _, _, _, _, _, sell = call(C_Item.GetItemInfo, id)
  else name, _, quality, _, _, _, _, _, _, _, sell = call(GetItemInfo, id) end
  local m = store()
  if safe(name) then m.names[id] = name end
  if safe(sell) then m.vendor[id] = sell end
  return safe(name) or m.names[id], safe(quality), safe(sell) or m.vendor[id]
end

----------------------------------------------------------------------
-- What you carry
----------------------------------------------------------------------

local function slotInfo(bag, slot)
  if C_Container and C_Container.GetContainerItemInfo then
    local i = call(C_Container.GetContainerItemInfo, bag, slot)
    if type(i) == "table" then return safe(i.itemID) or (safe(i.hyperlink) and tonumber(i.hyperlink:match("item:(%d+)"))), safe(i.stackCount), i.isBound end
    return nil
  end
  local _, count, _, _, _, _, link, _, _, id = call(GetContainerItemInfo, bag, slot)
  id = safe(id) or (safe(link) and tonumber(link:match("item:(%d+)")))
  return id, safe(count)
end

local function numSlots(bag)
  return (C_Container and safe(call(C_Container.GetContainerNumSlots, bag))) or safe(call(GetContainerNumSlots, bag)) or 0
end

local function scan(bags)
  local out, bound = {}, {}
  for _, bag in ipairs(bags) do
    for slot = 1, numSlots(bag) do
      local id, count, isBound = slotInfo(bag, slot)
      if id then
        out[id] = (out[id] or 0) + (count or 1)
        if isBound then bound[id] = true end
      end
    end
  end
  return out, bound
end

function ns.scanBags()
  local c = ns.char()
  if not c or not ns.setting("market") then return end
  c.items, c.bound = scan({ 0, 1, 2, 3, 4 })
  c.itemsAt = time()
end

function ns.scanBank()
  local c = ns.char()
  if not c or not ns.setting("market") then return end
  local bags = { -1 }
  local first = (NUM_BAG_SLOTS or 4) + 1
  for b = first, first + (NUM_BANKBAGSLOTS or 6) - 1 do bags[#bags + 1] = b end
  c.bank = scan(bags)
  c.bankAt = time()
end

local bagTimer
ns.on("BAG_UPDATE_DELAYED", function()
  if bagTimer then return end
  bagTimer = true
  ns.after(3, function() bagTimer = nil; ns.scanBags() end)
end)
ns.on("BANKFRAME_OPENED", function() ns.after(0.5, ns.scanBank) end)
ns.on("PLAYERBANKSLOTS_CHANGED", function() ns.scanBank() end)
ns.on("PLAYER_LOGIN", function() ns.after(4, ns.scanBags) end)

----------------------------------------------------------------------
-- Prices you see at the auction house (only your own searches)
----------------------------------------------------------------------

local function seen(id, unitPrice, listings)
  if not (ns.setting("market") and ns.setting("marketRecord")) then return end
  if not id or not unitPrice or unitPrice <= 0 then return end
  local m = store()
  local s = m.seen[id]
  if not s or time() - s.t > 600 or unitPrice < s.p then
    m.seen[id] = { p = math.floor(unitPrice), t = time(), n = listings }
  end
end
ns.marketSeen = seen

-- Classic-style auction house: results of the search you just made
ns.on("AUCTION_ITEM_LIST_UPDATE", function()
  local n = safe(call(GetNumAuctionItems, "list")) or 0
  local best, count = {}, {}
  for i = 1, n do
    local name, _, stack, _, _, _, _, _, _, buyout, _, _, _, _, _, _, id = call(GetAuctionItemInfo, "list", i)
    id, stack, buyout = safe(id), safe(stack), safe(buyout)
    if id and buyout and buyout > 0 and stack and stack > 0 then
      local unit = buyout / stack
      if not best[id] or unit < best[id] then best[id] = unit end
      count[id] = (count[id] or 0) + 1
      if safe(name) then store().names[id] = name end
    end
  end
  for id, p in pairs(best) do seen(id, p, count[id]) end
end)

-- Modern auction house
ns.on("COMMODITY_SEARCH_RESULTS_UPDATED", function(itemID)
  local r = C_AuctionHouse and call(C_AuctionHouse.GetCommoditySearchResultInfo, itemID, 1)
  if type(r) == "table" then seen(safe(itemID), safe(r.unitPrice), safe(call(C_AuctionHouse.GetNumCommoditySearchResults, itemID))) end
end)
ns.on("ITEM_SEARCH_RESULTS_UPDATED", function(itemKey)
  local r = C_AuctionHouse and call(C_AuctionHouse.GetItemSearchResultInfo, itemKey, 1)
  if type(r) == "table" and type(itemKey) == "table" then seen(safe(itemKey.itemID), safe(r.buyoutAmount)) end
end)

----------------------------------------------------------------------
-- Prices and the sell list
----------------------------------------------------------------------

-- Best known AH price per item: { p, t, src }
function ns.price(id)
  local fromPC = ((ns.inbox().market or {}).prices or {})[id]
  local mine = store().seen[id]
  local best
  if type(fromPC) == "table" and fromPC.p then best = { p = fromPC.p, t = fromPC.t or 0, src = fromPC.src or "auction house data" } end
  if mine and (not best or mine.t > best.t) then best = { p = mine.p, t = mine.t, src = "your search" } end
  return best
end

-- [{ id, name, count, where, action = "ah"|"vendor", each, total }]
function ns.sellList()
  local c = ns.char()
  if not c then return {} end
  local m = store()
  local keepNames = {}
  for _, n in ipairs((ns.inbox().market or {}).keep or {}) do keepNames[tostring(n):lower()] = true end
  local out = {}
  local function consider(items, where, bound)
    for id, count in pairs(items or {}) do
      local name, quality, vendor = info(id)
      local keep = m.keep[id] or (name and keepNames[name:lower()]) or (bound and bound[id])
      if not keep then
        local pr = ns.price(id)
        local ah = pr and (time() - pr.t) < FRESH and math.floor(pr.p * AH_CUT) or nil
        vendor = vendor or 0
        if ah and ah > 0 and ah >= vendor * MIN_GAIN and ah * count >= 100 then
          out[#out + 1] = { id = id, name = name or ("item " .. id), count = count, where = where, action = "ah", each = ah, total = ah * count }
        elseif quality == 0 and vendor > 0 then
          out[#out + 1] = { id = id, name = name or ("item " .. id), count = count, where = where, action = "vendor", each = vendor, total = vendor * count }
        end
      end
    end
  end
  consider(c.items, "bags", c.bound)
  consider(c.bank, "bank")
  table.sort(out, function(a, b) return a.total > b.total end)
  return out
end

-- Price alerts the PC found (Inbox.lua) that are about items you have
function ns.marketAlerts()
  local out = {}
  for _, a in ipairs((ns.inbox().market or {}).alerts or {}) do out[#out + 1] = a end
  return out
end

local function sellLine(e)
  return string.format("%s x%d (%s): %s%s", e.name, e.count, e.where,
    e.action == "ah" and ("auction house, about " .. ns.money(e.total)) or ("vendor, " .. ns.money(e.total)),
    e.action == "ah" and (" (" .. ns.money(e.each) .. " each)") or "")
end
ns.sellLine = sellLine

ns.briefSection(function(c, now)
  if not (ns.setting("market") and ns.setting("marketSell")) then return end
  local lines = {}
  for _, a in ipairs(ns.marketAlerts()) do lines[#lines + 1] = C.gold .. "Price alert: " .. C.r .. tostring(a.text) end
  local list = ns.sellList()
  local total = 0
  for _, e in ipairs(list) do total = total + e.total end
  for i = 1, math.min(4, #list) do lines[#lines + 1] = "Sell: " .. sellLine(list[i]) end
  if #list > 0 then lines[#lines + 1] = C.grey .. "Sell list worth about " .. ns.money(total) .. ". /waymark sell" .. C.r end
  return "Market", lines
end)

ns.command("sell", "Market: what to sell from your bags and bank, and where", function()
  local list = ns.sellList()
  if #list == 0 then say("Market: nothing worth selling right now (or no prices yet: search the auction house, or start Waymark on your PC).") return end
  local total = 0
  for i, e in ipairs(list) do
    total = total + e.total
    if i <= 15 then say("  " .. sellLine(e)) end
  end
  say("about " .. ns.money(total) .. " in all. Prices: Blizzard's auction data from your PC and your own searches. /waymark keep ITEM keeps something off the list.")
end)

ns.command("keep", "Market: never put an item on the sell list, e.g. /waymark keep Linen Cloth", function(rest)
  local want = (rest or ""):lower()
  if want == "" then say("type /waymark keep and the item's name.") return end
  local c = ns.char() or {}
  for _, items in ipairs({ c.items or {}, c.bank or {} }) do
    for id in pairs(items) do
      local name = itemName(id)
      if name and name:lower() == want then
        store().keep[id] = not store().keep[id] or nil
        say(name .. (store().keep[id] and " stays off the sell list." or " can be on the sell list again."))
        return
      end
    end
  end
  say("no item called " .. rest .. " in your bags or bank.")
end)

ns.command("market", "Market: prices for what you carry", function()
  local c = ns.char() or {}
  local rows = {}
  for _, items in ipairs({ c.items or {}, c.bank or {} }) do
    for id, count in pairs(items) do
      local pr = ns.price(id)
      if pr then rows[#rows + 1] = { name = itemName(id) or ("item " .. id), count = count, p = pr } end
    end
  end
  table.sort(rows, function(a, b) return a.p.p * a.count > b.p.p * b.count end)
  if #rows == 0 then say("Market: no prices yet for what you carry. Search the auction house, or let Waymark on your PC fetch Blizzard's data.") return end
  for i = 1, math.min(12, #rows) do
    local r = rows[i]
    say(string.format("  %s x%d: %s each (%s, %s ago)", r.name, r.count, ns.money(r.p.p), r.p.src, ns.duration(time() - r.p.t)))
  end
end)

local function atShop(kind)
  if not (ns.setting("market") and ns.setting("marketSell")) then return end
  ns.scanBags()
  local list, n, total = ns.sellList(), 0, 0
  for _, e in ipairs(list) do
    if e.where == "bags" and e.action == kind then n, total = n + 1, total + e.total end
  end
  if n > 0 then
    say(string.format("%sMarket:%s %d item%s in your bags to sell %s, about %s. /waymark sell", C.gold, C.r, n, n > 1 and "s" or "",
      kind == "ah" and "here" or "to a vendor", ns.money(total)))
  end
end
ns.on("AUCTION_HOUSE_SHOW", function() atShop("ah") end)
ns.on("MERCHANT_SHOW", function() atShop("vendor") end)
