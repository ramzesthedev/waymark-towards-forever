"""
Waymark towards Forever 0.7: the PC side of People Book, Chronicle, Quest partners,
Leveling with friends, Crowd map, Market and Ranked duels.

Pure data and helpers (no web pages here; those are in waymark_pages.py):
  - People Book search in plain words: "the priest from Deadmines last Tuesday"
  - Chronicle: screenshots matched to milestones, share cards (PNG), monthly saga,
    posting a card to your own Discord webhook when you press the button
  - Crowd map: quiet and busy hours from your own counts (Waymark online adds everyone's)
  - Market: Blizzard's auction data (official API, your keys), sell list, price alerts
  - Crew: friends, session times and votes for Leveling with friends
  - Ranked duels: ratings, tournaments and brackets

Everything is kept in ~/.waymark (social.json, market_prices.json). Nothing here
reads or copies data from other add-ons.
"""
import datetime
import hashlib
import io
import json
import os
import re
import statistics
import time
import urllib.parse
import urllib.request

HOME = os.path.join(os.path.expanduser("~"), ".waymark")
SOCIAL_PATH = os.path.join(HOME, "social.json")
PRICES_PATH = os.path.join(HOME, "market_prices.json")

ENDORSE = [("kind", "Kind"), ("skilled", "Skilled"), ("teacher", "Teacher"),
           ("leader", "Leader"), ("fair", "Fair loot"), ("lifesaver", "Lifesaver")]
ENDORSE_LABEL = dict(ENDORSE)

CLASS_WORDS = {
    "warrior": "WARRIOR", "warriors": "WARRIOR", "war": "WARRIOR", "paladin": "PALADIN", "paladins": "PALADIN",
    "pally": "PALADIN", "hunter": "HUNTER", "hunters": "HUNTER", "rogue": "ROGUE", "rogues": "ROGUE",
    "priest": "PRIEST", "priests": "PRIEST", "shaman": "SHAMAN", "shamans": "SHAMAN", "shammy": "SHAMAN",
    "mage": "MAGE", "mages": "MAGE", "warlock": "WARLOCK", "warlocks": "WARLOCK", "lock": "WARLOCK",
    "druid": "DRUID", "druids": "DRUID",
}
ROLE_WORDS = {
    "healer": {"PRIEST", "DRUID", "PALADIN", "SHAMAN"}, "heals": {"PRIEST", "DRUID", "PALADIN", "SHAMAN"},
    "tank": {"WARRIOR", "DRUID", "PALADIN"}, "tanks": {"WARRIOR", "DRUID", "PALADIN"},
}
WEEKDAYS = {"monday": 0, "mon": 0, "tuesday": 1, "tue": 1, "tues": 1, "wednesday": 2, "wed": 2, "thursday": 3,
            "thu": 3, "thurs": 3, "friday": 4, "fri": 4, "saturday": 5, "sat": 5, "sunday": 6, "sun": 6}
MONTHS = {m.lower(): i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July",
                                               "August", "September", "October", "November", "December"], 1)}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})
STOP = {"the", "a", "an", "from", "in", "at", "on", "with", "who", "that", "was", "we", "i", "me", "my", "of",
        "ran", "run", "met", "guy", "girl", "player", "one", "person", "someone", "and", "to", "for", "during"}
ALIASES = {"dm": "the deadmines", "vc": "the deadmines", "deadmines": "the deadmines", "wc": "wailing caverns",
           "sfk": "shadowfang keep", "bfd": "blackfathom deeps", "stocks": "the stockade", "rfc": "ragefire chasm",
           "rfk": "razorfen kraul", "rfd": "razorfen downs", "gnomer": "gnomeregan", "sm": "scarlet monastery",
           "zf": "zul'farrak", "mara": "maraudon", "st": "sunken temple", "brd": "blackrock depths",
           "lbrs": "lower blackrock spire", "ubrs": "upper blackrock spire", "strat": "stratholme", "scholo": "scholomance",
           "ulda": "uldaman"}


def _now():
    return int(time.time())


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, type(default)) else default
    except (OSError, ValueError):
        return default


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


class SocialError(ValueError):
    pass


