#!/usr/bin/env python3
"""
Waymark towards Forever: the PC side of the add-on features (0.6.0).

  - Phone plan: quests, shopping list, map pins and notes, kept in ~/.waymark/plan.json
  - Verses of Azeroth: your own poems, kept in ~/.waymark/verses.json
  - Hotfixes: reads Blizzard's "WoW: Forever Hotfixes" article and tags each line
    with the classes, professions and zones it mentions
  - Inbox.lua: writes all of the above into the add-on's folder. WoW add-ons can't
    go online, so this file is how data gets into the game (read at login or /reload)
  - Away alerts: times the phone can warn about, predicted from the last save
  - Trade record: keeps every trade, letter and sale from the add-on in
    ~/.waymark/ledger.jsonl (the add-on keeps only its last 1500) and exports it

Standard library only. Free and open source (MIT).
"""
import csv
import hashlib
import html
import html.parser
import io
import json
import os
import re
import secrets
import threading
import time
import urllib.request

HOME = os.path.join(os.path.expanduser("~"), ".waymark")
PLAN_PATH = os.path.join(HOME, "plan.json")
VERSES_PATH = os.path.join(HOME, "verses.json")
HOTFIX_PATH = os.path.join(HOME, "hotfixes.json")
LEDGER_PATH = os.path.join(HOME, "ledger.jsonl")
ADDON = "WaymarkTowardsForever"

# Blizzard's running hotfix article for World of Warcraft: Forever (newest date first).
HOTFIX_ARTICLE = "https://news.blizzard.com/{locale}/article/24315281/"
HOTFIX_LOCALE = {"eu": "en-gb", "us": "en-us"}
HOTFIX_EVERY = 3 * 3600
HOTFIX_KEEP_DAYS = 21

CLASSES = {"Druid": "DRUID", "Hunter": "HUNTER", "Mage": "MAGE", "Paladin": "PALADIN", "Priest": "PRIEST",
           "Rogue": "ROGUE", "Shaman": "SHAMAN", "Warlock": "WARLOCK", "Warrior": "WARRIOR"}
PROFESSIONS = ["Alchemy", "Blacksmithing", "Enchanting", "Engineering", "Herbalism", "Leatherworking", "Mining",
               "Skinning", "Tailoring", "Cooking", "First Aid", "Fishing"]

# Zone -> uiMapID (Classic-era maps, which Forever keeps). Used for map pins.
ZONES = {
    "Alterac Mountains": 1416, "Arathi Highlands": 1417, "Ashenvale": 1440, "Azshara": 1447, "Badlands": 1418,
    "Blasted Lands": 1419, "Burning Steppes": 1428, "Darkshore": 1439, "Darnassus": 1457, "Deadwind Pass": 1430,
    "Desolace": 1443, "Dun Morogh": 1426, "Durotar": 1411, "Duskwood": 1431, "Dustwallow Marsh": 1445,
    "Eastern Plaguelands": 1423, "Elwynn Forest": 1429, "Felwood": 1448, "Feralas": 1444,
    "Hillsbrad Foothills": 1424, "Ironforge": 1455, "Loch Modan": 1432, "Moonglade": 1450, "Mulgore": 1412,
    "Orgrimmar": 1454, "Redridge Mountains": 1433, "Searing Gorge": 1427, "Silithus": 1451,
    "Silverpine Forest": 1421, "Stonetalon Mountains": 1442, "Stormwind City": 1453,
    "Stranglethorn Vale": 1434, "Swamp of Sorrows": 1435, "Tanaris": 1446, "Teldrassil": 1438,
    "The Barrens": 1413, "The Hinterlands": 1425, "Thousand Needles": 1441, "Thunder Bluff": 1456,
    "Tirisfal Glades": 1420, "Undercity": 1458, "Un'Goro Crater": 1449, "Western Plaguelands": 1422,
    "Westfall": 1436, "Wetlands": 1437, "Winterspring": 1452,
}
DUNGEONS = ["Hall of Thanes", "Ragefire Chasm", "Ruins of Lordaeron", "Wailing Caverns", "The Deadmines", "Deadmines",
            "Shadowfang Keep", "Blackfathom Deeps", "The Stockade", "Stockade", "Excavation Site", "City of Dalaran",
            "Gnomeregan", "Razorfen Kraul", "Scarlet Monastery", "The Drowned City", "Razorfen Downs",
            "Krol'dok Stronghold", "Uldaman", "Zul'Farrak", "Maraudon", "Alcaz Prison", "Sunken Temple",
            "Blackrock Depths", "Dire Maul", "Lower Blackrock Spire", "Blackmaw Hold", "Scholomance", "Stratholme",
            "Shaper's Terrace", "Upper Blackrock Spire", "Onyxia's Lair", "Barrow Deeps", "Hyjal Summit"]


