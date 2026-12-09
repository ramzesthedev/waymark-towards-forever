#!/usr/bin/env python3
"""
Waymark towards Forever - PC uploader (prototype, MIT licence)

Watches ONE file, the Waymark addon's SavedVariables:
    <WoW>/_forever_/WTF/Account/<ACCOUNT>/SavedVariables/WaymarkTowardsForever.lua
When the game saves it (logout, /reload or "/waymark sync"), the uploader
reads it and sends your character data to the Waymark towards Forever app.

It reads no other file, never touches the game process and never sends
anything into the game. Python 3.8+ standard library only.

Usage:
    python waymark_uploader.py --once --dry-run          # print what would be sent
    python waymark_uploader.py --api https://api.example  # watch and upload
    python waymark_uploader.py --file path/to/WaymarkTowardsForever.lua --once --dry-run
"""
import argparse
import glob
import json
import os
import platform
import sys
import time
import urllib.error
import urllib.request

ADDON_FILE = "WaymarkTowardsForever.lua"
CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".waymark", "config.json")
UPLOADER_VERSION = "0.3.0"


# --------------------------------------------------------------------------
# SavedVariables parser (the small subset of Lua that WoW writes)
# --------------------------------------------------------------------------
class LuaParseError(ValueError):
    pass


class _Parser:
    def __init__(self, text):
        self.s = text
        self.i = 0

    def error(self, msg):
        line = self.s.count("\n", 0, self.i) + 1
        raise LuaParseError(f"{msg} at line {line}")

    def skip(self):
        s, n = self.s, len(self.s)
        while self.i < n:
            c = s[self.i]
            if c in " \t\r\n,;":
                self.i += 1
            elif s.startswith("--", self.i):
                if s.startswith("--[[", self.i):
                    end = s.find("]]", self.i)
                    self.i = n if end < 0 else end + 2
                else:
                    end = s.find("\n", self.i)
                    self.i = n if end < 0 else end + 1
            else:
                break

    def peek(self):
        self.skip()
        return self.s[self.i] if self.i < len(self.s) else ""

    def ident(self):
        self.skip()
        start = self.i
        while self.i < len(self.s) and (self.s[self.i].isalnum() or self.s[self.i] == "_"):
            self.i += 1
        if start == self.i:
            self.error("expected a name")
        return self.s[start:self.i]

    def string(self):
        q = self.s[self.i]
        self.i += 1
        out = []
        esc = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v",
               "\\": "\\", '"': '"', "'": "'", "\n": "\n"}
        while True:
            if self.i >= len(self.s):
                self.error("unfinished string")
            c = self.s[self.i]
            if c == q:
                self.i += 1
                return "".join(out)
            if c == "\\":
                self.i += 1
                d = self.s[self.i]
                if d.isdigit():
                    j = self.i
                    while j < len(self.s) and j < self.i + 3 and self.s[j].isdigit():
                        j += 1
                    out.append(chr(int(self.s[self.i:j])))
                    self.i = j
                    continue
                out.append(esc.get(d, d))
                self.i += 1
                continue
            out.append(c)
            self.i += 1

    def number(self):
        start = self.i
        while self.i < len(self.s) and self.s[self.i] in "+-0123456789.eExXabcdefABCDEF":
            self.i += 1
        tok = self.s[start:self.i]
        try:
            if tok.lower().startswith(("0x", "-0x")):
                return int(tok, 16)
            f = float(tok)
            return int(f) if f.is_integer() and "." not in tok and "e" not in tok.lower() else f
        except ValueError:
            self.error(f"bad number {tok!r}")

    def value(self):
        c = self.peek()
        if c == "{":
            return self.table()
        if c in "\"'":
            return self.string()
        if c == "-" or c.isdigit():
            return self.number()
        word = self.ident()
        if word == "true":
            return True
        if word == "false":
            return False
        if word == "nil":
            return None
        self.error(f"unexpected {word!r}")

    def table(self):
        self.i += 1  # {
        named, array = {}, []
        while True:
            c = self.peek()
            if c == "}":
                self.i += 1
                break
            if c == "[":
                self.i += 1
                key = self.value()
                if self.peek() != "]":
                    self.error("expected ]")
                self.i += 1
                if self.peek() != "=":
                    self.error("expected =")
                self.i += 1
                named[key] = self.value()
            else:
                save = self.i
                if c.isalpha() or c == "_":
                    word = self.ident()
                    if self.peek() == "=":
                        self.i += 1
                        named[word] = self.value()
                        continue
                    self.i = save
                array.append(self.value())
        if array and not named:
            return array
        for n, v in enumerate(array, 1):
            named[n] = v
        return named

    def chunk(self):
        result = {}
        while self.peek():
            name = self.ident()
            if self.peek() != "=":
                self.error("expected =")
            self.i += 1
            result[name] = self.value()
        return result