# --------------------------------------------------------------------------
# What you set on the PC or phone (crew, watches, tournaments, Discord)
# --------------------------------------------------------------------------
class SocialStore:
    def __init__(self, path=None):
        self.path = path or SOCIAL_PATH

    def load(self):
        d = _load(self.path, {})
        d.setdefault("crew", {})
        d["crew"].setdefault("members", [])
        d["crew"].setdefault("sessions", [])
        d.setdefault("market", {})
        d["market"].setdefault("watches", [])
        d["market"].setdefault("keep", [])
        d.setdefault("tournaments", [])
        d.setdefault("discord", {})
        return d

    def save(self, d):
        _save(self.path, d)

    # ----- crew -----
    def crew_add(self, name):
        name = (name or "").strip().split("-")[0][:24]
        if not re.fullmatch(r"[^\W\d_]{2,24}", name or "", re.UNICODE):
            raise SocialError("Type the friend's character name (letters only).")
        d = self.load()
        name = name[0].upper() + name[1:]
        if name in d["crew"]["members"]:
            raise SocialError(f"{name} is already in your crew.")
        if len(d["crew"]["members"]) >= 8:
            raise SocialError("A crew has room for 8 friends.")
        d["crew"]["members"].append(name)
        self.save(d)
        return name

    def crew_remove(self, name):
        d = self.load()
        d["crew"]["members"] = [m for m in d["crew"]["members"] if m != name]
        self.save(d)

    def propose(self, at, title, by):
        if not isinstance(at, int) or at < _now():
            raise SocialError("Pick a time in the future.")
        d = self.load()
        s = {"id": "p" + hashlib.sha1(f"{at}{title}{_now()}".encode()).hexdigest()[:8], "at": at,
             "title": (title or "crew night").strip()[:60] or "crew night", "by": by, "votes": {}}
        d["crew"]["sessions"].append(s)
        d["crew"]["sessions"] = [x for x in d["crew"]["sessions"] if x["at"] > _now() - 86400][-20:]
        self.save(d)
        return s

    def vote(self, sid, who, answer):
        if answer not in ("yes", "maybe", "no"):
            raise SocialError("Answer yes, maybe or no.")
        d = self.load()
        for s in d["crew"]["sessions"]:
            if s["id"] == sid:
                s.setdefault("votes", {})[who] = answer
                self.save(d)
                return s
        raise SocialError("That session isn't there any more.")

    def remove_session(self, sid):
        d = self.load()
        d["crew"]["sessions"] = [s for s in d["crew"]["sessions"] if s["id"] != sid]
        self.save(d)

    # ----- market -----
    def add_watch(self, name, op, price_copper, item_id=None):
        name = (name or "").strip()[:60]
        if not name:
            raise SocialError("Type the item's name.")
        if op not in (">=", "<="):
            raise SocialError("Choose 'sells for at least' or 'drops to'.")
        if not isinstance(price_copper, int) or price_copper <= 0:
            raise SocialError("Type a price, e.g. 1g 50s or 15s.")
        d = self.load()
        w = {"id": "w" + hashlib.sha1(f"{name}{op}{price_copper}{_now()}".encode()).hexdigest()[:8],
             "name": name, "itemId": item_id, "op": op, "price": price_copper}
        d["market"]["watches"].append(w)
        d["market"]["watches"] = d["market"]["watches"][-40:]
        self.save(d)
        return w

    def remove_watch(self, wid):
        d = self.load()
        d["market"]["watches"] = [w for w in d["market"]["watches"] if w["id"] != wid]
        self.save(d)

    # ----- tournaments -----
    def add_tournament(self, name, at, ruleset, players):
        players = [p.strip()[:24] for p in players if p.strip()]
        players = list(dict.fromkeys(players))
        if len(players) < 2:
            raise SocialError("A tournament needs at least two players.")
        if len(players) > 16:
            raise SocialError("Up to 16 players.")
        if ruleset not in ("open", "level", "bracket"):
            raise SocialError("Duel rules: open, level or bracket.")
        d = self.load()
        t = {"id": "t" + hashlib.sha1(f"{name}{at}{_now()}".encode()).hexdigest()[:8], "name": (name or "Duel night")[:60],
             "at": at, "ruleset": ruleset, "players": players, "matches": round_robin(players)}
        d["tournaments"].append(t)
        d["tournaments"] = d["tournaments"][-10:]
        self.save(d)
        return t

    def set_discord(self, url):
        url = (url or "").strip()
        if url and not re.match(r"^https://(discord\.com|discordapp\.com|ptb\.discord\.com|canary\.discord\.com)/api/webhooks/\d+/[\w-]+$", url):
            raise SocialError("Paste a Discord webhook address (Server settings > Integrations > Webhooks > Copy URL).")
        d = self.load()
        d["discord"]["webhook"] = url or None
        self.save(d)


# --------------------------------------------------------------------------
# People Book search: "the priest from Deadmines last Tuesday"
# --------------------------------------------------------------------------
def _day_start(ts):
    lt = time.localtime(ts)
    return int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday, 0, 0, 0, 0, 0, -1)))


def parse_query(q, places=(), now=None):
    """Plain words -> filters. Returns dict(classes, place, since, until, level, kinds, words, understood)."""
    now = now or _now()
    text = (q or "").lower().replace("'s", "").replace(",", " ")
    tokens = re.findall(r"[\w']+", text)
    out = {"classes": set(), "place": None, "since": None, "until": None, "level": None, "kinds": set(),
           "words": [], "understood": []}
    used = set()
    # places: longest match of a known place name in the text
    norm = " ".join(tokens)
    best = None
    for p in places:
        pl = p.lower()
        short = pl[4:] if pl.startswith("the ") else pl
        for cand in {pl, short}:
            if cand and re.search(r"\b" + re.escape(cand) + r"\b", norm) and (not best or len(cand) > len(best[1])):
                best = (p, cand)
    for i, t in enumerate(tokens):
        if not best and t in ALIASES:
            target = ALIASES[t]
            for p in places:
                if p.lower() == target or p.lower().startswith(target):
                    best = (p, t)
                    break
    if best:
        out["place"] = best[0]
        out["understood"].append(f"place: {best[0]}")
        used.update(best[1].split())
    # time
    today = _day_start(now)
    i = 0
    while i < len(tokens):
        t = tokens[i]
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if t == "today":
            out["since"], out["until"] = today, now
            used.add(t)
        elif t == "yesterday":
            out["since"], out["until"] = today - 86400, today
            used.add(t)
        elif t in ("last", "this") and nxt in ("week", "month"):
            span = 7 if nxt == "week" else 31
            # people say "last week" for "some days ago": take the last two weeks (or months), newest first
            out["since"], out["until"] = now - (1 if t == "this" else 2) * span * 86400, now
            used.update((t, nxt))
            i += 1
        elif t in WEEKDAYS or (t in ("last", "on") and nxt in WEEKDAYS):
            day = WEEKDAYS[nxt] if t in ("last", "on") else WEEKDAYS[t]
            back = (datetime.date.fromtimestamp(now).weekday() - day) % 7
            if back == 0:
                back = 7 if t == "last" else 0
            start = today - back * 86400
            out["since"], out["until"] = start - 6 * 3600, start + 30 * 3600   # a little slack around midnight
            used.update((t, nxt) if t in ("last", "on") else (t,))
            if t in ("last", "on"):
                i += 1
        elif t.isdigit() and nxt in ("days", "day") and i + 2 < len(tokens) and tokens[i + 2] == "ago":
            d = int(t)
            out["since"], out["until"] = today - (d + 1) * 86400, today - (d - 1) * 86400
            used.update((t, nxt, "ago"))
            i += 2
        elif t in MONTHS and not t == "may" or (t == "may" and nxt.isdigit()):
            m = MONTHS[t]
            y = time.localtime(now).tm_year
            if m > time.localtime(now).tm_mon:
                y -= 1
            start = int(time.mktime((y, m, 1, 0, 0, 0, 0, 0, -1)))
            end = int(time.mktime((y + (m == 12), m % 12 + 1, 1, 0, 0, 0, 0, 0, -1)))
            if nxt.isdigit() and 1 <= int(nxt) <= 31:
                start = int(time.mktime((y, m, int(nxt), 0, 0, 0, 0, 0, -1)))
                end = start + 86400
                used.add(nxt)
                i += 1
            out["since"], out["until"] = start, end
            used.add(t)
        elif t in ("level", "lvl", "lv") and nxt.isdigit():
            out["level"] = int(nxt)
            used.update((t, nxt))
            i += 1
        i += 1
    if out["since"]:
        out["understood"].append("when: " + time.strftime("%a %d %b", time.localtime(max(out["since"], 0) + 6 * 3600)) +
                                 ("" if out["until"] - out["since"] <= 2 * 86400 else
                                  " to " + time.strftime("%a %d %b", time.localtime(out["until"]))))
    for t in tokens:
        if t in used:
            continue
        if t in CLASS_WORDS:
            out["classes"].add(CLASS_WORDS[t])
            out["understood"].append(f"class: {t}")
        elif t in ROLE_WORDS:
            out["classes"] |= ROLE_WORDS[t]
            out["understood"].append(f"role: {t}")
        elif t in ENDORSE_LABEL or t in ("lifesaving", "helpful"):
            out["kinds"].add("lifesaver" if t == "lifesaving" else ("kind" if t == "helpful" else t))
            out["understood"].append(f"endorsed: {t}")
        elif t not in STOP and len(t) > 1:
            out["words"].append(t)
    return out