def _now():
    return int(time.time())


def new_id(prefix):
    return prefix + secrets.token_hex(4)


def _load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, ensure_ascii=False)
    os.replace(tmp, path)


def first_name(name):
    if not name:
        return ""
    return re.split(r"[\s\-]", str(name).strip())[0].lower()


# --------------------------------------------------------------------------
# Phone plan
# --------------------------------------------------------------------------
SECTIONS = ("quests", "shopping", "pins", "notes")
LIMITS = {"quests": 25, "shopping": 40, "pins": 20, "notes": 20}


class PlanError(ValueError):
    pass


def _clean_text(v, n):
    v = re.sub(r"[\x00-\x1f|]", " ", str(v or "")).strip()   # | starts WoW colour/link codes
    return v[:n]


def clean_entry(section, e):
    """Checks one entry from a form or the phone; returns a safe copy or raises PlanError."""
    if section not in SECTIONS or not isinstance(e, dict):
        raise PlanError("Unknown list.")
    out = {"id": e.get("id") if re.fullmatch(r"[a-z]{1,2}[0-9a-f]{6,16}", str(e.get("id") or "")) else new_id(section[0])}
    if section == "quests":
        out["title"] = _clean_text(e.get("title"), 80)
        qid = str(e.get("questID") or "").strip()
        if qid.isdigit():
            out["questID"] = int(qid)
        out["note"] = _clean_text(e.get("note"), 120) or None
        if not out["title"]:
            raise PlanError("Give the quest a name.")
    elif section == "shopping":
        out["name"] = _clean_text(e.get("name"), 60)
        try:
            out["count"] = max(1, min(1000, int(e.get("count") or 1)))
        except (TypeError, ValueError):
            raise PlanError("How many? Type a number.")
        if not out["name"]:
            raise PlanError("Type the item's name exactly as in game, e.g. Linen Cloth.")
    elif section == "pins":
        out["label"] = _clean_text(e.get("label"), 60) or "Meet here"
        zone = _clean_text(e.get("zone"), 40)
        map_id = e.get("mapID") or ZONES.get(zone)
        try:
            x, y = float(e.get("x")), float(e.get("y"))
        except (TypeError, ValueError):
            raise PlanError("Type the map position like 45.2, 61.3 (as coordinate add-ons show it).")
        if x > 1 or y > 1:   # typed as percent
            x, y = x / 100, y / 100
        if not (0 <= x <= 1 and 0 <= y <= 1):
            raise PlanError("Map position must be between 0 and 100.")
        if not map_id:
            raise PlanError("Pick the zone.")
        out.update(zone=zone or None, mapID=int(map_id), x=round(x, 4), y=round(y, 4))
        at = e.get("at")
        if at:
            out["at"] = int(at)
    elif section == "notes":
        out["text"] = _clean_text(e.get("text"), 200)
        if not out["text"]:
            raise PlanError("The note is empty.")
    return {k: v for k, v in out.items() if v is not None}