def parse_saved_variables(text):
    return _Parser(text).chunk()


def as_list(v):
    """WoW writes arrays as tables; numbered keys may come back as a dict."""
    if isinstance(v, list):
        return v
    if isinstance(v, dict):
        return [v[k] for k in sorted(k for k in v if isinstance(k, int))]
    return []


# --------------------------------------------------------------------------
# Payload
# --------------------------------------------------------------------------
def chain_entry(e):
    """One Quest chains entry from the add-on, with only the fields the phone shows."""
    keep = ("id", "title", "status", "why", "step", "total", "done", "chain", "start", "planned", "level", "min")
    out = {k: e.get(k) for k in keep if e.get(k) is not None}
    for k in ("next", "needs"):
        if isinstance(e.get(k), dict):
            out[k] = {kk: e[k].get(kk) for kk in ("id", "title", "status", "start", "min") if e[k].get(kk) is not None}
    party = [p for p in as_list(e.get("party")) if isinstance(p, dict)]
    if party:
        out["party"] = [{k: p.get(k) for k in ("name", "step", "total", "quest", "status")} for p in party[:4]]
    return out


def build_payload(sv, source_mtime):
    db = sv.get("WaymarkDB") or {}
    saved_at = db.get("lastSaveAt") or int(source_mtime)
    characters = []
    for key, c in (db.get("characters") or {}).items():
        quests = []
        for q in as_list(c.get("quests")):
            last = q.get("lastProgressAt")
            stuck = None
            if last and not q.get("complete"):
                stuck = max(0, round((saved_at - last) / 60))
            quests.append({
                "id": q.get("id"), "title": q.get("title"), "level": q.get("level"),
                "complete": bool(q.get("complete")),
                "objectives": as_list(q.get("objectives")),
                "acceptedAt": q.get("acceptedAt"), "lastProgressAt": last,
                "minutesWithoutProgress": stuck,
            })
        characters.append({
            "key": key,
            "name": c.get("name"), "level": c.get("level"),
            "class": c.get("classFile"), "className": c.get("className"),
            "race": c.get("raceFile"), "raceName": c.get("race"),
            "faction": c.get("faction"), "guild": c.get("guild"),
            "xp": c.get("xp"), "xpMax": c.get("xpMax"), "rested": c.get("rested"),
            "moneyCopper": c.get("money"), "freeBagSlots": c.get("freeBagSlots"),
            "professions": as_list(c.get("professions")),
            "gear": as_list(c.get("gear")),
            "durabilityPct": c.get("durabilityPct"), "durabilityLowest": c.get("durabilityLowest"),
            "hearth": c.get("hearth"), "pet": c.get("pet"),
            "location": {"zone": c.get("zone"), "subzone": c.get("subzone"), "mapID": c.get("mapID"),
                         "x": c.get("x"), "y": c.get("y"), "inInstance": c.get("inInstance")},
            "quests": quests,
            "events": as_list(c.get("events")),
            "updatedAt": c.get("updatedAt"),
            # 0.3: for away alerts and the Login Brief
            "isResting": bool(c.get("isResting")), "maxLevel": c.get("maxLevel") or 60,
            "restedFullAt": rested_full_at(c),
            "lockouts": as_list(c.get("saved")),
            "auctions": as_list(c.get("auctions")),
            # 0.7: Quest chains (your chains, your plan's quests checked) and how many quests you finished
            "chains": [chain_entry(e) for e in as_list(c.get("chains")) if isinstance(e, dict)],
            "questsDone": c.get("questsDoneCount"),
        })
    return {
        "schema": db.get("schema"),
        "addonVersion": db.get("addonVersion"),
        "uploaderVersion": UPLOADER_VERSION,
        "client": db.get("client"),
        "linkCode": (db.get("link") or {}).get("code"),
        "savedAt": saved_at,
        "characters": characters,
        # 0.3: Mail Clock, resets, plan progress, pins dropped in game, verses found.
        # The Trade Shield record (ledger) is NOT sent: it stays on this PC.
        "mail": [m for m in as_list(db.get("mail")) if not m.get("collected")],
        "resets": db.get("resets") or {},
        "planDone": {str(k): v for k, v in (db.get("planDone") or {}).items()},
        "pins": as_list(db.get("pins")),
        "verses": {"found": (db.get("verses") or {}).get("found") or {},
                   "solved": (db.get("verses") or {}).get("solved") or {}},
        # 0.6: what Waymark online needs to check endorsements and duels, build the crowd
        # forecast and crew sessions. Your private People Book notes are NOT sent.
        "social": online_social(read_social(sv)),
    }


