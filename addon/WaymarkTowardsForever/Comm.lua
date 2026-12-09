--[[
  Waymark towards Forever: talking to other Waymark players (add-on messages).

  Used by Quest partners, Leveling with friends, People Book (endorsements) and
  Ranked duels. Only Waymark copies read these messages; other players never
  see them in chat. Nothing here clicks, invites or accepts anything for you.

  Ways a message travels:
    - WHISPER to one player (crew status, team-up asks, endorsements, duel hello)
    - PARTY / GUILD (tournament results for your guild)
    - a hidden channel "WaymarkTF<n>" for nearby Waymark players (Quest partners
      only, and only while that feature is on; you can leave it at any time)

  Messages are short text: "1|TYPE|field|field". Unknown types are ignored, so
  friends on an older Waymark don't break anything.
]]
local _, ns = ...
local call, safe = ns.call, ns.safe

local PREFIX = "WMTF"
local PROTO = "1"
local CHANNEL_BASE = "WaymarkTF"
local MAX_PER_SECOND = 4

local listeners = {}
local sentThisSecond, secondStamp = 0, 0

function ns.commOn(kind, fn)
  listeners[kind] = listeners[kind] or {}
  table.insert(listeners[kind], fn)
end

local function api()
  return C_ChatInfo and C_ChatInfo.SendAddonMessage and C_ChatInfo or nil
end

-- "a|b" -> "a/b": fields can't contain the separator.
local function clean(v)
  v = tostring(v == nil and "" or v)
  return (v:gsub("|", "/"):gsub("\n", " "))
end

function ns.encode(kind, ...)
  local parts = { PROTO, kind }
  for i = 1, select("#", ...) do parts[#parts + 1] = clean((select(i, ...))) end
  return table.concat(parts, "|")
end

function ns.decode(text)
  if type(text) ~= "string" then return nil end
  local parts = {}
  for p in (text .. "|"):gmatch("(.-)|") do parts[#parts + 1] = p end
  if parts[1] ~= PROTO or not parts[2] then return nil end
  return parts[2], { select(3, unpack(parts)) }
end

-- Our own name without realm, and other names the way the game shows them.
function ns.shortName(name)
  if type(name) ~= "string" then return nil end
  if Ambiguate then
    local ok, n = pcall(Ambiguate, name, "none")
    if ok and type(n) == "string" then return n end
  end
  return name
end

local function canSend()
  local now = GetTime and GetTime() or time()
  if math.floor(now) ~= secondStamp then secondStamp, sentThisSecond = math.floor(now), 0 end
  if sentThisSecond >= MAX_PER_SECOND then return false end
  sentThisSecond = sentThisSecond + 1
  return true
end

-- Returns true when the message went out.
function ns.send(kind, chatType, target, ...)
  local a = api()
  if not a then return false end
  if not canSend() then return false end
  local text = ns.encode(kind, ...)
  if #text > 250 then text = text:sub(1, 250) end
  local ok = pcall(a.SendAddonMessage, PREFIX, text, chatType, target)
  return ok
end

function ns.whisper(name, kind, ...) if name then return ns.send(kind, "WHISPER", name, ...) end end

----------------------------------------------------------------------
-- The hidden channel for nearby Waymark players
----------------------------------------------------------------------

local channelName

local function factionChannel()
  local f = safe(call(UnitFactionGroup, "player")) or "N"
  return CHANNEL_BASE .. f:sub(1, 1)
end

function ns.joinChannel()
  if channelName or not JoinTemporaryChannel then return channelName end
  local name = factionChannel()
  call(JoinTemporaryChannel, name)
  -- keep it out of every chat window
  if ChatFrame_RemoveChannel then
    for i = 1, (NUM_CHAT_WINDOWS or 10) do
      local cf = _G["ChatFrame" .. i]
      if cf then call(ChatFrame_RemoveChannel, cf, name) end
    end
  end
  channelName = name
  return name
end

function ns.leaveChannel()
  if channelName and LeaveChannelByName then call(LeaveChannelByName, channelName) end
  channelName = nil
end

function ns.broadcast(kind, ...)
  local name = channelName or ns.joinChannel()
  if not name or not GetChannelName then return false end
  local id = call(GetChannelName, name)
  if not id or id == 0 then return false end
  return ns.send(kind, "CHANNEL", id, ...)
end

----------------------------------------------------------------------
-- Incoming
----------------------------------------------------------------------

ns.on("PLAYER_LOGIN", function()
  if C_ChatInfo and C_ChatInfo.RegisterAddonMessagePrefix then call(C_ChatInfo.RegisterAddonMessagePrefix, PREFIX) end
end)

ns.on("CHAT_MSG_ADDON", function(prefix, text, channel, sender)
  if prefix ~= PREFIX then return end
  local from = ns.shortName(safe(sender))
  if not from then return end
  local me = safe(call(UnitName, "player"))
  if from == me then return end
  local kind, fields = ns.decode(text)
  if not kind then return end
  for _, fn in ipairs(listeners[kind] or {}) do pcall(fn, from, fields, channel) end
end)

ns.COMM_PREFIX = PREFIX