class Plan:
    def __init__(self, path=PLAN_PATH):
        self.path = path
        self.lock = threading.Lock()

    def load(self):
        d = _load(self.path, {})
        d.setdefault("chars", {})
        return d

    def _store(self, d):
        d["updatedAt"] = _now()
        _save(self.path, d)

    def for_char(self, who):
        d = self.load()
        c = d["chars"].get(who) or {}
        return {s: list(c.get(s) or []) for s in SECTIONS}

    def add(self, who, section, entry):
        who = "*" if who == "*" else first_name(who)
        if not who:
            raise PlanError("Choose a character.")
        e = clean_entry(section, entry)
        with self.lock:
            d = self.load()
            c = d["chars"].setdefault(who, {})
            lst = c.setdefault(section, [])
            if any(x.get("id") == e["id"] for x in lst):
                return e   # already there (the phone sent it twice)
            if len(lst) >= LIMITS[section]:
                raise PlanError(f"That list is full ({LIMITS[section]}). Remove something first.")
            lst.append(e)
            self._store(d)
        return e

    def remove(self, who, section, entry_id):
        with self.lock:
            d = self.load()
            c = d["chars"].get("*" if who == "*" else first_name(who)) or {}
            before = len(c.get(section) or [])
            c[section] = [x for x in (c.get(section) or []) if x.get("id") != entry_id]
            if len(c[section]) != before:
                self._store(d)

    def clear_done(self, done):
        with self.lock:
            d = self.load()
            for c in d["chars"].values():
                for s in SECTIONS:
                    c[s] = [x for x in (c.get(s) or []) if x.get("id") not in done]
            self._store(d)

    def merge(self, ops):
        """Changes made on the phone while away (Android app), applied in order.
        ops: [{"op": "add"|"remove", "char": "andrei", "section": "notes", "item": {...} | "id": "..."}]"""
        applied, errors = 0, []
        for op in ops[:200] if isinstance(ops, list) else []:
            try:
                if op.get("op") == "add":
                    self.add(op.get("char"), op.get("section"), op.get("item") or {})
                elif op.get("op") == "remove":
                    self.remove(op.get("char"), op.get("section"), op.get("id"))
                else:
                    continue
                applied += 1
            except PlanError as e:
                errors.append(str(e))
        return applied, errors


# --------------------------------------------------------------------------
# Verses of Azeroth (your own poems)
# --------------------------------------------------------------------------
KINDS = ("place", "campfire", "riddle")