def known_places(social, extra=()):
    places = set(extra)
    for r in social.get("runs") or []:
        if r.get("instance"):
            places.add(r["instance"])
    for p in (social.get("players") or {}).values():
        places.update(k for k in (p.get("places") or {}) if k)
    return sorted(places)


def search_people(social, q, extra_places=(), now=None):
    """Returns (results, parsed). Each result: {name, class, level, guild, note, runs, why, score}."""
    now = now or _now()
    places = known_places(social, extra_places)
    f = parse_query(q, places, now)
    players = social.get("players") or {}
    runs = social.get("runs") or []
    results = []
    for name, p in players.items():
        cls = (p.get("class") or "").upper()
        score, why = 0, []
        if f["classes"]:
            if cls not in f["classes"]:
                continue
            score += 2
        if f["level"] is not None and p.get("level") and abs(int(p["level"]) - f["level"]) > 3:
            continue
        if f["kinds"]:
            have = set((p.get("gave") or {}).keys()) | set((p.get("endorsedMe") or {}).keys())
            if not f["kinds"] & have:
                continue
            score += 2
        hay = " ".join(str(x or "") for x in (name, p.get("guild"), p.get("note"), p.get("lastPlace"))).lower()
        if any(w not in hay for w in f["words"]):
            continue
        score += len(f["words"]) * 3
        matched = []
        for r in runs:
            if not any(m.get("name") == name for m in r.get("roster") or []):
                continue
            if f["place"] and (r.get("instance") or "").lower() != f["place"].lower():
                continue
            t = r.get("ended") or r.get("t") or 0
            if f["since"] and not (f["since"] <= t <= f["until"]):
                continue
            matched.append(r)
        if f["place"] or f["since"]:
            if matched:
                score += 5
            else:
                # met there or then without a full run?
                last = p.get("last") or 0
                ok_place = not f["place"] or f["place"] in (p.get("places") or {}) or (p.get("lastPlace") or "") == f["place"]
                ok_time = not f["since"] or f["since"] <= last <= f["until"]
                if not (ok_place and ok_time):
                    continue
                score += 1
        if matched:
            r = max(matched, key=lambda r: r.get("ended") or r.get("t") or 0)
            why.append(f"ran {r.get('instance')} with you on {time.strftime('%a %d %b', time.localtime(r.get('ended') or r.get('t')))}")
        if p.get("note"):
            why.append(f"your note: {p['note']}")
        if p.get("gave"):
            why.append("you endorsed: " + ", ".join(ENDORSE_LABEL.get(k, k) for k in p["gave"]))
        if p.get("endorsedMe"):
            why.append("endorsed you: " + ", ".join(ENDORSE_LABEL.get(k, k) for k in p["endorsedMe"]))
        results.append({"name": name, "class": cls, "level": p.get("level"), "guild": p.get("guild"), "note": p.get("note"),
                        "runs": sorted(matched, key=lambda r: -(r.get("t") or 0)), "count": p.get("count") or 0,
                        "last": p.get("last"), "why": why, "score": score})
    results.sort(key=lambda r: (-r["score"], -(r["last"] or 0)))
    return results, f


# --------------------------------------------------------------------------
# Endorsements: what Waymark online confirmed
# --------------------------------------------------------------------------
def endorsement_summary(social, checked=None):
    """Counts of endorsements you received, by kind; `checked` = ids Waymark online verified."""
    got = social.get("got") or []
    by = {}
    for g in got:
        k = g.get("kind")
        if k not in ENDORSE_LABEL:
            continue
        e = by.setdefault(k, {"kind": k, "label": ENDORSE_LABEL[k], "n": 0, "checked": 0})
        e["n"] += 1
        if checked and (g.get("run"), g.get("from")) in checked:
            e["checked"] += 1
    return sorted(by.values(), key=lambda e: -e["n"])


