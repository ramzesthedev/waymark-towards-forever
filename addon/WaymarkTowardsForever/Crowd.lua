--[[
  Waymark towards Forever: Crowd map.

  Counts how many different players you see nearby (name plates, target,
  mouse-over) in each zone, in 10-minute slots. Only the NUMBER is kept:
  names and player IDs stay in memory for those 10 minutes and are never saved.

  It also guesses your layer from the IDs of the creatures around you (the same
  way layer add-ons do), so Quest partners can tell "same layer" from "other".

  Waymark on your PC turns your counts into a forecast of quiet and busy hours.
  With Waymark online, everyone's counts together make a forecast for each zone
  you can check on your phone before you log in.
  /waymark crowd
]]
local _, ns = ...
local say, call, safe = ns.say, ns.call, ns.safe

local SLOT = 600              -- seconds per sample
local RECENT = 120            -- "here right now" = seen in the last 2 minutes
local MAX_SAMPLES = 3000      -- about two weeks of normal play

local slotStart, slotZone, slotMap
local seen, lastSeen = {}, {}  -- guid -> true (this slot), guid -> time (recent); memory only
local layer, layerVotes = nil, {}

local function store()
  local db = ns.db()
  db.crowd = db.crowd or {}
  db.crowd.samples = db.crowd.samples or {}
  return db.crowd
end

local function n(t) local k = 0; for _ in pairs(t) do k = k + 1 end; return k end

local function flush()
  if slotStart and slotZone and n(seen) > 0 then
    local s = store().samples
    s[#s + 1] = { t = slotStart, zone = slotZone, mapID = slotMap, n = n(seen), layer = layer }
    while #s > MAX_SAMPLES do table.remove(s, 1) end
  end
  seen = {}
  slotStart = nil
end

local function currentSlot(now) return now - (now % SLOT) end

local function note(unit)
  if not ns.setting("crowd") then return end
  if not call(UnitIsPlayer, unit) or call(UnitIsUnit, unit, "player") then return end
  local guid = safe(call(UnitGUID, unit))
  if not guid then return end
  local now = time()
  local zone = safe(call(GetRealZoneText))
  if call(IsInInstance) then return end   -- dungeons say nothing about the open world
  if slotStart ~= currentSlot(now) or slotZone ~= zone then
    flush()
    slotStart, slotZone, slotMap = currentSlot(now), zone, (ns.currentMap())
  end
  seen[guid] = true
  lastSeen[guid] = now
end
ns.crowdNote = note

-- Layer from creature GUIDs: Creature-0-[server]-[instance]-[zoneUID]-[npcID]-[spawn]
local function layerFrom(unit)
  local guid = safe(call(UnitGUID, unit))
  if type(guid) ~= "string" then return end
  local kind, _, _, _, zoneUID, npc = guid:match("^(%a+)%-(%d+)%-(%d+)%-(%d+)%-(%d+)%-(%d+)")
  if kind ~= "Creature" or not zoneUID then return end
  layerVotes[npc] = zoneUID
  local agree, other = {}, nil
  for _, z in pairs(layerVotes) do agree[z] = (agree[z] or 0) + 1 end
  local best, bestN = nil, 0
  for z, k in pairs(agree) do if k > bestN then best, bestN = z, k end end
  layer = best
  ns.layerSure = bestN >= 2
end
ns.layerFrom = layerFrom

function ns.currentLayer() return layer, ns.layerSure end

-- Players seen in the last 2 minutes here (you excluded)
function ns.crowdNow()
  local now, k = time(), 0
  for g, t in pairs(lastSeen) do
    if now - t <= RECENT then k = k + 1 else lastSeen[g] = nil end
  end
  return k
end

function ns.crowdWord(k)
  if k >= 30 then return "packed" elseif k >= 15 then return "busy" elseif k >= 5 then return "lively" end
  return "quiet"
end

-- Your own history for a zone: average players per hour of day. Returns { [0..23] = avg }
function ns.crowdByHour(zone)
  local sum, cnt = {}, {}
  for _, s in ipairs(store().samples) do
    if s.zone == zone then
      local h = tonumber(date("%H", s.t))
      sum[h], cnt[h] = (sum[h] or 0) + s.n, (cnt[h] or 0) + 1
    end
  end
  local out = {}
  for h, v in pairs(sum) do out[h] = v / cnt[h] end
  return out
end

ns.on("NAME_PLATE_UNIT_ADDED", function(unit) note(unit); layerFrom(unit) end)
ns.on("UPDATE_MOUSEOVER_UNIT", function() note("mouseover"); layerFrom("mouseover") end)
ns.on("PLAYER_TARGET_CHANGED", function() note("target"); layerFrom("target") end)
ns.on("ZONE_CHANGED_NEW_AREA", function() flush(); layerVotes, layer, ns.layerSure = {}, nil, false end)
ns.on("PLAYER_LOGOUT", flush)

ns.command("crowd", "Crowd map: how busy it is here, and when it's usually quiet", function()
  local zone = safe(call(GetRealZoneText)) or "?"
  local k = ns.crowdNow()
  say(string.format("Crowd map: %d player%s seen here in the last 2 minutes (%s) in %s.", k, k == 1 and "" or "s", ns.crowdWord(k), zone))
  local l, sure = ns.currentLayer()
  say(l and ("your layer: " .. l .. (sure and "" or " (a guess until you've seen two different creatures)")) or
    "layer not known yet: target or mouse over a couple of creatures.")
  local byHour = ns.crowdByHour(zone)
  local lo, hi
  for h, v in pairs(byHour) do
    if not lo or v < byHour[lo] then lo = h end
    if not hi or v > byHour[hi] then hi = h end
  end
  if lo and hi and lo ~= hi then
    say(string.format("from your own visits: quietest around %02d:00, busiest around %02d:00.", lo, hi))
  end
  say("your phone shows the forecast for every zone (Waymark > Crowd map).")
end)