def _map(v):
    """Lua table with string or number keys -> dict (lists stay lists)."""
    if isinstance(v, dict):
        return v
    if isinstance(v, list):
        return {i + 1: x for i, x in enumerate(v)}
    return {}


def read_social(sv):
    """Everything the 0.6 features keep in the save file (People Book with your notes,
    Chronicle, Crowd map counts, Market, crew, duels). Stays on this PC."""
    db = sv.get("WaymarkDB") or {}
    people = db.get("people") or {}
    players = {}
    for name, p in _map(people.get("players")).items():
        if isinstance(p, dict):
            q = dict(p)
            q["places"] = {str(k): v for k, v in _map(p.get("places")).items()}
            q["gave"] = dict(_map(p.get("gave")))
            q["endorsedMe"] = dict(_map(p.get("endorsedMe")))
            players[str(name)] = q
    runs = []
    for r in as_list(people.get("runs")):
        r = dict(r)
        r["roster"] = [dict(m) for m in as_list(r.get("roster"))]
        runs.append(r)
    chron = db.get("chronicle") or {}
    entries = []
    for e in as_list(chron.get("entries")):
        e = dict(e)
        if "with" in e:
            e["with"] = as_list(e.get("with"))
        entries.append(e)
    market = db.get("market") or {}
    crew = db.get("crew") or {}
    duels = db.get("duels") or {}
    chars = {}
    for key, c in (db.get("characters") or {}).items():
        chars[str(key)] = {"name": c.get("name"), "guild": c.get("guild"), "class": c.get("classFile"),
                           "level": c.get("level"), "faction": c.get("faction"),
                           "items": {int(k): v for k, v in _map(c.get("items")).items() if str(k).isdigit()},
                           "bank": {int(k): v for k, v in _map(c.get("bank")).items() if str(k).isdigit()},
                           "bound": {int(k): True for k in _map(c.get("bound")) if str(k).isdigit()},
                           "itemsAt": c.get("itemsAt"), "bankAt": c.get("bankAt")}
    return {
        "players": players,
        "runs": runs,
        "given": [dict(g) for g in as_list(people.get("given"))],
        "got": [dict(g) for g in as_list(people.get("got"))],
        "chronicle": entries,
        "crowd": [dict(s) for s in as_list((db.get("crowd") or {}).get("samples"))],
        "market": {"seen": {int(k): dict(v) for k, v in _map(market.get("seen")).items() if str(k).isdigit()},
                   "names": {int(k): v for k, v in _map(market.get("names")).items() if str(k).isdigit()},
                   "vendor": {int(k): v for k, v in _map(market.get("vendor")).items() if str(k).isdigit()},
                   "keep": {int(k): True for k in _map(market.get("keep")) if str(k).isdigit()}},
        "crew": {"members": as_list(crew.get("members")),
                 "status": {str(k): dict(v) for k, v in _map(crew.get("status")).items() if isinstance(v, dict)},
                 "sessions": [dict(s) for s in as_list(crew.get("sessions"))],
                 "votes": {str(k): dict(_map(v)) for k, v in _map(crew.get("votes")).items()}},
        "duels": {"list": [dict(d) for d in as_list(duels.get("list"))],
                  "heard": [dict(d) for d in as_list(duels.get("heard"))]},
        "characters": chars,
        "settings": dict(db.get("settings") or {}),
    }