# --------------------------------------------------------------------------
# Chronicle: screenshots, share cards, saga
# --------------------------------------------------------------------------
SHOT_RE = re.compile(r"^WoWScrnShot_(\d{2})(\d{2})(\d{2})_(\d{2})(\d{2})(\d{2})\.(jpg|jpeg|png|tga)$", re.I)


def screenshots_dir(root):
    if not root:
        return None
    for flavor in ("_forever_", "_classic_era_", "_classic_", "_retail_"):
        d = os.path.join(root, flavor, "Screenshots")
        if os.path.isdir(d):
            return d
    return None


def list_screenshots(folder):
    """[(time, filename)] newest last. Time from the file name (local time) or the file's date."""
    out = []
    if not folder or not os.path.isdir(folder):
        return out
    for fn in os.listdir(folder):
        m = SHOT_RE.match(fn)
        if not m:
            continue
        mo, dd, yy, hh, mi, ss = (int(x) for x in m.groups()[:6])
        try:
            t = int(time.mktime((2000 + yy, mo, dd, hh, mi, ss, 0, 0, -1)))
        except (OverflowError, ValueError):
            t = int(os.path.getmtime(os.path.join(folder, fn)))
        out.append((t, fn))
    out.sort()
    return out


def match_screenshots(entries, shots, before=3, after=20):
    """{index in entries: filename} for milestones with a screenshot taken just after them."""
    out, taken = {}, set()
    for i, e in enumerate(entries):
        if not e.get("shot"):
            continue
        at = e.get("shotAt") or e.get("t") or 0
        best = None
        for t, fn in shots:
            if fn in taken:
                continue
            if at - before <= t <= at + after and (best is None or abs(t - at) < abs(best[0] - at)):
                best = (t, fn)
        if best:
            out[i] = best[1]
            taken.add(best[1])
    return out