class Verses:
    def __init__(self, path=VERSES_PATH):
        self.path = path
        self.lock = threading.Lock()

    def load(self):
        d = _load(self.path, {})
        d.setdefault("list", [])
        d.setdefault("author", "")
        d.setdefault("replaceSamples", False)
        d.setdefault("credit", "")       # shown only in the app's poetry book, never in game
        d.setdefault("creditUrl", "")
        return d

    def save_settings(self, author=None, replace_samples=None, credit=None, credit_url=None):
        with self.lock:
            d = self.load()
            if author is not None:
                d["author"] = _clean_text(author, 40)
            if replace_samples is not None:
                d["replaceSamples"] = bool(replace_samples)
            if credit is not None:
                d["credit"] = _clean_text(credit, 80)
            if credit_url is not None:
                u = str(credit_url).strip()
                d["creditUrl"] = u if re.match(r"^https://[\w.-]+(/[^\s<>\"']*)?$", u) else ""
            _save(self.path, d)
            return d

    def add(self, v):
        kind = v.get("kind")
        if kind not in KINDS:
            raise PlanError("Choose when the verse opens.")
        text = str(v.get("text") or "").replace("\r\n", "\n").strip()
        text = "\n".join(_clean_text(line, 120) for line in text.split("\n"))[:1200]
        e = {"id": "v" + secrets.token_hex(5), "kind": kind, "title": _clean_text(v.get("title"), 60), "text": text}
        if not e["text"]:
            raise PlanError("Write the verse first.")
        if kind in ("place", "riddle"):
            e["zone"] = _clean_text(v.get("zone"), 40)
            if not e["zone"]:
                raise PlanError("Which zone? Type it exactly as the game shows it, e.g. Westfall.")
        if kind == "place" and _clean_text(v.get("subzone"), 40):
            e["subzone"] = _clean_text(v.get("subzone"), 40)
        if kind == "riddle":
            try:
                x, y = float(v.get("x")), float(v.get("y"))
            except (TypeError, ValueError):
                raise PlanError("Where is the hidden spot? Type its map position like 30.6, 86.0.")
            if x > 1 or y > 1:
                x, y = x / 100, y / 100
            map_id = v.get("mapID") or ZONES.get(e["zone"])
            if not map_id:
                raise PlanError("Unknown zone for a riddle. Use \"where I logged out\" or a zone from the list.")
            e.update(mapID=int(map_id), x=round(x, 4), y=round(y, 4),
                     radius=max(0.005, min(0.1, float(v.get("radius") or 2) / 100)),
                     reveal=_clean_text(str(v.get("reveal") or "").replace("\n", " / "), 300) or None)
        with self.lock:
            d = self.load()
            if len(d["list"]) >= 300:
                raise PlanError("That's 300 verses: remove one first.")
            d["list"].append({k: val for k, val in e.items() if val is not None})
            _save(self.path, d)
        return e

    def remove(self, vid):
        with self.lock:
            d = self.load()
            d["list"] = [v for v in d["list"] if v.get("id") != vid]
            _save(self.path, d)


# The addon's samples, so the poetry book can show them too (kept in step with VersesData.lua).
def sample_verses(addon_dir):
    """Reads the sample verses from VersesData.lua in the add-on folder, so the
    poetry book can show them too."""
    path = os.path.join(addon_dir or "", "VersesData.lua")
    try:
        with open(path, encoding="utf-8") as f:
            src = f.read()
    except OSError:
        return []

    def unq(s):
        return s.replace('\\"', '"').replace("\\n", "\n").replace("\\\\", "\\")

    out = []
    for chunk in re.split(r"\{\s*id\s*=\s*", src)[1:]:
        m = re.match(r'"([^"]+)"', chunk)
        if not m:
            continue
        e = {"id": m.group(1), "sample": True}
        for name in ("kind", "zone", "subzone", "title", "text", "reveal"):
            f = re.search(r"\b" + name + r'\s*=\s*"((?:[^"\\]|\\.)*)"', chunk)
            if f:
                e[name] = unq(f.group(1))
        out.append(e)
    return out


# --------------------------------------------------------------------------
# Hotfixes (Blizzard's hotfix notes)
# --------------------------------------------------------------------------
DATE_RE = re.compile(r"^(January|February|March|April|May|June|July|August|September|October|November|December)"
                     r"\s+\d{1,2},\s+\d{4}$")


class _HotfixParser(html.parser.HTMLParser):
    """Turns the article into lines: (date, category, parent bullets, text).
    Blizzard's hotfix posts: a dated heading, then category headings (Classes,
    Dungeons, ...), then bullet lists that can be nested (Hunter > the change)."""
    BLOCK = {"p", "h1", "h2", "h3", "h4", "h5", "h6", "div", "strong", "b", "br"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.date = None
        self.category = None
        self.stack = []      # open <li>: {"text": [...], "kids": bool}
        self.outside = []
        self.items = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "nav", "header", "footer"):
            self.skip += 1
        elif tag == "li":
            if self.stack:
                self.stack[-1]["kids"] = True
            self.stack.append({"text": [], "kids": False})
        elif tag in self.BLOCK and not self.stack:
            self._flush_outside()

    def handle_endtag(self, tag):
        if tag in ("script", "style", "nav", "header", "footer"):
            self.skip = max(0, self.skip - 1)
        elif tag == "li" and self.stack:
            node = self.stack.pop()
            text = " ".join("".join(node["text"]).split())
            if text and not node["kids"] and self.date:
                parents = [" ".join("".join(p["text"]).split()) for p in self.stack]
                self.items.append({"date": self.date, "category": self.category, "parents": parents, "text": text})
        elif tag in self.BLOCK and not self.stack:
            self._flush_outside()

    def handle_data(self, data):
        if self.skip:
            return
        if self.stack:
            self.stack[-1]["text"].append(data)
        else:
            self.outside.append(data)

    def _flush_outside(self):
        text = " ".join("".join(self.outside).split())
        self.outside = []
        if not text:
            return
        if DATE_RE.match(text):
            self.date, self.category = text, None
        elif self.date and 2 <= len(text) <= 60 and not text.endswith(".") and not text.endswith(":"):
            self.category = text