def online_social(s):
    """The part of read_social() that Waymark online gets: no notes, no bags, no prices you saw."""
    return {
        "runs": [{k: r.get(k) for k in ("id", "t", "ended", "instance", "char", "level", "bosses")}
                 | {"roster": [m.get("name") for m in r.get("roster") or []]} for r in s["runs"][-100:]],
        "given": [{k: g.get(k) for k in ("t", "to", "kind", "run", "instance", "char")} for g in s["given"][-200:]],
        "duels": [{k: d.get(k) for k in ("t", "opp", "won", "fled", "nonce", "ruleset", "ranked", "realm", "myLevel", "oppLevel", "char")}
                  for d in s["duels"]["list"][-300:]],
        "crowd": [{k: c.get(k) for k in ("t", "zone", "mapID", "n", "layer")} for c in s["crowd"][-500:]],
        "chronicle": [{k: e.get(k) for k in ("t", "kind", "title", "text", "char", "level", "zone")} for e in s["chronicle"][-300:]],
        "crew": {"members": s["crew"]["members"], "votes": s["crew"]["votes"]},
    }


def rested_full_at(c):
    """When rested XP is (or was) full: 150% of a level. One 'bubble' (5% of a level)
    per 8 hours while resting (inn, city, camp), a quarter of that elsewhere.
    Same formula as the addon's Brief.lua. None at max level or without data."""
    xp_max, at = c.get("xpMax"), c.get("updatedAt")
    if not xp_max or not at or (c.get("level") or 0) >= (c.get("maxLevel") or 60):
        return None
    full, have = xp_max * 1.5, c.get("rested") or 0
    if have >= full:
        return int(at)
    per_sec = xp_max * 0.05 / (8 * 3600) / (1 if c.get("isResting") else 4)
    return int(at + (full - have) / per_sec)


def read_ledger(sv):
    """Trade Shield record from the save file (trades, letters, sales), oldest first."""
    db = sv.get("WaymarkDB") or {}
    out = []
    for e in as_list(db.get("ledger")):
        e = dict(e)
        for side in ("gave", "got"):
            if isinstance(e.get(side), dict):
                e[side] = {"money": e[side].get("money") or 0, "items": as_list(e[side].get("items"))}
        out.append(e)
    return out


# --------------------------------------------------------------------------
# Finding the file
# --------------------------------------------------------------------------
def candidate_roots():
    roots = []
    if platform.system() == "Windows":
        for env in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432"):
            base = os.environ.get(env)
            if base:
                roots.append(os.path.join(base, "World of Warcraft"))
        roots += [r"C:\World of Warcraft", r"D:\World of Warcraft", r"D:\Games\World of Warcraft"]
    elif platform.system() == "Darwin":
        roots += ["/Applications/World of Warcraft", os.path.expanduser("~/Applications/World of Warcraft")]
    return roots