def _font(size, bold=False):
    from PIL import ImageFont
    names = (["georgiab.ttf", "seguisb.ttf", "arialbd.ttf", "DejaVuSerif-Bold.ttf"] if bold else
             ["georgia.ttf", "segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"])
    for n in names:
        for d in ("", os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")):
            try:
                return ImageFont.truetype(os.path.join(d, n) if d else n, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _wrap(draw, text, font, width):
    words, lines, cur = (text or "").split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=font) <= width:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def share_card_png(entry, image_path=None, footer="Waymark towards Forever"):
    """A 1200x630 card (the size Discord and others preview well): the screenshot on the
    left, the milestone on the right in Waymark's colours. Returns PNG bytes, or None
    without Pillow."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return None
    W, H, split = 1200, 630, 720
    card = Image.new("RGB", (W, H), (11, 16, 32))
    if image_path and os.path.isfile(image_path):
        try:
            shot = Image.open(image_path).convert("RGB")
            sw, sh = shot.size
            scale = max(split / sw, H / sh)
            shot = shot.resize((int(sw * scale) + 1, int(sh * scale) + 1))
            left = (shot.size[0] - split) // 2
            top = (shot.size[1] - H) // 2
            card.paste(shot.crop((left, top, left + split, top + H)), (0, 0))
        except OSError:
            pass
    else:
        d0 = ImageDraw.Draw(card)
        for y in range(H):
            c = int(19 + 20 * y / H)
            d0.line([(0, y), (split, y)], fill=(c, c + 6, c + 26))
    d = ImageDraw.Draw(card)
    d.rectangle([split, 0, W, H], fill=(19, 26, 46))
    d.rectangle([split, 0, split + 6, H], fill=(242, 169, 59))
    x, y, width = split + 40, 48, W - split - 80
    small, mid, big = _font(24), _font(28), _font(44, bold=True)
    when = time.strftime("%d %B %Y", time.localtime(entry.get("t") or 0))
    d.text((x, y), when.upper(), font=small, fill=(163, 174, 203))
    y += 46
    for line in _wrap(d, entry.get("title") or "", big, width)[:4]:
        d.text((x, y), line, font=big, fill=(242, 169, 59))
        y += 54
    y += 8
    for line in _wrap(d, entry.get("text") or "", mid, width)[:4]:
        d.text((x, y), line, font=mid, fill=(233, 237, 247))
        y += 36
    who = " · ".join(str(v) for v in (entry.get("char"), ("level " + str(entry["level"])) if entry.get("level") else None,
                                      entry.get("zone")) if v)
    d.text((x, H - 110), who, font=mid, fill=(92, 200, 184))
    d.text((x, H - 64), footer, font=small, fill=(163, 174, 203))
    buf = io.BytesIO()
    card.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def month_bounds(year, month):
    start = int(time.mktime((year, month, 1, 0, 0, 0, 0, 0, -1)))
    end = int(time.mktime((year + (month == 12), month % 12 + 1, 1, 0, 0, 0, 0, 0, -1)))
    return start, end


def month_saga(social, year, month, only_chars=None, guild=None):
    """The month told as a short saga, ready to paste in Discord (under 2000 characters).
    only_chars: names to include; guild: include every character of yours in that guild."""
    start, end = month_bounds(year, month)
    chars = social.get("characters") or {}
    names = set(only_chars or [])
    if guild:
        names |= {c.get("name") for c in chars.values() if c.get("guild") == guild}
    if not names:
        names = {c.get("name") for c in chars.values() if c.get("name")}
    entries = [e for e in social.get("chronicle") or [] if start <= (e.get("t") or 0) < end and e.get("char") in names]
    runs = [r for r in social.get("runs") or [] if start <= (r.get("t") or 0) < end and r.get("char") in names]
    duels = [d for d in (social.get("duels") or {}).get("list", []) if start <= (d.get("t") or 0) < end and d.get("char") in names]
    got = [g for g in social.get("got") or [] if start <= (g.get("t") or 0) < end and g.get("char") in names]
    month_name = time.strftime("%B %Y", time.localtime(start + 86400))
    title = f"The saga of {guild}, {month_name}" if guild else f"Our saga, {month_name}"
    paras, stats = [], {"pages": len(entries), "runs": len(runs), "duelsWon": sum(1 for d in duels if d.get("won")),
                        "duels": len(duels), "endorsements": len(got)}
    for n in sorted(names):
        mine = [e for e in entries if e.get("char") == n]
        if not mine:
            continue
        levels = [e.get("newLevel") or e.get("level") for e in mine if e.get("kind") == "level"]
        bits = []
        if levels:
            lo, hi = min(levels), max(levels)
            bits.append(f"climbed to level {hi}" if lo == hi else f"climbed from level {lo - 1} to {hi}")
        zones = [e["title"].replace("First steps in ", "") for e in mine if e.get("kind") == "zone"]
        if zones:
            bits.append("first walked " + _and(zones[:4]) + (f" and {len(zones) - 4} more lands" if len(zones) > 4 else ""))
        bosses = [e["title"].replace("Defeated ", "") for e in mine if e.get("kind") == "boss"]
        if bosses:
            bits.append("brought down " + _and(bosses[:3]) + (f" and {len(bosses) - 3} more" if len(bosses) > 3 else ""))
        profs = [e["title"] for e in mine if e.get("kind") == "profession"]
        if profs:
            bits.append("reached " + _and(profs))
        verses = [e for e in mine if e.get("kind") == "verse"]
        if verses:
            bits.append(f"found {len(verses)} verse{'s' if len(verses) > 1 else ''} of Azeroth")
        if bits:
            paras.append(f"**{n}** " + _and(bits) + ".")
    if runs:
        inst = {}
        for r in runs:
            inst[r.get("instance")] = inst.get(r.get("instance"), 0) + 1
        top = sorted(inst.items(), key=lambda x: -x[1])[:3]
        companions = {}
        for r in runs:
            for m in r.get("roster") or []:
                companions[m.get("name")] = companions.get(m.get("name"), 0) + 1
        best = sorted(companions.items(), key=lambda x: -x[1])[:3]
        paras.append(f"Dungeons: {len(runs)} run{'s' if len(runs) > 1 else ''}, most of all " +
                     _and([f"{k} ({v})" for k, v in top]) + "." +
                     (" Faithful companions: " + _and([k for k, _ in best]) + "." if best else ""))
    if got:
        kinds = {}
        for g in got:
            kinds[g.get("kind")] = kinds.get(g.get("kind"), 0) + 1
        paras.append(f"Endorsed {len(got)} time{'s' if len(got) > 1 else ''}: " +
                     _and([f"{ENDORSE_LABEL.get(k, k)} x{v}" for k, v in sorted(kinds.items(), key=lambda x: -x[1])]) + ".")
    if duels:
        paras.append(f"At the duelling ground: {stats['duelsWon']} won of {len(duels)}.")
    if not paras:
        paras.append("A quiet month on the road. The next page is still blank.")
    text = f"## {title}\n\n" + "\n\n".join(paras) + "\n\n*Written by Waymark towards Forever*"
    if len(text) > 1990:
        text = text[:1950].rsplit("\n", 1)[0] + "\n\n*…more in Waymark*"
    return {"title": title, "text": text, "stats": stats, "month": month_name}


def _and(items):
    items = [str(i) for i in items if i]
    if len(items) <= 1:
        return "".join(items)
    return ", ".join(items[:-1]) + " and " + items[-1]


def post_discord(webhook, text=None, png=None, filename="waymark.png", opener=None):
    """Posts to YOUR Discord webhook. Only called when you press the button."""
    if not webhook:
        raise SocialError("Add your guild's Discord webhook first.")
    boundary = "waymark" + hashlib.sha1(str(time.time()).encode()).hexdigest()[:16]
    parts = []
    payload = json.dumps({"content": (text or "")[:1990], "username": "Waymark", "allowed_mentions": {"parse": []}})
    parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="payload_json"\r\nContent-Type: application/json\r\n\r\n{payload}\r\n'.encode())
    if png:
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="files[0]"; filename="{filename}"\r\nContent-Type: image/png\r\n\r\n'.encode()
                     + png + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    req = urllib.request.Request(webhook, data=b"".join(parts), method="POST",
                                 headers={"Content-Type": f"multipart/form-data; boundary={boundary}",
                                          "User-Agent": "Waymark (open source)"})
    try:
        with (opener or urllib.request.urlopen)(req, timeout=20) as r:
            return r.status
    except urllib.error.HTTPError as e:
        raise SocialError(f"Discord said no ({e.code}). Check the webhook address.")
    except (urllib.error.URLError, OSError) as e:
        raise SocialError(f"Couldn't reach Discord: {e}")


# --------------------------------------------------------------------------
# Crowd map
# --------------------------------------------------------------------------
def crowd_zones(samples):
    z = {}
    for s in samples:
        if s.get("zone"):
            z[s["zone"]] = z.get(s["zone"], 0) + 1
    return [k for k, _ in sorted(z.items(), key=lambda x: -x[1])]


def crowd_grid(samples, zone):
    """7x24 averages (Monday first) of players seen per 10 minutes; None where there's no data."""
    sums = [[0.0] * 24 for _ in range(7)]
    cnt = [[0] * 24 for _ in range(7)]
    for s in samples:
        if s.get("zone") != zone or s.get("n") is None:
            continue
        lt = time.localtime(s.get("t") or 0)
        sums[lt.tm_wday][lt.tm_hour] += s["n"]
        cnt[lt.tm_wday][lt.tm_hour] += 1
    return [[(sums[d][h] / cnt[d][h]) if cnt[d][h] else None for h in range(24)] for d in range(7)]


def utc_grid_to_local(grid, now=None):
    """Waymark online keeps weekday x hour in UTC; turn it into this PC's local time."""
    if not grid:
        return None
    now = now or _now()
    lt = time.localtime(now)
    monday = int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday - lt.tm_wday, 0, 0, 0, 0, 0, -1)))
    out = [[None] * 24 for _ in range(7)]
    for d in range(7):
        for h in range(24):
            g = time.gmtime(monday + d * 86400 + h * 3600)
            out[d][h] = grid[g.tm_wday][g.tm_hour]
    return out