def _mentions(text, word):
    return re.search(r"(?<![A-Za-z])" + re.escape(word) + r"(?:'s|s)?(?![A-Za-z])", text, re.I) is not None


def tag_hotfix(item):
    """Adds the classes, professions and zones a hotfix line is about."""
    hay = " ".join(item.get("parents") or []) + " " + item["text"]
    item["classes"] = sorted({f for n, f in CLASSES.items() if _mentions(hay, n)})
    item["professions"] = sorted({p for p in PROFESSIONS if _mentions(hay, p)})
    zones = {z for z in ZONES if _mentions(hay, z)}
    zones |= {d for d in DUNGEONS if _mentions(hay, d)}
    item["zones"] = sorted(zones)
    head = item.get("parents")[-1] if item.get("parents") else None
    item["text"] = (head + ": " + item["text"]) if head and len(head) < 40 and head.lower() not in item["text"].lower() else item["text"]
    item["id"] = hashlib.sha1((item["date"] + "|" + item["text"]).encode("utf-8")).hexdigest()[:12]
    return item


def parse_hotfixes(page_html):
    p = _HotfixParser()
    p.feed(page_html)
    p.close()
    return [tag_hotfix(i) for i in p.items]


def _days_old(date_text, now=None):
    try:
        t = time.mktime(time.strptime(date_text, "%B %d, %Y"))
    except (ValueError, TypeError):
        return 999
    return ((now or time.time()) - t) / 86400


def fetch_hotfixes(region="eu", url=None, fetch=None):
    """Downloads Blizzard's hotfix article; returns the tagged lines from the last 3 weeks."""
    url = url or HOTFIX_ARTICLE.format(locale=HOTFIX_LOCALE.get(region, "en-us"))
    if fetch:
        body = fetch(url)
    else:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) WaymarkLocal",
                                                   "Accept-Language": "en"})
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read(3_000_000).decode("utf-8", "replace")
    items = [i for i in parse_hotfixes(body) if _days_old(i["date"]) <= HOTFIX_KEEP_DAYS]
    return {"url": url, "fetchedAt": _now(), "items": items[:150]}


class Hotfixes:
    def __init__(self, path=HOTFIX_PATH):
        self.path = path
        self.error = None

    def load(self):
        return _load(self.path, {"items": []})

    def refresh(self, region="eu", url=None, fetch=None):
        try:
            data = fetch_hotfixes(region, url, fetch)
            if not data["items"] and self.load().get("items"):
                self.error = "The hotfix page had no dated hotfixes from the last 3 weeks (layout changed?). Kept the last list."
                return False
            _save(self.path, data)
            self.error = None
            return True
        except Exception as e:  # network, HTTP, parsing: keep the old list
            self.error = f"Couldn't read Blizzard's hotfix page: {e}"
            return False

    def due(self):
        return _now() - (self.load().get("fetchedAt") or 0) > HOTFIX_EVERY


# --------------------------------------------------------------------------
# Inbox.lua: everything the game should know at the next login
# --------------------------------------------------------------------------
LUA_KEYWORDS = {"and", "break", "do", "else", "elseif", "end", "false", "for", "function", "if", "in", "local",
                "nil", "not", "or", "repeat", "return", "then", "true", "until", "while"}