def find_saved_variables(wow_path=None):
    roots = [wow_path] if wow_path else candidate_roots()
    hits = []
    for root in roots:
        pattern = os.path.join(root, "_forever_", "WTF", "Account", "*", "SavedVariables", ADDON_FILE)
        hits += glob.glob(pattern)
    hits.sort(key=os.path.getmtime, reverse=True)
    return hits


# --------------------------------------------------------------------------
# Sending
# --------------------------------------------------------------------------
def load_config():
    try:
        with open(CONFIG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_config(cfg):
    os.makedirs(os.path.dirname(CONFIG_PATH), exist_ok=True)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)


def post_json(url, body, token=None):
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(url, data=data, method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", f"WaymarkUploader/{UPLOADER_VERSION}")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(req, timeout=20) as resp:
        text = resp.read().decode("utf-8") or "{}"
        return json.loads(text)


def send(payload, api, cfg):
    """First upload trades the in-game link code for a device token (POST /v1/link)."""
    token = cfg.get("token")
    if not token or cfg.get("linkCode") != payload.get("linkCode"):
        if not payload.get("linkCode"):
            raise RuntimeError("not linked yet: type /waymark link CODE in game, then /waymark sync")
        answer = post_json(f"{api}/v1/link", {"code": payload["linkCode"], "uploaderVersion": UPLOADER_VERSION})
        token = answer["token"]
        cfg.update(token=token, linkCode=payload["linkCode"])
        save_config(cfg)
    return post_json(f"{api}/v1/sync", payload, token)


def process(path, args, cfg):
    with open(path, encoding="utf-8", errors="replace") as f:
        sv = parse_saved_variables(f.read())
    payload = build_payload(sv, os.path.getmtime(path))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)
    names = ", ".join(f"{c['name']} ({c['level']})" for c in payload["characters"]) or "no characters"
    if args.dry_run or not args.api:
        if not args.out:
            print(json.dumps(payload, indent=2, ensure_ascii=False))
        print(f"[dry run] would send: {names}", file=sys.stderr)
        return
    send(payload, args.api.rstrip("/"), cfg)
    print(time.strftime("%H:%M:%S"), f"sent: {names}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Send Waymark addon data to the Waymark towards Forever app.")
    ap.add_argument("--wow-path", help="World of Warcraft folder (the one that contains _forever_)")
    ap.add_argument("--file", help="exact path to WaymarkTowardsForever.lua (skips the search)")
    ap.add_argument("--api", help="app server address; without it nothing is sent (dry run)")
    ap.add_argument("--dry-run", action="store_true", help="print the payload instead of sending it")
    ap.add_argument("--once", action="store_true", help="process the file once and exit")
    ap.add_argument("--out", help="also write the payload as JSON to this file")
    ap.add_argument("--interval", type=float, default=3.0, help="seconds between checks (default 3)")
    args = ap.parse_args(argv)

    files = [args.file] if args.file else find_saved_variables(args.wow_path)
    if not files or not os.path.exists(files[0]):
        print("Couldn't find WaymarkTowardsForever.lua. Log in once with the addon enabled, "
              "then log out, or pass --wow-path / --file.", file=sys.stderr)
        return 2
    path = files[0]
    cfg = load_config()
    print(f"Watching {path}", file=sys.stderr)

    last = None
    while True:
        try:
            mtime = os.path.getmtime(path)
            if mtime != last:
                time.sleep(0.5)  # let the game finish writing
                process(path, args, cfg)
                last = mtime
        except (LuaParseError, RuntimeError, urllib.error.URLError, KeyError, OSError) as e:
            print(f"warning: {e}", file=sys.stderr)
            if args.once:
                return 1
        if args.once:
            return 0
        time.sleep(args.interval)


if __name__ == "__main__":
    sys.exit(main())