def merge_grids(mine, everyone):
    """Your own counts where you have them; everyone's (from Waymark online) fills the gaps."""
    if not everyone:
        return mine
    return [[mine[d][h] if mine[d][h] is not None else everyone[d][h] for h in range(24)] for d in range(7)]


def crowd_word(n):
    if n is None:
        return "no data"
    return "packed" if n >= 30 else "busy" if n >= 15 else "lively" if n >= 5 else "quiet"


def crowd_forecast(grid, now=None, hours=24):
    """Next `hours` hours with the expected crowd, and the quietest and busiest of them."""
    now = now or _now()
    out = []
    for i in range(hours):
        t = now + i * 3600
        lt = time.localtime(t)
        v = grid[lt.tm_wday][lt.tm_hour]
        out.append({"at": t - (t % 3600), "n": v, "word": crowd_word(v)})
    known = [o for o in out if o["n"] is not None]
    quiet = min(known, key=lambda o: o["n"]) if known else None
    busy = max(known, key=lambda o: o["n"]) if known else None
    return {"hours": out, "quiet": quiet, "busy": busy}


# --------------------------------------------------------------------------
# Market
# --------------------------------------------------------------------------
AH_CUT, MIN_GAIN, FRESH = 0.95, 1.3, 3 * 86400


def parse_money(text):
    """'1g 50s', '15s', '2.5g', '150' (copper) -> copper"""
    t = (text or "").lower().replace(",", ".").strip()
    if not t:
        return None
    total, found = 0, False
    for num, unit in re.findall(r"(\d+(?:\.\d+)?)\s*([gsc]?)", t):
        mult = {"g": 10000, "s": 100, "c": 1, "": 10000 if "g" not in t and "s" not in t and "c" not in t and "." in num else 1}[unit]
        total += int(round(float(num) * mult))
        found = True
    return total if found and total > 0 else None


def money_text(copper):
    copper = int(copper or 0)
    g, s, c = copper // 10000, (copper // 100) % 100, copper % 100
    parts = [f"{g}g" if g else "", f"{s}s" if s else "", f"{c}c" if c or not (g or s) else ""]
    return " ".join(p for p in parts if p)