def lua_str(s):
    out = []
    for ch in str(s):
        o = ord(ch)
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ch == "\n":
            out.append("\\n")
        elif o < 32 or o == 127:
            out.append("\\%03d" % o)
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def to_lua(v, ind=0):
    pad = "  " * (ind + 1)
    if v is None:
        return "nil"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(int(v)) if isinstance(v, int) or float(v).is_integer() and abs(v) > 1 else repr(float(v))
    if isinstance(v, str):
        return lua_str(v)
    if isinstance(v, (list, tuple)):
        if not v:
            return "{}"
        return "{\n" + "".join(pad + to_lua(x, ind + 1) + ",\n" for x in v) + "  " * ind + "}"
    if isinstance(v, dict):
        if not v:
            return "{}"
        parts = []
        for k, x in v.items():
            if x is None:
                continue
            if isinstance(k, int) and not isinstance(k, bool):   # item ids stay numbers in Lua
                parts.append(pad + "[" + str(k) + "] = " + to_lua(x, ind + 1) + ",\n")
                continue
            k = str(k)
            key = k if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k) and k not in LUA_KEYWORDS else "[" + lua_str(k) + "]"
            parts.append(pad + key + " = " + to_lua(x, ind + 1) + ",\n")
        return "{\n" + "".join(parts) + "  " * ind + "}"
    return lua_str(v)


def build_inbox(plan, verses, hotfixes, backup=None, app_version="", region="eu", extra=None):
    p = plan.load()
    vd = verses.load()
    hf = hotfixes.load()
    inbox = {
        "version": 1, "writtenAt": _now(), "appVersion": app_version, "region": region,
        "author": vd.get("author") or None,
        "plan": {"updatedAt": p.get("updatedAt"), "chars": p.get("chars") or {}},
        "hotfixes": [{k: h.get(k) for k in ("id", "date", "category", "text", "classes", "professions", "zones")}
                     for h in (hf.get("items") or [])[:80]],
        "verses": {"author": vd.get("author") or None, "replaceSamples": bool(vd.get("replaceSamples")),
                   "list": vd.get("list") or []},
        "backup": backup or None,
    }
    for k, v in (extra or {}).items():   # 0.7: crew, market, duels (waymark_social.inbox_extra)
        inbox.setdefault(k, v)
    return ("-- Waymark towards Forever: written by the Waymark PC app. Don't edit: it's rewritten.\n"
            "-- Holds your phone plan, hotfixes for your characters and your own verses.\n"
            "WaymarkInbox = " + to_lua(inbox) + "\n")


def write_inbox(addon_dir, text):
    """Writes Inbox.lua into the installed add-on folder. Returns the path, or None
    when the add-on isn't installed there."""
    if not addon_dir or not os.path.isfile(os.path.join(addon_dir, ADDON + ".toc")):
        return None
    path = os.path.join(addon_dir, "Inbox.lua")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)
    return path


