--[[
  Waymark towards Forever: the cards (Login Brief, Verses of Azeroth).
  Plain frames from the game's own templates. Drag to move, Esc or X to close.
]]
local _, ns = ...

local STYLES = {
  brief = { bg = { 0.04, 0.07, 0.13, 0.94 }, border = { 0.95, 0.66, 0.23, 1 }, title = { 0.95, 0.66, 0.23 },
            width = 380, font = "GameFontHighlight", titleFont = "GameFontNormalLarge" },
  verse = { bg = { 0.13, 0.10, 0.06, 0.92 }, border = { 0.78, 0.62, 0.35, 1 }, title = { 1.0, 0.86, 0.55 },
            width = 340, font = "GameFontHighlight", titleFont = "GameFontNormalLarge" },
  social = { bg = { 0.04, 0.10, 0.11, 0.95 }, border = { 0.36, 0.78, 0.72, 1 }, title = { 0.36, 0.78, 0.72 },
             width = 400, font = "GameFontHighlight", titleFont = "GameFontNormalLarge" },
}

local cards = {}

local function makeCard(id, style)
  local st = STYLES[style] or STYLES.brief
  local name = "WaymarkCard_" .. id
  local tpl = BackdropTemplateMixin and "BackdropTemplate" or nil
  local f = CreateFrame("Frame", name, UIParent, tpl)
  f:SetFrameStrata("DIALOG")
  f:SetWidth(st.width)
  f:SetHeight(120)
  f:SetClampedToScreen(true)
  f:SetMovable(true)
  f:EnableMouse(true)
  f:RegisterForDrag("LeftButton")
  f:SetScript("OnDragStart", f.StartMoving)
  f:SetScript("OnDragStop", f.StopMovingOrSizing)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Buttons\\WHITE8X8", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
                    tile = false, edgeSize = 14, insets = { left = 3, right = 3, top = 3, bottom = 3 } })
    f:SetBackdropColor(unpack(st.bg))
    f:SetBackdropBorderColor(unpack(st.border))
  end
  f.title = f:CreateFontString(nil, "OVERLAY", st.titleFont)
  f.title:SetPoint("TOPLEFT", 16, -14)
  f.title:SetPoint("TOPRIGHT", -34, -14)
  f.title:SetJustifyH("LEFT")
  f.title:SetTextColor(unpack(st.title))
  f.body = f:CreateFontString(nil, "OVERLAY", st.font)
  f.body:SetPoint("TOPLEFT", f.title, "BOTTOMLEFT", 0, -10)
  f.body:SetWidth(st.width - 32)
  f.body:SetJustifyH("LEFT")
  f.body:SetJustifyV("TOP")
  if f.body.SetSpacing then f.body:SetSpacing(2) end
  f.foot = f:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
  f.foot:SetPoint("BOTTOMLEFT", 16, 12)
  f.foot:SetPoint("BOTTOMRIGHT", -16, 12)
  f.foot:SetJustifyH("LEFT")
  local close = CreateFrame("Button", nil, f, "UIPanelCloseButton")
  close:SetPoint("TOPRIGHT", -2, -2)
  if UISpecialFrames then table.insert(UISpecialFrames, name) end   -- Esc closes it
  f:Hide()
  f.style = style
  return f
end

-- Shows (or refreshes) a card. opts: style, point = {"CENTER", 0, 120}, foot, fadeAfter (seconds)
function ns.showCard(id, title, text, opts)
  opts = opts or {}
  local f = cards[id]
  if not f then
    f = makeCard(id, opts.style)
    cards[id] = f
    local p = opts.point or { "CENTER", 0, 140 }
    f:SetPoint(p[1], UIParent, p[1], p[2], p[3])
  end
  f.title:SetText(title or "")
  f.body:SetText(text or "")
  f.foot:SetText(opts.foot or "")
  local h = (f.body.GetStringHeight and f.body:GetStringHeight() or 100) or 100
  f:SetHeight(math.max(90, math.min(640, h + 64 + ((opts.foot and opts.foot ~= "") and 16 or 0))))
  f:SetAlpha(1)
  f:Show()
  f.shownAt = GetTime and GetTime() or 0
  if opts.fadeAfter then
    local token = f.shownAt
    ns.after(opts.fadeAfter, function()
      if f.shownAt == token and f:IsShown() then
        if UIFrameFadeOut then
          UIFrameFadeOut(f, 2, 1, 0)
          ns.after(2.1, function() if f.shownAt == token then f:Hide() end end)
        else
          f:Hide()
        end
      end
    end)
  end
  return f
end

function ns.hideCard(id) if cards[id] then cards[id]:Hide() end end
function ns.cardShown(id) return cards[id] and cards[id]:IsShown() or false end

local promptButtons = {}   -- card id -> its buttons

-- A card with up to three buttons along the bottom. buttons = { { "Invite", fn }, ... }
-- A button only runs when you click it; the card closes afterwards.
function ns.showPrompt(id, title, text, buttons, opts)
  opts = opts or {}
  opts.foot = opts.foot or " "
  local f = ns.showCard(id, title, text, opts)
  promptButtons[id] = promptButtons[id] or {}
  local list = promptButtons[id]
  f.buttons = list
  for _, b in ipairs(list) do b:Hide() end
  local x = 16
  for i, spec in ipairs(buttons or {}) do
    local b = list[i]
    if not b then
      b = CreateFrame("Button", nil, f, "UIPanelButtonTemplate")
      b:SetSize(104, 22)
      list[i] = b
    end
    b:ClearAllPoints()
    b:SetPoint("BOTTOMLEFT", f, "BOTTOMLEFT", x, 30)
    b:SetText(spec[1])
    b:SetScript("OnClick", function()
      f:Hide()
      if spec[2] then pcall(spec[2]) end
    end)
    b:Show()
    x = x + 112
  end
  local h = (f.body.GetStringHeight and f.body:GetStringHeight() or 100) or 100
  f:SetHeight(math.max(120, math.min(640, h + 64 + 16 + ((buttons and #buttons > 0) and 30 or 0))))
  return f
end

-- A big line in the middle of the screen (like the game's own red error text).
function ns.alert(msg, r, g, b)
  if UIErrorsFrame and UIErrorsFrame.AddMessage then
    UIErrorsFrame:AddMessage(msg, r or 1, g or 0.8, b or 0.25, 1, 5)
  end
end

-- Colour helpers for card text
ns.C = {
  amber = "|cffF2A93B", teal = "|cff5CC8B8", grey = "|cffA3AECB", red = "|cffF08C72", gold = "|cffF2C94C",
  white = "|cffFFFFFF", r = "|r",
}