def aggregate_auctions(body):
    """Blizzard's auction list -> {itemId: {p: lowest per item, median: of the cheapest quarter, n: listings}}"""
    by = {}
    for a in (body or {}).get("auctions") or []:
        item = a.get("item") or {}
        iid = item.get("id")
        q = a.get("quantity") or 1
        unit = a.get("unit_price") or (a.get("buyout") / q if a.get("buyout") else None)
        if not iid or not unit:
            continue
        by.setdefault(int(iid), []).append((unit, q))
    out = {}
    for iid, lst in by.items():
        lst.sort()
        total = sum(q for _, q in lst)
        cheap, acc = [], 0
        for u, q in lst:
            cheap.append(u)
            acc += q
            if acc >= max(1, total // 4):
                break
        out[iid] = {"p": int(lst[0][0]), "median": int(statistics.median(cheap)), "n": len(lst)}
    return out


class Prices:
    """Blizzard's own auction data (Game Data API, with your Battle.net keys), once an hour.
    Forever's auction API isn't documented, so the paths tried are listed and Blizzard's
    answer is shown when none works; you can paste one that does."""
    EVERY = 3600

    def __init__(self, path=None):
        self.path = path or PRICES_PATH
        self.error = None

    def load(self):
        d = _load(self.path, {})
        d.setdefault("prices", {})
        return d

    def due(self):
        return _now() - (self.load().get("fetchedAt") or 0) > self.EVERY

    def candidates(self, region, custom=None):
        ns_ = f"dynamic-forever-{region}"
        out = [custom] if custom else []
        out += [f"/data/wow/auctions/commodities?namespace={ns_}",
                f"/data/wow/connected-realm/index?namespace={ns_}"]
        return out

    def refresh(self, bz, wanted_ids, faction=None, custom=None):
        """Fetches and keeps prices for wanted_ids (what you carry and watch). Returns True on success."""
        if not bz.configured():
            self.error = "Add your Battle.net keys first (Status > Change keys)."
            return False
        errors = []
        for path in self.candidates(bz.region, custom):
            try:
                body, _ = bz.get(path, fresh=True)
                houses = None
                if isinstance(body, dict) and body.get("connected_realms"):
                    href = (body["connected_realms"][0] or {}).get("href")
                    body, _ = bz.get(href.split("?")[0] + "/auctions/index?namespace=" + f"dynamic-forever-{bz.region}", fresh=True)
                if isinstance(body, dict) and isinstance(body.get("auctions"), list) and body["auctions"] and \
                        "item" not in body["auctions"][0] and body["auctions"][0].get("key"):
                    houses = body["auctions"]
                if houses:
                    want = {"Alliance": 2, "Horde": 6}.get(faction or "", 7)
                    h = next((x for x in houses if x.get("id") == want), houses[0])
                    body, _ = bz.get(h["key"]["href"], fresh=True)
                agg = aggregate_auctions(body)
                if not agg:
                    errors.append(f"{path}: no auctions in the answer")
                    continue
                now = _now()
                keep = {str(i): dict(agg[i], t=now) for i in wanted_ids if i in agg}
                d = self.load()
                old = d.get("prices") or {}
                for k, v in old.items():   # keep older prices for items not on the market right now
                    if k not in keep and now - (v.get("t") or 0) < 14 * 86400:
                        keep[k] = v
                d.update(fetchedAt=now, path=path, prices=keep, listed=len(agg))
                _save(self.path, d)
                self.error = None
                return True
            except Exception as e:   # BlizzardError and friends: show it, try the next path
                errors.append(f"{path}: {e}")
        self.error = "Blizzard's auction data didn't answer: " + " | ".join(errors[:3])
        return False


def price_of(iid, prices, seen):
    """Best known price for an item: Blizzard's data or your own search, whichever is newer."""
    a = (prices.get("prices") or {}).get(str(iid))
    b = (seen or {}).get(iid) or (seen or {}).get(str(iid))
    best = None
    if a:
        best = {"p": a.get("median") or a.get("p"), "t": a.get("t") or 0, "src": "Blizzard auction data"}
    if b and (not best or (b.get("t") or 0) > best["t"]):
        best = {"p": b.get("p"), "t": b.get("t") or 0, "src": "your search"}
    return best


def sell_list(social, prices, store, now=None, char=None):
    """Same rules as the add-on's sell list, for every character (or one)."""
    now = now or _now()
    m = social.get("market") or {}
    keep_names = {k.lower() for k in store.get("market", {}).get("keep", [])}
    out = []
    for key, c in (social.get("characters") or {}).items():
        if char and c.get("name") != char:
            continue
        for where, items in (("bags", c.get("items") or {}), ("bank", c.get("bank") or {})):
            for iid, count in items.items():
                name = (m.get("names") or {}).get(iid) or f"item {iid}"
                if (m.get("keep") or {}).get(iid) or name.lower() in keep_names or (where == "bags" and (c.get("bound") or {}).get(iid)):
                    continue
                pr = price_of(iid, prices, m.get("seen"))
                vendor = (m.get("vendor") or {}).get(iid) or 0
                ah = int(pr["p"] * AH_CUT) if pr and pr["p"] and now - pr["t"] < FRESH else None
                if ah and ah >= vendor * MIN_GAIN and ah * count >= 100:
                    out.append({"char": c.get("name"), "id": iid, "name": name, "count": count, "where": where,
                                "action": "ah", "each": ah, "total": ah * count})

    out.sort(key=lambda e: -e["total"])
    return out


def check_watches(store, prices, social, now=None):
    """Price alerts that are true right now: [{id, text, item, price}]"""
    now = now or _now()
    names = (social.get("market") or {}).get("names") or {}
    by_name = {v.lower(): k for k, v in names.items()}
    out = []
    for w in store.get("market", {}).get("watches", []):
        iid = w.get("itemId") or by_name.get((w.get("name") or "").lower())
        if not iid:
            continue
        pr = price_of(iid, prices, (social.get("market") or {}).get("seen"))
        if not pr or not pr.get("p") or now - pr["t"] > FRESH:
            continue
        hit = pr["p"] >= w["price"] if w["op"] == ">=" else pr["p"] <= w["price"]
        if hit:
            verb = "sells for" if w["op"] == ">=" else "is down to"
            limit = "over" if w["op"] == ">=" else "under"
            out.append({"id": w["id"], "item": w["name"], "price": pr["p"], "at": pr["t"],
                        "text": f"{w['name']} {verb} {money_text(pr['p'])} ({limit} your {money_text(w['price'])})."})
    return out


def market_inbox(social, prices, store):
    """What the add-on gets: prices for items you carry, alerts that are true, items to keep."""
    ids = set()
    for c in (social.get("characters") or {}).values():
        ids |= set((c.get("items") or {}).keys()) | set((c.get("bank") or {}).keys())
    p = {}
    for iid in ids:
        a = (prices.get("prices") or {}).get(str(iid))
        if a:
            p[int(iid)] = {"p": a.get("median") or a.get("p"), "t": a.get("t"), "src": "Blizzard auction data"}
    return {"prices": p, "alerts": [{"text": a["text"]} for a in check_watches(store, prices, social)],
            "keep": store.get("market", {}).get("keep", []), "fetchedAt": prices.get("fetchedAt")}


# --------------------------------------------------------------------------
# Crew
# --------------------------------------------------------------------------
def crew_view(social, store, me=None):
    """Members (PC list + in-game list), their levels from the save file, sessions with every vote."""
    members = list(dict.fromkeys([m for m in store["crew"]["members"]] + list((social.get("crew") or {}).get("members") or [])))
    status = (social.get("crew") or {}).get("status") or {}
    levels = []
    for c in (social.get("characters") or {}).values():
        if c.get("name") and (not me or c.get("name") == me):
            levels.append({"name": c["name"], "level": c.get("level"), "me": True})
    for m in members:
        s = status.get(m) or {}
        levels.append({"name": m, "level": s.get("level"), "pct": s.get("pct"), "t": s.get("t")})
    sessions = {s["id"]: dict(s, votes=dict(s.get("votes") or {})) for s in store["crew"]["sessions"]}
    for s in (social.get("crew") or {}).get("sessions") or []:
        sessions.setdefault(s.get("id"), dict(s, votes={}))
    for sid, votes in ((social.get("crew") or {}).get("votes") or {}).items():
        if sid in sessions:
            sessions[sid]["votes"].update(votes)
    return {"members": members, "levels": levels, "sessions": sorted(sessions.values(), key=lambda s: s.get("at") or 0)}


def crew_inbox(store):
    return {"members": store["crew"]["members"],
            "sessions": [s for s in store["crew"]["sessions"] if (s.get("at") or 0) > _now() - 3600]}


def gap_warning(levels, limit=12):
    """(gap, top, low) for the crew; gap > limit means dungeon kills give the lowest no XP with the top member."""
    known = [l for l in levels if l.get("level")]
    if len(known) < 2:
        return 0, None, None
    top = max(known, key=lambda l: l["level"])
    low = min(known, key=lambda l: l["level"])
    return top["level"] - low["level"], top, low


# --------------------------------------------------------------------------
# Ranked duels
# --------------------------------------------------------------------------
START, K = 1500, 24


def ratings(duels):
    """Your rating per duel rules (Elo from your own ranked duels) and W/L."""
    rating, opp, rec = {}, {}, {}
    for d in sorted(duels, key=lambda d: d.get("t") or 0):
        rs = d.get("ruleset") if d.get("ranked") else None
        key = rs or "unranked"
        r = rec.setdefault(key, {"w": 0, "l": 0})
        r["w" if d.get("won") else "l"] += 1
        if rs:
            mine = rating.get(rs, START)
            o = opp.setdefault(rs, {}).get(d.get("opp"), START)
            exp = 1 / (1 + 10 ** ((o - mine) / 400))
            sc = 1 if d.get("won") else 0
            rating[rs] = mine + K * (sc - exp)
            opp[rs][d.get("opp")] = o - K * (sc - exp)
    return {k: round(v) for k, v in rating.items()}, rec


def round_robin(players):
    """Everyone meets everyone once (a guild night)."""
    out = []
    for i in range(len(players)):
        for j in range(i + 1, len(players)):
            out.append({"a": players[i], "b": players[j], "winner": None})
    return out


def tournament_progress(t, own_duels, heard, me_names=()):
    """Fills match winners from your own duels and results your guild's Waymarks announced
    (same duel rules, during the night). Returns (matches, standings)."""
    start, end = (t.get("at") or 0) - 1800, (t.get("at") or 0) + 4 * 3600
    results = []
    for d in own_duels:
        if d.get("ranked") and d.get("ruleset") == t.get("ruleset") and start <= (d.get("t") or 0) <= end:
            me = d.get("char")
            results.append((me, d.get("opp")) if d.get("won") else (d.get("opp"), me))
    for h in heard:
        if h.get("ruleset") == t.get("ruleset") and start <= (h.get("t") or 0) <= end and (not h.get("tournament") or h.get("tournament") == t.get("id")):
            results.append((h.get("winner"), h.get("loser")))
    matches = [dict(m) for m in t.get("matches") or []]
    for m in matches:
        for w, l in results:
            if {w, l} == {m["a"], m["b"]}:
                m["winner"] = w
                break
    pts = {p: 0 for p in t.get("players") or []}
    for m in matches:
        if m.get("winner") in pts:
            pts[m["winner"]] += 1
    standings = sorted(pts.items(), key=lambda x: -x[1])
    return matches, standings


def duels_inbox(store, season=None, social=None):
    """Tournaments still to come or on now, with the winners known so far (the add-on shows your next match)."""
    ts = []
    duels = (social or {}).get("duels") or {}
    for t in store.get("tournaments", []):
        if (t.get("at") or 0) > _now() - 6 * 3600:
            matches, _ = tournament_progress(t, duels.get("list") or [], duels.get("heard") or [])
            ts.append({"id": t.get("id"), "name": t.get("name"), "at": t.get("at"), "ruleset": t.get("ruleset"),
                       "matches": matches})
    return {"tournaments": ts, "season": season}


def current_season(now=None):
    """Seasons are calendar quarters: 'Season of Frost 2026' etc. Waymark online uses the same."""
    now = now or _now()
    lt = time.localtime(now)
    q = (lt.tm_mon - 1) // 3
    names = ["Frost", "Bloom", "Sun", "Harvest"]
    start = int(time.mktime((lt.tm_year, q * 3 + 1, 1, 0, 0, 0, 0, 0, -1)))
    end = int(time.mktime((lt.tm_year + (q == 3), (q * 3 + 3) % 12 + 1, 1, 0, 0, 0, 0, 0, -1)))
    return {"id": f"{lt.tm_year}-q{q + 1}", "name": f"Season of {names[q]} {lt.tm_year}", "from": start, "to": end}


# --------------------------------------------------------------------------
# Inbox and alerts
# --------------------------------------------------------------------------
def inbox_extra(social, store, prices):
    return {"crew": crew_inbox(store), "market": market_inbox(social, prices, store),
            "duels": duels_inbox(store, current_season(), social)}


def alerts(social, store, prices, now=None):
    """Away alerts for the phone and Windows: crew sessions (15 min before) and price alerts."""
    now = now or _now()
    out = []
    for s in crew_view(social, store)["sessions"]:
        at = (s.get("at") or 0) - 900
        if at > now:
            yes = sum(1 for v in (s.get("votes") or {}).values() if v == "yes")
            out.append({"id": hashlib.sha1(f"crew|{s.get('id')}|{at}".encode()).hexdigest()[:12], "at": int(at),
                        "title": f"Crew: {s.get('title')} in 15 minutes",
                        "text": f"{s.get('title')} at {time.strftime('%H:%M', time.localtime(s['at']))}, {yes} said yes."})
    for a in check_watches(store, prices, social, now):
        at = max(now + 60, (a.get("at") or now) + 120)
        out.append({"id": hashlib.sha1(f"price|{a['id']}|{a.get('at')}".encode()).hexdigest()[:12], "at": int(at),
                    "title": "Price alert: " + a["item"], "text": a["text"]})
    for t in store.get("tournaments", []):
        at = (t.get("at") or 0) - 900
        if at > now:
            out.append({"id": hashlib.sha1(f"tour|{t['id']}".encode()).hexdigest()[:12], "at": int(at),
                        "title": f"{t.get('name')} in 15 minutes", "text": f"Duel night, {t.get('ruleset')} rules."})
    return out