# --------------------------------------------------------------------------
# Away alerts (predicted from the last save)
# --------------------------------------------------------------------------
def build_alerts(payload, plan=None, now=None, horizon_days=14):
    """[{id, at, title, text}] for the phone to schedule. Only future times."""
    now = now or _now()
    end = now + horizon_days * 86400
    out = []

    def add(key, at, title, text):
        if at and now < at <= end:
            out.append({"id": hashlib.sha1(key.encode()).hexdigest()[:12], "at": int(at), "title": title, "text": text})

    chars = payload.get("characters") or []
    for c in chars:
        n = c.get("name") or "?"
        full = c.get("restedFullAt")
        if full:
            add(f"rested|{c.get('key')}|{full}", full, f"{n}: rested XP is full",
                f"{n} has 1.5 levels of rested XP banked. Resting longer adds nothing.")
        for a in c.get("auctions") or []:
            exp = a.get("expiresAt")
            if exp:
                add(f"ah1h|{c.get('key')}|{a.get('item')}|{exp}", exp - 3600, "Auction ends in 1 hour",
                    f"{a.get('item')} x{a.get('count') or 1} ({n}) ends at {time.strftime('%H:%M', time.localtime(exp))}.")
        seen_locks = set()
        for lk in c.get("lockouts") or []:
            r = lk.get("resetAt")
            if r and lk.get("name") not in seen_locks:
                seen_locks.add(lk.get("name"))
                add(f"lock|{c.get('key')}|{lk.get('name')}|{r}", r - 86400, f"{lk.get('name')} resets tomorrow",
                    f"{n} is saved to {lk.get('name')}. It resets {time.strftime('%a %H:%M', time.localtime(r))}.")
    for m in payload.get("mail") or []:
        at = m.get("arrivesAt")
        if not at or m.get("collected"):
            continue
        if m.get("kind") == "ahsale":
            add(f"mail|{m.get('id')}", at, "Auction gold is in your mailbox",
                f"Gold for {m.get('item')} should be in {m.get('to')}'s mailbox now.")
        else:
            add(f"mail|{m.get('id')}", at, "Your letter has arrived",
                f"Letter from {m.get('fromName')} to {m.get('to')} has arrived.")
    if plan is not None:
        for who, c in (plan.load().get("chars") or {}).items():
            for p in c.get("pins") or []:
                if p.get("at"):
                    where = f"{p.get('zone') or 'map'} {round((p.get('x') or 0) * 100)}, {round((p.get('y') or 0) * 100)}"
                    add(f"pin|{p.get('id')}|{p['at']}", p["at"] - 600, "In 10 minutes: " + str(p.get("label")),
                        f"{p.get('label')} at {time.strftime('%H:%M', time.localtime(p['at']))} ({where}).")
    out.sort(key=lambda a: a["at"])
    return out[:60]


# --------------------------------------------------------------------------
# Trade record (ledger)
# --------------------------------------------------------------------------
KIND_LABEL = {"trade": "Trade", "mail_sent": "Letter sent", "mail_money": "Gold taken from mail",
              "mail_item": "Item taken from mail", "mail_taken": "Letter taken", "cod_paid": "COD paid",
              "ah_gold": "Auction gold taken", "ah_sold": "Auction sold"}


def archive_ledger(entries, path=LEDGER_PATH):
    """Adds entries the archive doesn't have yet (by id). Returns everything, oldest first."""
    have = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                try:
                    e = json.loads(line)
                    have[e.get("id")] = e
                except ValueError:
                    pass
    except OSError:
        pass
    new = [e for e in entries if e.get("id") and e.get("id") not in have]
    if new:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            for e in new:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
                have[e["id"]] = e
    return sorted(have.values(), key=lambda e: (e.get("t") or 0, str(e.get("id"))))


def _side(s):
    if not isinstance(s, dict):
        return 0, ""
    items = "; ".join(f"{(i.get('count') or 1)}x {i.get('name')}" for i in (s.get("items") or []) if isinstance(i, dict))
    return int(s.get("money") or 0), items


def ledger_csv(entries):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Date (UTC)", "Character", "What", "With", "Gave gold (copper)", "Gave items", "Got gold (copper)",
                "Got items", "Subject or item", "Zone", "Record id"])
    for e in entries:
        gm, gi = _side(e.get("gave"))
        rm, ri = _side(e.get("got"))
        w.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime(e.get("t") or 0)), e.get("char") or "",
                    KIND_LABEL.get(e.get("kind"), e.get("kind")), e.get("partner") or "", gm, gi, rm, ri,
                    e.get("subject") or e.get("item") or "", e.get("zone") or "", e.get("id") or ""])
    return buf.getvalue()


def esc(v):
    return html.escape("" if v is None else str(v), quote=True)
