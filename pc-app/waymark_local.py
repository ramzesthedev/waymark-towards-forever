#!/usr/bin/env python3
"""
Waymark towards Forever: local test app (version 0.6.0, 8 December 2026)

Runs on your PC and opens in your browser at http://localhost:8765
  - signs in with your real Battle.net account (Blizzard's own login page)
  - lists your World of Warcraft: Forever characters
  - shows level, gear, professions, talents and stats from Battle.net
  - adds gold, bags, location, pet and quests from the Waymark game addon
  - 0.6: phone plan, poetry book and verses, hotfixes for your characters,
    away alerts, Trade Shield record export and Safety Net backups
    (waymark_features.py, waymark_safety.py)

Nothing is sent anywhere except to Blizzard's own servers, and, only after you
link this PC on the "Link to Waymark online" page, the game add-on's save file
to Waymark online (so your phone works away from home, on mobile data). Your Blizzard
client ID, secret and sign-in token are kept in ~/.waymark/battlenet.json
on this PC only.

Start:   python waymark_local.py            (Windows players: double-click Waymark.exe, see waymark_app.py)
Phone:   python waymark_local.py --phone    (then open the printed address on a phone
                                             on the same Wi-Fi)

Forever's Battle.net API is not documented by Blizzard. This app follows what
players reported in November 2026 and shows Blizzard's error when something
does not work, so it can be fixed.

Free and open source (MIT). Unofficial. Not affiliated with Blizzard Entertainment.
"""

import argparse
import glob
import base64
import html
import json
import os
import re
import secrets
import socket
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import waymark_uploader as wu  # noqa: E402  (same folder; reads the addon's save file)
import waymark_addon as wad  # noqa: E402  (same folder; finds the game, installs the addon)
import waymark_icons  # noqa: E402  (same folder; phone home-screen icons)
import waymark_online as wo  # noqa: E402  (same folder; links this PC to Waymark online and sends updates)
import waymark_features as wf  # noqa: E402  (same folder; plan, verses, hotfixes, Inbox.lua, alerts, trade record)
import waymark_safety as ws  # noqa: E402  (same folder; Safety Net backups)
import waymark_social as wsoc  # noqa: E402  (same folder; 0.7 People Book, Chronicle, Crowd map, Market, crew, duels)
import waymark_pages as wp  # noqa: E402  (same folder; 0.7 pages)

VERSION = "0.8.0"
DEFAULT_PORT = 8765
ANDROID_PACKAGE = "com.waymarkforever.app"
ASSETS_ORIGIN = "https://appassets.androidplatform.net"   # the Android app's own screens
STATE_PATH = os.path.join(os.path.expanduser("~"), ".waymark", "battlenet.json")
AUTHORIZE_URL = "https://oauth.battle.net/authorize"
TOKEN_URL = "https://oauth.battle.net/token"
USERINFO_URLS = ("https://oauth.battle.net/oauth/userinfo", "https://oauth.battle.net/userinfo")
LOCALES = {"eu": "en_GB", "us": "en_US"}
API_CACHE_SECONDS = 120
PAGE_REFRESH_SECONDS = 30


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------
def esc(v):
    return html.escape("" if v is None else str(v), quote=True)


def ago(seconds):
    if seconds is None:
        return "unknown"
    seconds = max(0, int(seconds))
    if seconds < 60:
        return "just now"
    if seconds < 3600:
        m = seconds // 60
        return f"{m} min ago"
    if seconds < 86400:
        h = seconds // 3600
        return f"{h} hour{'s' if h != 1 else ''} ago"
    d = seconds // 86400
    return f"{d} day{'s' if d != 1 else ''} ago"


def name_of(v):
    """Blizzard returns names as strings (with a locale) or as {"name": ...}."""
    if isinstance(v, dict):
        v = v.get("name", v.get("type"))
        if isinstance(v, dict):  # localized map when no locale was sent
            v = v.get("en_GB") or v.get("en_US") or next(iter(v.values()), None)
    return v


def num(v):
    if isinstance(v, dict):
        for k in ("effective", "value", "base"):
            if isinstance(v.get(k), (int, float)):
                return v[k]
        return None
    return v if isinstance(v, (int, float)) else None


def money(copper):
    if not isinstance(copper, (int, float)):
        return None
    copper = int(copper)
    return copper // 10000, (copper // 100) % 100, copper % 100


def slugify(full_name):
    return "-".join(full_name.strip().lower().split())


# --------------------------------------------------------------------------
# Saved settings (on this PC only)
# --------------------------------------------------------------------------
class Store:
    def __init__(self, path=STATE_PATH):
        self.path = path
        self.lock = threading.Lock()
        try:
            with open(path, encoding="utf-8") as f:
                self.data = json.load(f)
        except (OSError, ValueError):
            self.data = {}

    def get(self, k, default=None):
        return self.data.get(k, default)

    def update(self, **kw):
        with self.lock:
            self.data.update(kw)
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
            os.replace(tmp, self.path)
            try:
                os.chmod(self.path, 0o600)
            except OSError:
                pass

    def forget(self, *keys):
        with self.lock:
            for k in keys:
                self.data.pop(k, None)
        self.update()


# --------------------------------------------------------------------------
# Blizzard API
# --------------------------------------------------------------------------
def http_json(url, token=None, form=None, basic=None):
    """Returns (status, json). status 0 means the network call failed."""
    data = urllib.parse.urlencode(form).encode() if form is not None else None
    req = urllib.request.Request(url, data=data)
    req.add_header("User-Agent", "WaymarkLocal/" + VERSION)
    req.add_header("Accept", "application/json")
    if token:
        req.add_header("Authorization", "Bearer " + token)  # header only, never the URL
    elif basic:
        req.add_header("Authorization", "Basic " + base64.b64encode(":".join(basic).encode()).decode())
    if data is not None:
        req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read().decode("utf-8", "replace")
            return r.status, (json.loads(body) if body else None)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(body)
        except ValueError:
            return e.code, {"detail": body[:300]}
    except (urllib.error.URLError, OSError, ValueError) as e:
        return 0, {"detail": str(e)}


FETCH = http_json  # tests replace this


class BlizzardError(Exception):
    def __init__(self, status, body, url):
        self.status, self.body, self.url = status, body, url
        detail = ""
        if isinstance(body, dict):
            detail = body.get("detail") or body.get("error_description") or body.get("error") or ""
        super().__init__(f"Blizzard answered {status or 'no connection'} {detail}".strip())


class Blizzard:
    def __init__(self, store):
        self.store = store
        self.cache = {}
        self.lock = threading.Lock()

    # ----- settings -----
    @property
    def region(self):
        return self.store.get("region", "eu")

    def configured(self):
        return bool(self.store.get("client_id") and self.store.get("client_secret"))

    def creds(self):
        return (self.store.get("client_id", ""), self.store.get("client_secret", ""))

    def signed_in(self):
        return bool(self.store.get("user_token")) and self.store.get("user_token_exp", 0) > time.time() + 60

    # ----- tokens -----
    def app_token(self):
        tok, exp = self.store.get("app_token"), self.store.get("app_token_exp", 0)
        if tok and exp > time.time() + 60:
            return tok
        status, body = FETCH(TOKEN_URL, form={"grant_type": "client_credentials"}, basic=self.creds())
        if status != 200 or not isinstance(body, dict) or "access_token" not in body:
            raise BlizzardError(status, body, TOKEN_URL)
        self.store.update(app_token=body["access_token"], app_token_exp=time.time() + int(body.get("expires_in", 3600)))
        return body["access_token"]

    def authorize_url(self, redirect_uri, state, force_login=False):
        q = {"client_id": self.creds()[0], "response_type": "code", "scope": "openid wow.profile",
             "redirect_uri": redirect_uri, "state": state}
        if force_login:
            q["prompt"] = "login"   # standard OpenID; asks Battle.net to show the login form again
        return AUTHORIZE_URL + "?" + urllib.parse.urlencode(q)

    def exchange_code(self, code, redirect_uri):
        status, body = FETCH(TOKEN_URL, form={"grant_type": "authorization_code", "code": code,
                                              "redirect_uri": redirect_uri, "scope": "wow.profile"},
                             basic=self.creds())
        if status != 200 or not isinstance(body, dict) or "access_token" not in body:
            raise BlizzardError(status, body, TOKEN_URL)
        self.store.update(user_token=body["access_token"], confirmed=False,
                          user_token_exp=time.time() + int(body.get("expires_in", 86399)))
        self.cache.clear()
        # Who signed in: BattleTag and account ID, so the player can confirm it's the right account.
        tag, acct = None, None
        for url in USERINFO_URLS:
            st, info = FETCH(url, token=body["access_token"])
            if st == 200 and isinstance(info, dict):
                tag = info.get("battletag") or info.get("battle_tag")
                acct = str(info.get("id") or info.get("sub") or "") or None
                break
        self.store.update(bnet_tag=tag, bnet_id=acct)

    # ----- requests -----
    def url(self, path_or_url):
        """Builds a Blizzard API address and makes sure namespace and locale are set."""
        if path_or_url.startswith("http"):
            u = urllib.parse.urlsplit(path_or_url)
            if not u.hostname or not u.hostname.endswith(".api.blizzard.com"):
                raise BlizzardError(0, {"detail": "refused a link outside Blizzard's API"}, path_or_url)
        else:
            u = urllib.parse.urlsplit(f"https://{self.region}.api.blizzard.com{path_or_url}")
        q = dict(urllib.parse.parse_qsl(u.query))
        q.setdefault("namespace", f"profile-forever-{self.region}")
        q.setdefault("locale", LOCALES.get(self.region, "en_US"))
        return urllib.parse.urlunsplit((u.scheme, u.netloc, u.path, urllib.parse.urlencode(q), ""))

    def get(self, path_or_url, user=False, fresh=False):
        url = self.url(path_or_url)
        now = time.time()
        with self.lock:
            hit = self.cache.get((url, user))
        if hit and not fresh and now - hit[0] < API_CACHE_SECONDS:
            return hit[1], hit[0]
        token = self.store.get("user_token") if user else self.app_token()
        status, body = FETCH(url, token=token)
        if status != 200:
            if user and status == 401:
                self.store.forget("user_token", "user_token_exp")
            raise BlizzardError(status, body, url)
        with self.lock:
            self.cache[(url, user)] = (now, body)
        return body, now

    def try_get(self, path_or_url, user=False, fresh=False):
        try:
            return self.get(path_or_url, user, fresh)[0], None
        except BlizzardError as e:
            return None, e


# --------------------------------------------------------------------------
# Characters
# --------------------------------------------------------------------------
def find_character_entries(obj):
    """Walks the account summary and returns every character entry, whatever the nesting."""
    out = []
    if isinstance(obj, dict):
        if "name" in obj and "level" in obj and any(k in obj for k in ("character", "playable_class", "protected_character")):
            out.append(obj)
        else:
            for v in obj.values():
                out += find_character_entries(v)
    elif isinstance(obj, list):
        for v in obj:
            out += find_character_entries(v)
    return out


def slug_from_href(href):
    path = urllib.parse.urlsplit(href or "").path
    if "/character/" in path:
        return path.rstrip("/").split("/character/", 1)[1].split("/")[-1]
    return None


def summary_from_entry(e, region):
    href = (e.get("character") or {}).get("href")
    first = name_of(e.get("name"))
    surname = name_of(e.get("surname"))
    full = " ".join(x for x in (first, surname) if x)
    slug = slug_from_href(href) or slugify(full or first or "unknown")
    return {
        "key": f"{region}-{slug}", "slug": slug, "href": href, "name": full or first,
        "first": first, "level": e.get("level"),
        "cls": name_of(e.get("playable_class")), "race": name_of(e.get("playable_race")),
        "faction": name_of(e.get("faction")),
        "ruleset": name_of(e.get("ruleset")) or name_of(e.get("realm")),
        "region": region.upper(), "source": "battlenet",
    }


class App:
    def __init__(self, store, wow_path=None):
        self.store = store
        self.bz = Blizzard(store)
        self._wow_path = wow_path
        self.chars = {}           # key -> summary
        self.account_error = None
        self.account_at = None
        self.addon_note = None    # last install result or error, shown on the add-on page
        self.online = wo.Online(lambda: (wu.find_saved_variables(self.wow_path) or [None])[0])
        self.plan = wf.Plan()
        self.verses = wf.Verses()
        self.hotfixes = wf.Hotfixes()
        self.safety = ws.Watcher(lambda: self.wow_path, on_backup=lambda info: self.sync_inbox())
        self.inbox_note = None
        self._bg = None
        self.social_store = wsoc.SocialStore()
        self.prices = wsoc.Prices()
        self._social = (None, None)

    @property
    def wow_path(self):
        """The WoW folder: --wow-path, else the one saved (chosen or found by the add-on installer)."""
        p = self._wow_path or self.store.get("wow_path")
        return wad.normalize_root(p) if p else None

    # ----- account list -----
    def load_account(self, fresh=False):
        if not self.bz.signed_in():
            return
        body, err = self.bz.try_get(f"/profile/user/wow?namespace=profile-forever-{self.bz.region}", user=True, fresh=fresh)
        self.account_error = err
        if body is not None:
            self.account_at = time.time()
            for e in find_character_entries(body):
                s = summary_from_entry(e, self.bz.region)
                self.chars[s["key"]] = s

    def add_by_name(self, full_name, region):
        slug = slugify(full_name)
        key = f"{region}-{slug}"
        self.chars[key] = {"key": key, "slug": slug, "href": None, "name": full_name.strip(),
                           "first": full_name.split()[0] if full_name.split() else full_name,
                           "region": region.upper(), "source": "name"}
        added = self.store.get("added", [])
        if [region, full_name.strip()] not in added:
            added.append([region, full_name.strip()])
            self.store.update(added=added)
        return key

    def restore_added(self):
        for region, full_name in self.store.get("added", []):
            if region == self.bz.region:
                self.add_by_name(full_name, region)

    # ----- addon save file -----
    def save_file(self):
        """Returns (payload, parsed save file, path); payload is {} when there's no save yet."""
        hits = wu.find_saved_variables(self.wow_path)
        if not hits:
            return {}, {}, None
        path = hits[0]
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                sv = wu.parse_saved_variables(f.read())
            return wu.build_payload(sv, os.path.getmtime(path)), sv, path
        except (OSError, ValueError) as e:  # LuaParseError is a ValueError
            return {}, {}, f"{path} (could not read: {e})"

    def addon(self):
        """Returns (characters from the addon, saved time, file path) or ([], None, None)."""
        payload, _, path = self.save_file()
        return payload.get("characters", []), payload.get("savedAt"), path

    # ----- 0.6 features -----
    def addon_dir(self):
        root = self.wow_path
        return os.path.join(wad.addons_dir(root), wad.ADDON) if root else None

    def sync_inbox(self):
        """Writes plan, hotfixes and verses into the add-on's Inbox.lua (read at login / reload)."""
        last = (ws.list_backups() or [None])[0]
        backup = {"at": int(last["at"]), "count": len(ws.list_backups())} if last else None
        social_err = None
        try:
            extra = wsoc.inbox_extra(self.social(), self.social_store.load(), self.prices.load())
        except Exception as e:   # never let 0.7 data stop the plan from reaching the game
            extra, social_err = None, f"Crew, market and duel data couldn't be prepared: {e}"
        text = wf.build_inbox(self.plan, self.verses, self.hotfixes, backup, VERSION, self.bz.region, extra)
        try:
            path = wf.write_inbox(self.addon_dir(), text)
            self.inbox_note = social_err if path else "The game add-on isn't installed, so your plan can't reach the game yet."
            return path
        except OSError as e:
            self.inbox_note = f"Couldn't write Inbox.lua into the add-on folder: {e}"
            return None

    def inbox_written_at(self):
        d = self.addon_dir()
        try:
            return os.path.getmtime(os.path.join(d, "Inbox.lua")) if d else None
        except OSError:
            return None

    def char_choices(self):
        """[(key, label)] for the plan: characters seen by the add-on or Battle.net, plus "all"."""
        out, seen = [], set()
        for c in self.addon()[0]:
            k = wf.first_name(c.get("name"))
            if k and k not in seen:
                seen.add(k)
                out.append((k, f"{c.get('name')} ({c.get('level') or '?'} {c.get('className') or ''})".strip()))
        for s in self.chars.values():
            k = wf.first_name(s.get("first") or s.get("name"))
            if k and k not in seen:
                seen.add(k)
                out.append((k, s.get("name") or k))
        out.append(("*", "All characters"))
        return out

    def ledger(self):
        _, sv, _ = self.save_file()
        return wf.archive_ledger(wu.read_ledger(sv) if sv else [])

    def alerts(self, now=None, horizon_days=14):
        """Away alerts: the save file's (rested XP, mail, auctions, resets, pins) plus crew sessions,
        duel nights and price alerts."""
        payload, _, _ = self.save_file()
        out = wf.build_alerts(payload, self.plan, now=now, horizon_days=horizon_days)
        try:
            start = now or time.time()
            end = start + horizon_days * 86400
            out += [a for a in wsoc.alerts(self.social(), self.social_store.load(), self.prices.load(), now=now)
                    if start < a["at"] <= end]
        except Exception:
            pass
        return sorted(out, key=lambda a: a["at"])

    # ----- 0.7 features -----
    def social(self):
        """The add-on's 0.6 data (People Book, Chronicle, crowd counts, market, crew, duels), read once per save."""
        hits = wu.find_saved_variables(self.wow_path)
        if not hits:
            return wu.read_social({})
        try:
            stamp = (hits[0], os.path.getmtime(hits[0]))
        except OSError:
            return wu.read_social({})
        if self._social[0] == stamp:
            return self._social[1]
        _, sv, _ = self.save_file()
        data = wu.read_social(sv or {})
        self._social = (stamp, data)
        return data

    def checked_endorsements(self):
        """{(run id, from)} that Waymark online confirmed (both players recorded the same run)."""
        if not self.online.linked():
            return set()
        ans, _ = self.online.social()
        return {(e.get("run"), e.get("from")) for e in ((ans or {}).get("endorsements") or {}).get("checked") or []}

    def refresh_prices(self, force=False):
        """Blizzard's auction data for what you carry and watch; at most once an hour unless forced."""
        if not (force or self.prices.due()) or not self.bz.configured():
            return False
        social = self.social()
        ids = set()
        for c in (social.get("characters") or {}).values():
            ids |= set((c.get("items") or {}).keys()) | set((c.get("bank") or {}).keys())
        names = {v.lower(): k for k, v in ((social.get("market") or {}).get("names") or {}).items()}
        for w in self.social_store.load()["market"]["watches"]:
            i = w.get("itemId") or names.get((w.get("name") or "").lower())
            if i:
                ids.add(int(i))
        faction = next((c.get("faction") for c in (social.get("characters") or {}).values() if c.get("faction")), None)
        ok = self.prices.refresh(self.bz, ids, faction, self.store.get("auction_path"))
        if ok:
            self.sync_inbox()
        return ok

    def start_background(self):
        """Hotfixes every few hours, Safety Net after each play session, Inbox.lua kept fresh."""
        if self._bg:
            return
        self.safety.start()

        def run():
            first = True
            while True:
                try:
                    if self.hotfixes.due():
                        self.hotfixes.refresh(self.bz.region, self.store.get("hotfix_url"))
                        self.sync_inbox()
                    elif first:
                        self.sync_inbox()
                except Exception:
                    pass
                try:
                    self.refresh_prices()   # Blizzard auction data, at most once an hour
                except Exception:
                    pass
                first = False
                time.sleep(600)
        self._bg = threading.Thread(target=run, name="waymark-features", daemon=True)
        self._bg.start()

    @staticmethod
    def match_addon(addon_chars, first_name, level=None):
        if not first_name:
            return None
        want = first_name.strip().lower()
        best = None
        for c in addon_chars:
            n = (c.get("name") or "").strip().lower()
            if n == want or n.split("-")[0] == want:
                if best is None or (level and c.get("level") and abs(c["level"] - level) < abs((best.get("level") or 0) - level)):
                    best = c
        return best

    # ----- one character -----
    def character(self, key, fresh=False):
        s = self.chars.get(key)
        addon_chars, saved_at, addon_path = self.addon()
        if s is None and key.startswith("addon-"):
            c = next((c for c in addon_chars if "addon-" + str(c.get("key")) == key), None)
            if not c:
                return None
            s = {"key": key, "name": c.get("name"), "first": c.get("name"), "region": self.bz.region.upper(),
                 "source": "addon", "level": c.get("level"), "cls": c.get("className"), "race": c.get("raceName"),
                 "faction": c.get("faction")}
        if s is None:
            return None
        d = {"summary": s, "errors": [], "addon_path": addon_path, "addon_saved_at": saved_at}
        if s["source"] != "addon" and self.bz.configured():
            prof_url = s.get("href") or f"/profile/wow/character/{urllib.parse.quote(s['slug'])}"
            profile, err = self.bz.try_get(prof_url, fresh=fresh)
            if err:
                d["errors"].append(("Character profile", err))
            d["profile"] = profile or {}
            d["fetched_at"] = time.time()
            if profile:
                base = urllib.parse.urlsplit(self.bz.url(prof_url)).path
                for part in ("equipment", "professions", "specializations", "statistics"):
                    link = (profile.get(part) or {}).get("href") if isinstance(profile.get(part), dict) else None
                    body, err = self.bz.try_get(link or f"{base}/{part}", fresh=fresh)
                    d[part] = body or {}
                    if err and err.status != 404:   # a missing part is normal for low-level characters
                        d["errors"].append((part.capitalize(), err))
        p = d.get("profile") or {}
        first = name_of(p.get("name")) or s.get("first")
        d["addon"] = self.match_addon(addon_chars, first, p.get("level") or s.get("level"))
        if s["source"] == "addon":
            d["addon"] = next((c for c in addon_chars if "addon-" + str(c.get("key")) == key), d["addon"])
        return d


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
# Official Battle.net logo glyph (shape unchanged; Blizzard's trademark rules allow
# resizing only). Source: Simple Icons "battledotnet" (from battle.net).
BNET_LOGO = ('<svg class="logo" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path fill="currentColor" d="M18.94 8.296C15.9 6.892 11.534 6 7.426 6.332c.206-1.36.714-2.308 1.548-2.508 1.148-.275 2.4.48 3.594 1.854.782.102 1.71.28 2.355.429C12.747 2.013 9.828-.282 7.607.565c-1.688.644-2.553 2.97-2.448 6.094-2.2.468-3.915 1.3-5.013 2.495-.056.065-.181.227-.137.305.034.058.146-.008.194-.04 1.274-.89 2.904-1.373 5.027-1.676.303 3.333 1.713 7.56 4.055 10.952-1.28.502-2.356.536-2.946-.087-.812-.856-.784-2.318-.19-4.04a26.764 26.764 0 0 1-.807-2.254c-2.459 3.934-2.986 7.61-1.143 9.11 1.402 1.14 3.847.725 6.502-.926 1.505 1.672 3.083 2.74 4.667 3.094.084.015.287.043.332-.034.034-.06-.08-.124-.131-.149-1.408-.657-2.64-1.828-3.964-3.515 2.735-1.929 5.691-5.263 7.457-8.988 1.076.86 1.64 1.773 1.398 2.595-.336 1.131-1.615 1.84-3.403 2.185a27.697 27.697 0 0 1-1.548 1.826c4.634.16 8.08-1.22 8.458-3.565.286-1.786-1.295-3.696-4.053-5.17.696-2.139.832-4.04.346-5.588-.029-.08-.106-.27-.196-.27-.068 0-.067.13-.063.187.135 1.547-.263 3.2-1.062 5.19zm-8.533 9.869c-1.96-3.145-3.09-6.849-3.082-10.594 3.702-.124 7.474.748 10.714 2.627-1.743 3.269-4.385 6.1-7.633 7.966h.001z"/></svg>')

# Loading screen: shown once per browser session (first page you open), about 3.5 s,
# tap to skip. sessionStorage keeps it from coming back on every page. The Android
# app has its own loading screen, so it is skipped there (user agent WaymarkApp/).
SPLASH_HEAD = ("<script>try{if(sessionStorage.getItem('wmSplash')||/WaymarkApp\\//.test(navigator.userAgent))"
               "document.documentElement.className+=' nosplash';"
               "else sessionStorage.setItem('wmSplash','1')}catch(e){}</script>")
# Two Skyborne (the new Forever race) lend their power to the name: a High Order
# mage (Alliance, left) and a Windshaper shaman (Horde, right). Original drawings.
SPLASH_FIG_A = """<svg class="wm-fig wm-a" viewBox="0 0 120 220" aria-hidden="true">
<defs>
<linearGradient id="wmRobeA" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5584EA"/><stop offset=".5" stop-color="#2A4596"/><stop offset="1" stop-color="#121D40"/></linearGradient>
<linearGradient id="wmHairA" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#F6E7B8"/><stop offset="1" stop-color="#F6E7B8" stop-opacity=".15"/></linearGradient>
<radialGradient id="wmOrbA"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".35" stop-color="#C3D3FF"/><stop offset="1" stop-color="#6E8CFF" stop-opacity="0"/></radialGradient>
</defs>
<path class="wm-cloth" fill="#2D4FA8" opacity=".5" d="M40 150 C26 162 14 178 4 198 C20 192 32 184 42 174 Z"/>
<path fill="url(#wmHairA)" d="M56 34 C44 36 40 52 42 70 C44 90 38 108 30 122 C46 112 54 94 56 72 Z"/>
<path fill="#E9D3C1" d="M57 54 L64 54 L65 68 L56 68 Z"/>
<path fill="url(#wmRobeA)" d="M48 70 C42 100 38 150 28 212 L86 212 C80 160 76 110 70 70 C64 66 54 66 48 70 Z"/>
<path fill="none" stroke="#F2C94C" stroke-width="1.6" d="M59 72 L57 212"/>
<path fill="none" stroke="#F2C94C" stroke-width="2.4" d="M44 120 C54 123 66 123 76 120"/>
<path fill="none" stroke="#F2C94C" stroke-width="1.4" opacity=".8" d="M32 202 C50 206 68 206 85 202"/>
<path fill="#1D3274" stroke="#F2C94C" stroke-width="1.2" d="M45 74 C46 63 72 62 75 73 C68 82 52 82 45 74 Z"/>
<path fill="#2A4596" d="M78 70 C84 82 92 88 100 86 C95 78 92 70 90 62 Z"/>
<path class="wm-arm" fill="none" stroke="#2A4596" stroke-width="8" stroke-linecap="round" d="M68 74 C78 74 86 68 94 58"/>
<circle cx="96" cy="56" r="4" fill="#F0DCCB"/>
<circle class="wm-orb" cx="99" cy="51" r="15" fill="url(#wmOrbA)"/>
<path fill="#F0DCCB" d="M53 44 L35 31 L55 50 Z"/>
<ellipse cx="60" cy="44" rx="9.5" ry="11.5" fill="#F0DCCB"/>
<path fill="#F0DCCB" d="M68 42 L72.5 47.5 L68 49 Z"/>
<path fill="#F6E7B8" d="M50 42 C50 30 66 27 71 38 C64 34 56 35 53 46 Z"/>
<path fill="#F2A93B" d="M50 38 C44 30 41 21 43 14 C47 21 50 29 53 36 Z"/>
<path fill="#FFF3D6" d="M47 30 C45 25 44 21 44 18 C46 22 47 26 49 30 Z"/>
<circle cx="64.5" cy="42.5" r="1.4" fill="#C9DAFF"/>
</svg>"""
SPLASH_FIG_H = """<svg class="wm-fig wm-h" viewBox="0 0 120 220" aria-hidden="true">
<defs>
<linearGradient id="wmRobeH" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#C9472F"/><stop offset=".5" stop-color="#74211A"/><stop offset="1" stop-color="#2A0E0C"/></linearGradient>
<radialGradient id="wmOrbH"><stop offset="0" stop-color="#FFFFFF"/><stop offset=".35" stop-color="#B2F3E8"/><stop offset="1" stop-color="#5CC8B8" stop-opacity="0"/></radialGradient>
</defs>
<g transform="translate(120 0) scale(-1 1)">
<path class="wm-cloth" fill="#8E2A22" opacity=".5" d="M40 150 C26 162 14 178 4 198 C20 192 32 184 42 174 Z"/>
<path fill="#2E2A4A" d="M56 34 C44 36 38 50 40 64 C42 78 36 90 30 100 C46 94 52 80 54 66 Z"/>
<path fill="#5E95D6" d="M57 54 L64 54 L65 68 L56 68 Z"/>
<path fill="none" stroke="#8B6A44" stroke-width="3.2" stroke-linecap="round" d="M38 60 L28 212"/>
<path fill="url(#wmRobeH)" d="M48 70 C42 100 38 150 30 212 L86 212 C80 160 76 110 70 70 C64 66 54 66 48 70 Z"/>
<path fill="none" stroke="#E0A458" stroke-width="2.2" stroke-dasharray="4 3" d="M44 120 C54 123 66 123 76 120"/>
<path fill="none" stroke="#E0A458" stroke-width="1.6" stroke-dasharray="4 3" d="M33 202 C50 206 68 206 85 202"/>
<path fill="#4A1612" stroke="#E0A458" stroke-width="1.2" d="M45 74 C46 63 72 62 75 73 C68 82 52 82 45 74 Z"/>
<path fill="#6FA8E8" d="M36 84 m-4 0 a4 4 0 1 0 8 0 a4 4 0 1 0 -8 0"/>
<path fill="#E0A458" d="M38 62 C30 56 30 46 36 40 C37 48 39 54 42 60 Z"/>
<path fill="#F2F0E8" d="M37 66 C31 72 30 80 32 88 C35 80 37 74 39 68 Z"/>
<path fill="#5CC8B8" d="M39 64 C36 58 36 52 39 48 C40 54 41 58 41 63 Z"/>
<path fill="#74211A" d="M78 70 C84 82 92 88 100 86 C95 78 92 70 90 62 Z"/>
<path class="wm-arm" fill="none" stroke="#74211A" stroke-width="8" stroke-linecap="round" d="M68 74 C78 74 86 68 94 58"/>
<circle cx="96" cy="56" r="4" fill="#6FA8E8"/>
<circle class="wm-orb" cx="99" cy="51" r="15" fill="url(#wmOrbH)"/>
<path fill="#6FA8E8" d="M53 44 L35 31 L55 50 Z"/>
<ellipse cx="60" cy="44" rx="9.5" ry="11.5" fill="#6FA8E8"/>
<path fill="#6FA8E8" d="M68 42 L72.5 47.5 L68 49 Z"/>
<path fill="#2E2A4A" d="M50 42 C50 30 66 27 71 38 C64 34 56 35 53 46 Z"/>
<path fill="#F2F0E8" d="M50 37 C44 29 42 20 44 13 C47 20 50 28 53 35 Z"/>
<path fill="#5CC8B8" d="M47 40 C40 36 36 30 36 24 C40 28 44 33 50 38 Z"/>
<path fill="none" stroke="#E9FFFB" stroke-width="1" d="M62 50 L66 50 M61 53 L65 53" opacity=".7"/>
<circle cx="64.5" cy="42.5" r="1.4" fill="#E9FFFB"/>
</g>
</svg>"""
SPLASH_STREAMS = """<svg class="wm-streams" viewBox="0 0 390 260" preserveAspectRatio="none" aria-hidden="true">
<g class="wm-sa" fill="none" stroke="#A9C0FF" stroke-linecap="round">
<path d="M90 114 C102 92 110 98 118 118" stroke-width="2"/>
<path d="M90 118 C100 140 108 146 120 142" stroke-width="1.6"/>
<path d="M88 112 C98 70 126 70 140 104" stroke-width="1.2"/>
<path d="M90 120 C96 170 140 176 160 150" stroke-width="1"/>
</g>
<g class="wm-sh" fill="none" stroke="#86E8D8" stroke-linecap="round">
<path d="M300 114 C288 92 280 98 272 118" stroke-width="2"/>
<path d="M300 118 C290 140 282 146 270 142" stroke-width="1.6"/>
<path d="M302 112 C292 70 264 70 250 104" stroke-width="1.2"/>
<path d="M300 120 C294 170 250 176 230 150" stroke-width="1"/>
</g>
</svg>"""
SPLASH = ('<div id="splash" role="status" aria-label="Loading Waymark towards Forever" onclick="this.remove()">'
          '<div class="wm-scene">' + SPLASH_STREAMS + SPLASH_FIG_A +
          '<div class="wm-name"><span class="wm-n1">Waymark</span><span class="wm-n2">towards Forever</span></div>'
          + SPLASH_FIG_H + '</div></div>')

CSS = """
*{box-sizing:border-box}body{margin:0;background:#070B16;color:#E9EDF7;font:15px/1.5 Inter,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
.wrap{max-width:480px;margin:0 auto;padding:12px 16px 40px;min-height:100vh;background:#0B1120}
header{display:flex;align-items:center;gap:10px;padding:6px 0 14px;border-bottom:1px solid #1E2843;margin-bottom:16px}
header a{color:#E9EDF7;text-decoration:none}.brand{font-weight:700}.brand b{color:#F2A93B}
h1{font-size:26px;line-height:1.2;margin:4px 0 8px}h2{font-size:12px;letter-spacing:.5px;text-transform:uppercase;color:#A3AECB;margin:0 0 10px;display:flex;justify-content:space-between;gap:8px}
h2 small{text-transform:none;letter-spacing:0;color:#8C97B4;font-weight:400}
.card{background:#151D33;border:1px solid #24304F;border-radius:16px;padding:16px;margin:0 0 14px}
.muted{color:#A3AECB}.small{font-size:13px}.tip{color:#5CC8B8;font-size:13px}.warn{color:#FFC56B}.bad{color:#F08C72}
.btn{display:block;width:100%;min-height:48px;border:0;border-radius:12px;background:#F2A93B;color:#1A1205;font-weight:600;font-size:16px;text-align:center;text-decoration:none;line-height:48px;cursor:pointer}
.ghost{display:block;width:100%;min-height:44px;border:1px solid #33406A;border-radius:12px;background:transparent;color:#E9EDF7;font-size:14px;text-align:center;text-decoration:none;line-height:42px;cursor:pointer;margin-top:10px}
input,select{width:100%;min-height:44px;border-radius:12px;border:1px solid #33406A;background:#0E1528;color:#E9EDF7;padding:0 12px;font-size:15px;margin:4px 0 12px}
label{font-size:14px;font-weight:600}
.row{display:flex;justify-content:space-between;gap:12px;padding:7px 0;border-top:1px solid #1E2843}.row:first-of-type{border-top:0}
.char{display:flex;align-items:center;gap:12px;text-decoration:none;color:#E9EDF7}
.av{flex:none;width:48px;height:48px;border-radius:24px;display:flex;align-items:center;justify-content:center;font-weight:700;background:#16233F;color:#8FB8F0}
.av.h{background:#2A1914;color:#F08C72}
.bar{height:8px;border-radius:4px;background:#24304F;overflow:hidden;margin:6px 0}.bar i{display:block;height:100%;background:#F2A93B}
.bar.t i{background:#5CC8B8}
.dot{display:inline-block;width:9px;height:9px;border-radius:5px;margin-right:6px}
.chip{display:inline-block;font-size:11px;font-weight:600;border-radius:10px;padding:2px 8px;background:#1F3A37;color:#5CC8B8}
.chip.off{background:#1C2641;color:#A3AECB}
code{background:#0E1528;border:1px solid #24304F;border-radius:6px;padding:1px 5px;font-size:13px}
ol{padding-left:20px;margin:6px 0}li{margin:4px 0}
.gold{color:#F2C94C;font-weight:700;font-size:22px}.silver{color:#C9D1DE;font-weight:600;font-size:18px}.copper{color:#D08A5A;font-weight:600;font-size:18px}
footer{font-size:11px;color:#6E7998;text-align:center;margin-top:20px}
.btn.bnet{display:flex;align-items:center;justify-content:center;gap:10px;background:#0074E0;color:#FFFFFF;line-height:1.2}
.btn.bnet:hover{background:#148EFF}.btn.bnet .logo{width:22px;height:22px;flex:none}
.ghost.bnet{display:flex;align-items:center;justify-content:center;gap:8px;line-height:1.2}.ghost.bnet .logo{width:18px;height:18px;flex:none;color:#148EFF}
#splash{position:fixed;inset:0;z-index:99;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:14px;background:radial-gradient(circle at 50% 42%,#16213D 0,#0B1120 55%,#070B16 100%);cursor:pointer;animation:spOut .45s ease 3.1s forwards}
html.nosplash #splash{display:none}
@keyframes spOut{to{opacity:0;visibility:hidden}}
.wm-scene{position:relative;width:min(390px,100vw);height:260px;display:flex;align-items:center;justify-content:center}
.wm-fig{position:absolute;bottom:0;width:27%;height:auto;aspect-ratio:120/220;filter:drop-shadow(0 0 10px rgba(120,150,255,.25))}
.wm-a{left:1%;animation:wmInL 1s cubic-bezier(.2,.8,.2,1) both}
.wm-h{right:1%;filter:drop-shadow(0 0 10px rgba(92,200,184,.25));animation:wmInR 1s cubic-bezier(.2,.8,.2,1) both}
.wm-orb{transform-box:fill-box;transform-origin:center;animation:wmOrb 1.4s ease-in-out .6s infinite alternate both}
.wm-cloth{transform-box:fill-box;transform-origin:100% 0;animation:wmWind 2.2s ease-in-out infinite alternate}
.wm-streams{position:absolute;inset:0;width:100%;height:100%;overflow:visible;filter:drop-shadow(0 0 4px rgba(255,255,255,.55))}
.wm-streams path{stroke-dasharray:6 10;stroke-dashoffset:0;opacity:0;animation:wmFlow 1.1s linear infinite,wmShow .6s ease .9s forwards}
.wm-sh path{animation:wmFlowR 1.1s linear infinite,wmShow .6s ease .9s forwards}
.wm-name{position:relative;z-index:1;display:flex;flex-direction:column;align-items:center;line-height:1.05;text-align:center;opacity:.15;animation:wmEmpower 1.6s ease 1.1s forwards}
.wm-n1{font-size:34px;font-weight:700;letter-spacing:.5px;color:#E9EDF7}
.wm-n2{font-size:21px;font-weight:700;letter-spacing:.4px;color:#F2A93B;margin-top:4px}
@media (min-width:700px) and (min-height:520px){.wm-scene{transform:scale(1.45)}}
@keyframes wmInL{from{opacity:0;transform:translateX(-24px)}to{opacity:1;transform:none}}
@keyframes wmInR{from{opacity:0;transform:translateX(24px)}to{opacity:1;transform:none}}
@keyframes wmOrb{from{transform:scale(.7);opacity:.6}to{transform:scale(1.15);opacity:1}}
@keyframes wmWind{from{transform:skewX(0)}to{transform:skewX(-10deg)}}
@keyframes wmFlow{to{stroke-dashoffset:-32}}
@keyframes wmFlowR{to{stroke-dashoffset:-32}}
@keyframes wmShow{to{opacity:.9}}
@keyframes wmEmpower{0%{opacity:.15;filter:blur(2px)}55%{opacity:1;filter:blur(0);text-shadow:0 0 18px rgba(157,182,255,.9),0 0 18px rgba(127,227,211,.9)}100%{opacity:1;filter:none;text-shadow:0 0 10px rgba(242,169,59,.45)}}
@media (prefers-reduced-motion:reduce){#splash *{animation-duration:0s!important;animation-delay:0s!important;animation-iteration-count:1!important}#splash{animation:spOut .2s ease 1.5s forwards!important}}
"""
QUALITY = {"POOR": "#9D9D9D", "COMMON": "#FFFFFF", "UNCOMMON": "#1EFF00", "RARE": "#3A9BFF",
           "EPIC": "#B65CFF", "LEGENDARY": "#FF8000"}
ADDON_QUALITY = {0: "POOR", 1: "COMMON", 2: "UNCOMMON", 3: "RARE", 4: "EPIC", 5: "LEGENDARY"}
SLOT_NAMES = {"head": "Head", "neck": "Neck", "shoulder": "Shoulders", "back": "Back", "chest": "Chest",
              "shirt": "Shirt", "tabard": "Tabard", "wrist": "Wrists", "hands": "Hands", "waist": "Waist",
              "legs": "Legs", "feet": "Feet", "finger1": "Ring", "finger2": "Ring", "finger_1": "Ring",
              "finger_2": "Ring", "trinket1": "Trinket", "trinket2": "Trinket", "trinket_1": "Trinket",
              "trinket_2": "Trinket", "mainhand": "Main hand", "main_hand": "Main hand", "offhand": "Off hand",
              "off_hand": "Off hand", "ranged": "Ranged"}


# Inside the Waymark Android app: hand the phone what it needs while away from home
# (alerts to schedule, plan and poetry book to read offline), and bring back plan
# changes made on the phone while away. Does nothing in a normal browser.
PHONE_BRIDGE = """<script>(function(){var A=window.WaymarkApp;if(!A||!A.scheduleAlerts)return;
function bundle(){try{var last=+sessionStorage.getItem('wmBundle')||0;if(Date.now()-last<60000)return;sessionStorage.setItem('wmBundle',Date.now());}catch(e){}
fetch('/api/phone',{credentials:'same-origin'}).then(function(r){return r.json()}).then(function(b){A.scheduleAlerts(JSON.stringify(b.alerts||[]));if(A.saveOffline)A.saveOffline(JSON.stringify(b));}).catch(function(){});}
var p=null;try{p=A.pendingPlan&&A.pendingPlan();}catch(e){}
if(p&&p!=='[]'){fetch('/api/plan/merge',{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:p})
.then(function(r){return r.json()}).then(function(res){if(A.clearPendingPlan)A.clearPendingPlan(res.applied+res.errors.length);try{sessionStorage.removeItem('wmBundle');}catch(e){}bundle();
if(res.applied&&location.pathname==='/plan')location.reload();}).catch(function(){});}else bundle();})();</script>"""


def page(title, body, back=None, refresh=None):
    back_link = f'<a href="{esc(back)}" aria-label="Back" style="font-size:22px;padding:0 6px">&#8249;</a>' if back else ""
    meta = f'<meta http-equiv="refresh" content="{int(refresh)}">' if refresh else ""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">{meta}
<meta name="theme-color" content="#0B1020"><link rel="manifest" href="/manifest.webmanifest" crossorigin="use-credentials">
<link rel="icon" href="/icon-192.png"><link rel="apple-touch-icon" href="/icon-192.png">
<title>{esc(title)} · Waymark towards Forever</title>{SPLASH_HEAD}<style>{CSS}</style></head>
<body>{SPLASH}<div class="wrap"><header>{back_link}<a class="brand" href="/">Waymark <b>towards Forever</b></a>
<span class="muted small" style="margin-left:auto">test app {VERSION}</span></header>
{body}
<footer>Unofficial companion for World of Warcraft: Forever. Not affiliated with Blizzard Entertainment.<br>Your keys and sign-in stay on this PC.</footer>
</div>{PHONE_BRIDGE}</body></html>"""


def error_block(label, err):
    hint = ""
    if err.status == 404:
        hint = ("Battle.net shows characters from level 10, after you log out with them. If it's still missing, "
                "turn on <b>Community Sites and Apps</b> in your Battle.net account privacy settings.")
    elif err.status in (401, 403):
        hint = "Your sign-in or app keys were refused. Try signing in again, or check the client ID and secret."
    elif err.status == 0:
        hint = "Could not reach Blizzard. Check your internet connection."
    return (f'<div class="card" style="border-color:#7A3B2E;background:#22140F"><h2 class="bad">{esc(label)}: not available</h2>'
            f'<div class="small">{esc(err)}</div><div class="small muted" style="margin-top:6px">{hint}</div></div>')


def render_setup(redirect_uri, error=None):
    err = f'<p class="bad small">{esc(error)}</p>' if error else ""
    return page("Set up", f"""
<h1>Connect your Battle.net</h1>
<p class="muted">One-time setup, about 3 minutes. Blizzard gives every app its own free keys. You create yours, and they stay on this PC.</p>
<div class="card"><h2>1. Create your free Blizzard keys</h2><ol class="small">
<li>Open <a style="color:#F2A93B" href="https://develop.battle.net/access/clients" target="_blank" rel="noopener">develop.battle.net</a> and log in with Battle.net.</li>
<li>Click <b>Create Client</b>.</li>
<li>Client name: <code>Waymark local</code></li>
<li>Redirect URLs: <code>{esc(redirect_uri)}</code></li>
<li>Service URL: leave empty, or use <code>http://localhost:8765</code> if it is required. If it asks what the app is for: <i>Personal companion app for my own characters.</i></li>
<li>If Blizzard refuses the <code>http://</code> address, skip Battle.net sign-in for now: after saving the keys you can still add your characters by name.</li>
<li>Save, then copy the <b>Client ID</b> and <b>Client Secret</b>. Blizzard may show the secret only once.</li>
</ol></div>
<div class="card"><h2>2. Paste them here</h2>{err}
<form method="post" action="/setup">
<label>Client ID</label><input name="client_id" autocomplete="off" required>
<label>Client Secret</label><input name="client_secret" type="password" autocomplete="off" required>
<label>Region you play on</label><select name="region"><option value="eu">Europe (EU)</option><option value="us">Americas (US)</option></select>
<button class="btn" type="submit">Save and continue</button></form>
<p class="small muted">Never share the secret, including with me in chat. It's saved only in <code>{esc(STATE_PATH)}</code>.</p></div>""")


def render_confirm(app, same_as_before=False):
    bz = app.bz
    app.load_account(fresh=True)
    listed = [s for s in app.chars.values() if s.get("source") == "battlenet" and s["key"].startswith(bz.region + "-")]
    tag = bz.store.get("bnet_tag")
    who = (f'<div style="font-size:24px;font-weight:700;color:#F2A93B">{esc(tag)}</div>' if tag else
           '<div class="muted">Battle.net didn\'t share the BattleTag, so check the characters below.</div>')
    names = "".join(f'<div class="row small"><span>{esc(s.get("name"))}</span><span class="muted">{esc(" ".join(str(x) for x in ("Level " + str(s["level"]) if s.get("level") else None, s.get("cls")) if x))}</span></div>' for s in listed)
    found = (f'<div class="small muted" style="margin-top:8px">{len(listed)} Forever character{"s" if len(listed) != 1 else ""} found on this account</div>{names}'
             if listed else '<div class="small muted" style="margin-top:8px">No Forever characters found on this account yet (they show from level 10, after you log out with them).</div>')
    err = error_block("Account character list", app.account_error) if app.account_error else ""
    same = ""
    if same_as_before:
        same = ('<div class="card" style="border-color:#5A4417;background:#1E1A12"><h2 class="warn">Battle.net signed you straight back in</h2>'
                '<div class="small">Your browser is still logged in to the same Battle.net account. To use another one: open '
                '<a style="color:#F2A93B" href="https://account.battle.net/" target="_blank" rel="noopener">account.battle.net</a>, log out there, '
                'then press "Use a different account" again. Or copy this app\'s address into a private browser window.</div></div>')
    return page("Is this the right account?", f"""{same}
<h1>Is this the right Battle.net account?</h1>
<div class="card"><div class="small muted">Signed in as</div>{who}{found}</div>{err}
<form method="post" action="/confirm"><button class="btn" type="submit">Yes, that's me</button></form>
<a class="ghost bnet" href="/switch">{BNET_LOGO}<span>No, use a different account</span></a>""")


def char_card(s, extra=""):
    av_cls = "av h" if (s.get("faction") or "").lower().startswith("horde") else "av"
    initials = "".join(w[0] for w in (s.get("name") or "?").split()[:2]).upper()
    line2 = " ".join(str(x) for x in (f"Level {s['level']}" if s.get("level") else None, s.get("race"), s.get("cls")) if x)
    line3 = " · ".join(str(x) for x in (s.get("faction"), (f"{s['ruleset']} ruleset" if s.get("ruleset") else None), s.get("region")) if x)
    return (f'<a class="card char" href="/c/{esc(s["key"])}"><span class="{av_cls}">{esc(initials)}</span>'
            f'<span style="flex:1"><b style="font-size:17px">{esc(s.get("name"))}</b><br><span class="small">{esc(line2)}</span>'
            f'<br><span class="small muted">{esc(line3)}</span>{extra}</span><span class="muted" style="font-size:22px">&#8250;</span></a>')


def render_home(app, redirect_uri, note=None):
    bz = app.bz
    parts = []
    if note:
        parts.append(f'<div class="card" style="border-color:#2C5A55;background:#10201F"><span class="tip">{esc(note)}</span></div>')
    if not bz.signed_in():
        parts.append(f"""<h1>Your Forever characters</h1>
<div class="card"><p style="margin-top:0">Sign in on Blizzard's own page. We never see your password.</p>
<a class="btn bnet" href="/login">{BNET_LOGO}<span>Sign in with Battle.net</span></a>
<p class="small muted" style="margin-bottom:0">Region: {esc(bz.region.upper())}. Sign in on this PC's browser; the return address is <code>{esc(redirect_uri)}</code>.</p></div>""")
    else:
        app.load_account()
        parts.append('<h1>Choose your character</h1><p class="muted" style="margin-top:0">Tap a character to see everything Battle.net and the game addon know about it.</p>')
        if app.account_error:
            parts.append(error_block("Account character list", app.account_error))
    addon_chars, saved_at, addon_path = app.addon()
    listed = [s for s in app.chars.values() if s["key"].startswith(bz.region + "-")]
    active = app.store.get("active")
    for s in sorted(listed, key=lambda x: -(x.get("level") or 0)):
        has_addon = app.match_addon(addon_chars, s.get("first"), s.get("level")) is not None
        chips = ('<br><span class="chip">Live Sync on</span>' if has_addon else '<br><span class="chip off">Battle.net only</span>')
        if s["key"] == active:
            chips += ' <span class="chip" style="background:#3A2A10;color:#F2A93B">Your Waymark character</span>'
        parts.append(char_card(s, chips))
    if bz.signed_in() and not listed and not app.account_error:
        parts.append('<div class="card small muted">No Forever characters found on this account yet. Battle.net lists characters from level 10, after you log out with them.</div>')
    listed_firsts = {(s.get("first") or "").lower() for s in listed}
    only_addon = [c for c in addon_chars if (c.get("name") or "").lower() not in listed_firsts]
    if only_addon:
        parts.append('<h2 style="margin-top:18px">Found by the game addon on this PC</h2>')
        for c in only_addon:
            s = {"key": "addon-" + str(c.get("key")), "name": c.get("name"), "level": c.get("level"),
                 "race": c.get("raceName"), "cls": c.get("className"), "faction": c.get("faction"), "region": bz.region.upper()}
            parts.append(char_card(s, '<br><span class="chip">Live Sync on</span>'))
    parts.append(tools_card())
    parts.append(f"""<div class="card"><h2>Add a character by name</h2>
<p class="small muted" style="margin-top:0">Works without signing in, for any public Forever character. Use first name and surname.</p>
<form method="post" action="/add"><input name="name" placeholder="e.g. Andrei Stormvale" required>
<button class="ghost" type="submit" style="margin-top:0">Look up</button></form></div>""")
    root = app.wow_path
    ast = wad.status(root) if root else None
    installed = {"current": "installed", "outdated": "needs an update", "missing": "not installed",
                 "nested": "in the wrong folder", "no-game": "game folder not found"}
    inst = installed[ast["state"]] if ast else "game folder not found"
    if ast and ast.get("installed") and ast["state"] in ("current", "outdated"):
        inst += f" ({ast['installed']})"
    addon_line = (f"Add-on {inst}. Data saved {ago(time.time() - saved_at)}." if saved_at
                  else f"Add-on {inst}. No data yet: log in to the game, then type /waymark sync.")
    addon_line_html = f'{esc(addon_line)} <a style="color:#F2A93B" href="/addon">{"Manage" if ast and ast["state"] == "current" else "Fix it"}</a>'
    parts.append(f"""<div class="card small"><h2>Status</h2>
<div class="row"><span class="muted">Battle.net</span><span style="text-align:right">{esc(("Signed in as " + (bz.store.get("bnet_tag") or "your account")) if bz.signed_in() else "Not signed in")} · {esc(bz.region.upper())}</span></div>
<div class="row"><span class="muted">Game add-on</span><span style="text-align:right">{addon_line_html}</span></div>
<div class="row"><span class="muted">Waymark online</span><span style="text-align:right">{online_line(app)}</span></div>
{'<a class="ghost bnet" href="/switch">' + BNET_LOGO + '<span>Use a different Battle.net account</span></a><a class="ghost" href="/signout">Sign out of Battle.net</a>' if bz.signed_in() else ''}<a class="ghost" href="/online">Use on your phone anywhere (Waymark online)</a><a class="ghost" href="/phone">Use on your phone at home (Wi-Fi)</a><a class="ghost" href="/reset">Change keys or region</a></div>""")
    return page("Characters", "".join(parts))


def render_addon(app):
    root = app.wow_path
    st = wad.status(root) if root else {"state": "no-game", "bundled": wad.read_version(wad.bundled_dir() or ""), "stray": []}
    roots = wad.find_roots(root)
    parts = ['<h1>Waymark game add-on</h1>']
    note = app.addon_note
    app.addon_note = None
    if note:
        good = note.startswith("Installed")
        parts.append(f'<div class="card" style="border-color:{"#2C5A55" if good else "#7A3B2E"};background:{"#10201F" if good else "#22140F"}">'
                     f'<span class="{"tip" if good else "bad"}">{esc(note)}</span></div>')
    bundled = st.get("bundled") or "?"
    if st["state"] == "no-game":
        head = ('<h2 class="warn">World of Warcraft: Forever folder not found</h2>'
                '<p class="small">Choose the <b>World of Warcraft</b> folder, the one that contains <code>_forever_</code>.</p>')
    else:
        label = {"current": ('tip', f"Installed and up to date ({st['installed']})"),
                 "outdated": ('warn', f"Installed {st['installed']}, this app has {bundled}"),
                 "missing": ('warn', "Not installed yet"),
                 "nested": ('bad', "Installed in a folder inside itself, so the game can't load it")}[st["state"]]
        head = (f'<h2 class="{label[0]}">{esc(label[1])}</h2>'
                f'<div class="row small"><span class="muted">Game folder</span><span style="text-align:right;word-break:break-all">{esc(root)}</span></div>'
                f'<div class="row small"><span class="muted">Add-on folder</span><span style="text-align:right;word-break:break-all">{esc(st["target"])}</span></div>')
    btn = {"current": "Reinstall add-on", "outdated": f"Update add-on to {bundled}", "missing": f"Install add-on {bundled}",
           "nested": "Repair add-on"}.get(st["state"])
    action = (f'<form method="post" action="/addon/install"><button class="{"ghost" if st["state"] == "current" else "btn"}" type="submit">{esc(btn)}</button></form>'
              if btn else "")
    parts.append(f'<div class="card">{head}{action}'
                 '<p class="small muted" style="margin-bottom:0">Waymark installs the add-on automatically when it starts and updates it when a newer '
                 'Waymark comes with a newer add-on. Only the <code>WaymarkTowardsForever</code> folder is written. '
                 'If the game is open, type <code>/reload</code> after installing.</p></div>')
    if st.get("stray"):
        items = "".join(f"<li><code>{esc(d)}</code></li>" for d in st["stray"])
        parts.append('<div class="card small" style="border-color:#5A4417;background:#1E1A12"><h2 class="warn">Extra copy found</h2>'
                     f'These folders hold an unzipped copy of the add-on that the game ignores. You can delete them:<ol>{items}</ol></div>')
    others = [r for r in roots if not root or os.path.normcase(r) != os.path.normcase(root)]
    choose = ""
    if others:
        opts = "".join(f'<form method="post" action="/addon/folder" style="margin:0"><input type="hidden" name="path" value="{esc(r)}">'
                       f'<button class="ghost" type="submit">Use {esc(r)}</button></form>' for r in others)
        choose = f'<p class="small" style="margin-top:0">Also found on this PC:</p>{opts}'
    parts.append(f"""<div class="card"><h2>{"Choose" if st["state"] == "no-game" else "Change"} the game folder</h2>{choose}
<form method="post" action="/addon/pick"><button class="ghost" type="submit">Browse for the folder…</button></form>
<form method="post" action="/addon/folder"><label>Or paste the folder path</label>
<input name="path" placeholder="e.g. D:\\Games\\World of Warcraft">
<button class="ghost" type="submit" style="margin-top:6px">Use this folder</button></form></div>""")
    return page("Game add-on", "".join(parts), back="/")


def qr_svg(text):
    """Inline SVG QR code, or "" when the optional segno package isn't installed."""
    try:
        import segno
    except ImportError:
        return ""
    import io
    buf = io.BytesIO()
    segno.make(text, error="m").save(buf, kind="svg", scale=6, border=2, dark="#0B1020", light="#FFFFFF", xmldecl=False, svgns=True)
    return buf.getvalue().decode("utf-8")


def render_phone(phone_url, can_toggle):
    if phone_url:
        qr = qr_svg(phone_url)
        qr_block = (f'<div style="background:#fff;border-radius:12px;padding:8px;width:max-content;margin:8px auto">{qr}</div>'
                    '<p class="small muted" style="text-align:center">Scan with your phone camera.</p>') if qr else ""
        off = ('<form method="post" action="/phone"><input type="hidden" name="on" value="0">'
               '<button class="ghost" type="submit">Turn phone mode off</button></form>') if can_toggle else ""
        body = f"""<h1>Open Waymark on your phone</h1>
<div class="card">{qr_block}
<p class="small">Or type this address on a phone on the <b>same Wi-Fi</b>:</p>
<p><code style="word-break:break-all">{esc(phone_url)}</code></p>
<p class="small muted" style="margin-bottom:0">Anyone with this address on your Wi-Fi can see your characters, so keep it private.
If Windows asks about the firewall, allow <b>private networks</b> only. Do the Battle.net sign-in on this PC.</p></div>
<div class="card small"><h2>Waymark app for Android</h2>
<p style="margin-top:0">Open the Waymark app and tap <b>Scan the QR code</b>. The app remembers this PC, and the address stays the same when you restart Waymark.</p>
<p class="muted" style="margin-bottom:0">No app yet? Scan the QR code with the phone camera and tap <b>Get the Android app</b> on the page that opens.</p></div>
<form method="post" action="/phone"><input type="hidden" name="rekey" value="1">
<button class="ghost" type="submit">Make a new private address (phones must scan again)</button></form>{off}"""
    elif can_toggle:
        body = """<h1>Use Waymark on your phone</h1>
<div class="card"><p class="small" style="margin-top:0">Phone mode lets a phone on the same Wi-Fi open this app. It creates a private address with a key.</p>
<form method="post" action="/phone"><input type="hidden" name="on" value="1"><button class="btn" type="submit">Turn on phone mode</button></form>
<p class="small muted" style="margin-bottom:0">If Windows asks about the firewall, allow <b>private networks</b> only.</p></div>"""
    else:
        body = """<h1>Use Waymark on your phone</h1>
<div class="card small">Phone mode is off. Restart the app with <code>--phone</code> (or use <b>Phone mode</b> in the Waymark tray icon) and come back to this page.</div>"""
    return page("Phone", body, back="/")


def online_line(app):
    st = app.online.status()
    if st["linked"]:
        sent = f"last sent {ago(time.time() - st['lastSyncAt'])}" if st.get("lastSyncAt") else "nothing sent yet"
        warn = ' <span class="warn">(problem, see page)</span>' if st.get("lastError") else ""
        return f'Linked to {esc(st.get("battletag") or "your account")} · {esc(sent)}{warn} <a style="color:#F2A93B" href="/online">Manage</a>'
    return 'Not linked <a style="color:#F2A93B" href="/online">Link this PC</a>'


def render_online(app, note=None, error=None):
    on = app.online
    st = on.status()
    parts = ['<h1>Use Waymark anywhere</h1><p class="muted" style="margin-top:0">Link this PC to your Waymark online account. '
             'Every time you log out of the game, Waymark sends the add-on\'s data (gold, bags, location, quests) there, '
             'so your phone shows it on Wi-Fi <b>or mobile data</b>.</p>']
    if note:
        parts.append(f'<div class="card" style="border-color:#2C5A55;background:#10201F"><span class="tip">{esc(note)}</span></div>')
    if error:
        parts.append(f'<div class="card" style="border-color:#7A3B2E;background:#22140F"><span class="bad small">{esc(error)}</span></div>')
    if not st["server"]:
        parts.append("""<div class="card"><h2>Waymark online address</h2>
<p class="small muted" style="margin-top:0">Waymark online isn't built into this version yet. Paste the address from the Waymark Discord.</p>
<form method="post" action="/online/server"><input name="server" placeholder="https://api.example.com" autocomplete="off" required>
<button class="btn" type="submit">Save</button></form></div>""")
        return page("Waymark online", "".join(parts), back="/")
    if st["linked"]:
        sent = ago(time.time() - st["lastSyncAt"]) if st.get("lastSyncAt") else "not yet"
        err = (f'<div class="row"><span class="muted">Problem</span><span class="bad" style="text-align:right">{esc(st["lastError"])}</span></div>'
               if st.get("lastError") else "")
        path = on.find_file()
        file_line = esc(path) if path else "not found yet: log in to the game once with the add-on on, then log out"
        parts.append(f"""<div class="card"><h2>This PC is linked</h2>
<div class="row"><span class="muted">Account</span><b>{esc(st.get("battletag") or "your Battle.net account")}</b></div>
<div class="row"><span class="muted">This PC</span><span>{esc(st.get("deviceName"))}</span></div>
<div class="row"><span class="muted">Last sent</span><span style="text-align:right">{esc(sent)}{"<br><span class=muted>" + esc(st["lastCharacters"]) + "</span>" if st.get("lastCharacters") else ""}</span></div>{err}
<div class="row small"><span class="muted">Add-on file</span><span style="text-align:right;word-break:break-all">{file_line}</span></div>
<form method="post" action="/online/sync"><button class="ghost" type="submit">Send now</button></form></div>
<div class="card small"><h2>How it works</h2>Keep Waymark running (the pin next to the clock). When you log out of the game, reload,
or type <code>/waymark sync</code>, it sends the update within a few seconds. Waymark reads only the add-on's own file.</div>
<form method="post" action="/online/unlink"><button class="ghost" type="submit">Unlink this PC</button></form>
<p class="small muted">Server: <code>{esc(st["server"])}</code>. To remove this PC from your account too, use Link my PC in the phone app.</p>""")
        return page("Waymark online", "".join(parts), back="/", refresh=30)
    pair = on.pairing
    if pair and pair.get("status") in ("pending", "approved"):
        qr = qr_svg(pair["url"])
        qr_block = (f'<div style="background:#fff;border-radius:12px;padding:8px;width:max-content;margin:8px auto">{qr}</div>' if qr
                    else f'<p class="small">Open this on your phone: <code style="word-break:break-all">{esc(pair["url"])}</code></p>')
        parts.append(f"""<div class="card" id="pairCard"><h2>Scan with your phone</h2>{qr_block}
<p class="small" style="text-align:center">Waymark app &gt; menu &gt; <b>Link my PC</b> &gt; <b>Scan the QR code</b>.<br>
Or scan with the phone camera.</p>
<p class="small muted" style="text-align:center;margin-bottom:0">Your phone shows this code. Approve only if it matches:</p>
<div style="text-align:center;font:700 30px ui-monospace,Consolas,monospace;letter-spacing:2px;color:#F2A93B">{esc(pair["confirmCode"])}</div>
<p class="small muted" id="pairWait" style="text-align:center">Waiting for your phone&hellip;</p>
<div id="pairAsk" hidden><p style="text-align:center">Link this PC to <b id="pairTag"></b>?</p>
<form method="post" action="/online/pair/confirm"><button class="btn" type="submit">Yes, link this PC</button></form></div>
<form method="post" action="/online/pair/cancel"><button class="ghost" type="submit">Cancel</button></form></div>
<script>
(function poll() {{
  fetch("/online/pair/poll", {{cache: "no-store"}}).then(function (r) {{ return r.json(); }}).then(function (j) {{
    if (j.status === "approved") {{
      document.getElementById("pairWait").hidden = true; document.getElementById("pairAsk").hidden = false;
      document.getElementById("pairTag").textContent = j.battletag || "your Battle.net account"; return;
    }}
    if (j.status === "pending") return setTimeout(poll, 2000);
    location.href = "/online?error=" + encodeURIComponent(j.status === "denied" ? "Your phone said no. Try again if that was a mistake." :
      (j.error || "The QR code expired. Show a new one."));
  }}).catch(function () {{ setTimeout(poll, 4000); }});
}})();
</script>""")
        return page("Waymark online", "".join(parts), back="/")
    parts.append(f"""<div class="card"><h2>1. On your phone</h2><ol class="small">
<li>Open the <b>Waymark</b> app (Android) or <code>{esc(st["server"])}</code> in the phone browser (iPhone).</li>
<li>Choose <b>Use Waymark online</b> and sign in with Battle.net.</li></ol></div>
<div class="card"><h2>2. Link this PC</h2>
<form method="post" action="/online/pair/start"><button class="btn" type="submit">Show a QR code to scan</button></form>
<p class="small muted" style="margin:14px 0 4px">Or type the code from the phone (Link my PC &gt; Show a link code):</p>
<form method="post" action="/online/code"><input name="code" placeholder="WMF-7K3Q9P" autocomplete="off" autocapitalize="characters" required>
<button class="ghost" type="submit" style="margin-top:0">Link with this code</button></form>
<p class="small muted" style="margin-bottom:0">In game, <code>/waymark link WMF-7K3Q9P</code> works too.</p></div>
<p class="small muted">Server: <code>{esc(st["server"])}</code></p>""")
    return page("Waymark online", "".join(parts), back="/")


def render_character(app, key, d):
    s, p, a = d["summary"], d.get("profile") or {}, d.get("addon")
    now = time.time()
    out = []
    name = " ".join(x for x in (name_of(p.get("name")), name_of(p.get("surname"))) if x) or s.get("name")
    level = p.get("level") or (a or {}).get("level") or s.get("level")
    cls = name_of(p.get("character_class")) or (a or {}).get("className") or s.get("cls")
    race = name_of(p.get("race")) or (a or {}).get("raceName") or s.get("race")
    faction = name_of(p.get("faction")) or (a or {}).get("faction") or s.get("faction")
    ruleset = name_of(p.get("ruleset")) or name_of(p.get("realm")) or s.get("ruleset")
    guild = name_of(p.get("guild")) or (a or {}).get("guild")
    av_cls = "av h" if (faction or "").lower().startswith("horde") else "av"
    initials = "".join(w[0] for w in (name or "?").split()[:2]).upper()
    meta = " · ".join(x for x in (faction, f"{ruleset} ruleset" if ruleset else None, s.get("region"),
                                  f"&lt;{esc(guild)}&gt;" if guild else None) if x)
    # freshness
    last_login = p.get("last_login_timestamp")
    bn_line = ("not used for this character" if s["source"] == "addon" else
               (f"you last logged out {ago(now - last_login / 1000)}" if isinstance(last_login, (int, float))
                else ("checked just now" if p else "no data")))
    saved = d.get("addon_saved_at")
    ad_line = (f"updated {ago(now - saved)}" if (a and saved) else "not connected for this character")
    use_label = "This is your Waymark character" if app.store.get("active") == key else "Use this character with Waymark"
    out.append(f"""<div class="card"><div style="display:flex;gap:14px;align-items:center">
<span class="{av_cls}" style="width:60px;height:60px;border-radius:30px;font-size:20px">{esc(initials)}</span>
<div><h1 style="margin:0;font-size:22px">{esc(name)}</h1><div>Level {esc(level)} {esc(race)} {esc(cls)}</div>
<div class="small muted">{meta}</div></div></div>
<div style="border-top:1px solid #24304F;margin-top:12px;padding-top:10px" class="small">
<div><span class="dot" style="background:#8FB8F0"></span><b>Battle.net</b> · {esc(bn_line)}<br><span class="muted">Level, gear, talents, professions, stats. Updates after you log out.</span></div>
<div style="margin-top:8px"><span class="dot" style="background:{'#5CC8B8' if a else '#45537A'}"></span><b>Game addon</b> · {esc(ad_line)}<br>
<span class="muted">Gold, bags, location, quests, rested XP. Updates when you log out or type <code>/waymark sync</code>.</span></div>
<a class="ghost" href="/c/{esc(key)}?fresh=1">Refresh now</a>
<div class="muted" style="margin-top:8px;font-size:12px">This page reloads by itself every {PAGE_REFRESH_SECONDS} seconds.</div></div></div>""")
    for label, err in d.get("errors", []):
        out.append(error_block(label, err))
    # level and XP
    xp, xp_max, rested = (a or {}).get("xp"), (a or {}).get("xpMax"), (a or {}).get("rested")
    xp_html = ""
    if isinstance(xp, (int, float)) and xp_max:
        pct = round(xp / xp_max * 100)
        xp_html = (f'<div class="bar"><i style="width:{pct}%"></i></div><div class="small">{int(xp):,} / {int(xp_max):,} XP · '
                   f'{int(xp_max - xp):,} to level {int(level or 0) + 1}</div>')
        if rested:
            xp_html += f'<div class="small tip">Rested bonus: {int(rested):,} XP. Kills give double XP until it runs out.</div>'
    else:
        xp_html = '<div class="small muted">XP and rested XP come from the game addon.</div>'
    out.append(f'<div class="card"><h2>Level and experience <small>{"game addon" if a else "Battle.net"}</small></h2>'
               f'<div style="font-size:20px;font-weight:700">Level {esc(level)}</div>{xp_html}</div>')
    # gold
    m = money((a or {}).get("moneyCopper"))
    if m:
        out.append(f'<div class="card"><h2>Gold <small>game addon</small></h2><span class="gold">{m[0]}g</span> '
                   f'<span class="silver">{m[1]}s</span> <span class="copper">{m[2]}c</span>'
                   f'<div class="small muted" style="margin-top:6px">Bags: {esc((a or {}).get("freeBagSlots", "?"))} free slots</div></div>')
    else:
        out.append('<div class="card" style="border-style:dashed;background:transparent"><h2>Gold <small>needs the addon</small></h2>'
                   '<div class="small">Battle.net doesn\'t share gold. Install the free Waymark addon and type <code>/waymark sync</code> in game.</div></div>')
    # gear
    rows, ilvls = [], []
    eq_items = (d.get("equipment") or {}).get("equipped_items") or []
    addon_gear = {g.get("slot"): g for g in ((a or {}).get("gear") or [])}
    if eq_items:
        for it in eq_items:
            slot_type = ((it.get("slot") or {}).get("type") or "").lower()
            q = ((it.get("quality") or {}).get("type") or "COMMON").upper()
            ilvl = num(it.get("level"))
            if ilvl:
                ilvls.append(ilvl)
            dur = it.get("durability") or {}
            dur_txt = ""
            if isinstance(dur, dict) and dur.get("display_string"):
                dur_txt = dur["display_string"]
            rows.append((SLOT_NAMES.get(slot_type, name_of(it.get("slot")) or slot_type.title()), name_of(it.get("name")) or "Unknown item",
                         QUALITY.get(q, "#FFFFFF"), ilvl, dur_txt))
        src = "Battle.net"
    elif addon_gear:
        for g in addon_gear.values():
            q = ADDON_QUALITY.get(g.get("quality"), "COMMON")
            if g.get("ilvl"):
                ilvls.append(g["ilvl"])
            dur_txt = f"{g['dur']} / {g['durMax']}" if g.get("durMax") else ""
            rows.append((SLOT_NAMES.get(g.get("slot"), g.get("slot")), g.get("name") or f"Item {g.get('id')}",
                         QUALITY[q], g.get("ilvl"), dur_txt))
        src = "game addon"
    else:
        src = None
    if rows:
        avg = num(p.get("equipped_item_level")) or num(p.get("average_item_level")) or (round(sum(ilvls) / len(ilvls)) if ilvls else "?")
        dura = (a or {}).get("durabilityPct")
        low = (a or {}).get("durabilityLowest")
        dura_html = ""
        if dura is not None:
            col = "#F08C72" if (low or dura) < 30 else ("#FFC56B" if (low or dura) < 65 else "#5CC8B8")
            dura_html = (f'<div class="row"><span class="muted">Durability</span><span style="color:{col}">{dura}% overall'
                         f'{f" · lowest item {low}%" if low is not None else ""}</span></div>')
        body = "".join(f'<div class="row"><span class="muted" style="width:80px;flex:none">{esc(sl)}</span>'
                       f'<span style="flex:1;color:{c};font-weight:600">{esc(n)}</span>'
                       f'<span class="muted small" style="text-align:right">{"ilvl " + esc(il) if il else ""}'
                       f'{"<br>" + esc(du) if du else ""}</span></div>' for sl, n, c, il, du in rows)
        out.append(f'<div class="card"><h2>Gear <small>{src}</small></h2><div class="row"><span class="muted">Average item level</span>'
                   f'<b>{esc(avg)}</b></div>{dura_html}{body}</div>')
    # professions
    profs = []
    pr = d.get("professions") or {}
    for group in ("primaries", "secondaries"):
        for e in pr.get(group) or []:
            pname = name_of(e.get("profession"))
            tiers = e.get("tiers") or []
            rank, mx = (tiers[0].get("skill_points"), tiers[0].get("max_skill_points")) if tiers else (e.get("skill_points"), e.get("max_skill_points"))
            recipes = len((tiers[0] if tiers else e).get("known_recipes") or [])
            profs.append((pname, rank, mx, recipes, "Battle.net"))
    have = {(x[0] or "").lower() for x in profs}
    for e in (a or {}).get("professions") or []:
        if (e.get("name") or "").lower() not in have:
            profs.append((e.get("name"), e.get("rank"), e.get("max"), 0, "game addon"))
    if profs:
        body = ""
        for pname, rank, mx, recipes, src in profs:
            pct = round((rank or 0) / mx * 100) if mx else 0
            body += (f'<div style="margin:8px 0"><div style="display:flex;justify-content:space-between"><b>{esc(pname)}</b>'
                     f'<span class="muted small">{esc(rank)} / {esc(mx)}</span></div><div class="bar t"><i style="width:{pct}%"></i></div>'
                     f'<div class="muted" style="font-size:11px">{esc(src)}{f" · {recipes} recipes known" if recipes else ""}</div></div>')
        out.append(f'<div class="card"><h2>Professions</h2>{body}</div>')
    # talents
    sp = d.get("specializations") or {}
    groups = sp.get("specialization_groups") or []
    if groups:
        g = next((x for x in groups if x.get("is_active")), groups[0])
        body = ""
        for tree in g.get("specializations") or []:
            tname = name_of(tree.get("specialization_name")) or name_of(tree.get("specialization"))
            body += f'<div class="row"><b>{esc(tname)}</b><span class="muted">{esc(tree.get("spent_points", 0))} points</span></div>'
            for t in tree.get("talents") or []:
                tn = name_of(t.get("talent")) or name_of((t.get("spell_tooltip") or {}).get("spell"))
                body += f'<div class="row small"><span>{esc(tn)}</span><span class="muted">rank {esc(t.get("talent_rank", "?"))}</span></div>'
        out.append(f'<div class="card"><h2>Talents <small>Battle.net</small></h2>{body or "<span class=muted>No talents spent yet.</span>"}</div>')
    elif sp.get("specializations"):
        names = ", ".join(esc(name_of(x.get("specialization"))) for x in sp["specializations"])
        out.append(f'<div class="card"><h2>Talents <small>Battle.net</small></h2>{names}</div>')
    # stats
    st = d.get("statistics") or {}
    stat_rows = [("Health", num(st.get("health"))), (name_of(st.get("power_type")) or "Power", num(st.get("power"))),
                 ("Strength", num(st.get("strength"))), ("Agility", num(st.get("agility"))), ("Stamina", num(st.get("stamina"))),
                 ("Intellect", num(st.get("intellect"))), ("Spirit", num(st.get("spirit"))), ("Armor", num(st.get("armor")))]
    stat_rows = [x for x in stat_rows if x[1] is not None]
    if stat_rows:
        out.append('<div class="card"><h2>Stats <small>Battle.net</small></h2>' + "".join(
            f'<div class="row small"><span class="muted">{esc(n)}</span><span>{int(v):,}</span></div>' for n, v in stat_rows) + "</div>")
    # where and pet
    if a:
        loc = a.get("location") or {}
        pet = a.get("pet") or {}
        rows = [("Zone", ", ".join(x for x in (loc.get("zone"), loc.get("subzone")) if x) or None),
                ("Hearthstone", a.get("hearth")), ("Free bag slots", a.get("freeBagSlots")),
                ("Pet", ", ".join(str(x) for x in (pet.get("name"), pet.get("family"), f"level {pet['level']}" if pet.get("level") else None) if x) or None)]
        out.append('<div class="card"><h2>Where you are <small>game addon</small></h2>' + "".join(
            f'<div class="row small"><span class="muted">{esc(n)}</span><span style="text-align:right">{esc(v)}</span></div>'
            for n, v in rows if v not in (None, "")) + "</div>")
        quests = a.get("quests") or []
        if quests:
            done = sum(1 for q in quests if q.get("complete"))
            stuck = [q for q in quests if (q.get("minutesWithoutProgress") or 0) >= 30]
            body = f'<div class="small">{len(quests)} in your log · {done} ready to turn in · {len(stuck)} with no progress for 30+ min</div>'
            for q in sorted(quests, key=lambda q: (not q.get("complete"), -(q.get("minutesWithoutProgress") or 0)))[:8]:
                objs = q.get("objectives") or []
                prog = "; ".join(f"{o.get('have')}/{o.get('need')}" if o.get("need") else (o.get("text") or "") for o in objs if not o.get("done"))
                if q.get("complete"):
                    line, col = "Ready to turn in", "#5CC8B8"
                elif (q.get("minutesWithoutProgress") or 0) >= 30:
                    line, col = f"{prog} · no progress for {q['minutesWithoutProgress']} min", "#FFC56B"
                else:
                    line, col = prog or "In progress", "#A3AECB"
                body += f'<div class="row small" style="display:block"><b>{esc(q.get("title"))}</b><br><span style="color:{col}">{esc(line)}</span></div>'
            out.append(f'<div class="card"><h2>Quest log <small>game addon</small></h2>{body}</div>')
    elif s["source"] != "addon":
        out.append('<div class="card" style="border-style:dashed;background:transparent"><h2>Location, bags, pet and quests <small>needs the addon</small></h2>'
                   '<div class="small">Install the free Waymark addon, log in with this character and type <code>/waymark sync</code>.</div></div>')
    out.append('<div class="card small" style="border-color:#2C5A55;background:#10201F"><h2 class="tip">How live is this?</h2>'
               'Battle.net updates after you log out, which can take from a few minutes to about 40 minutes. The game addon updates '
               'the moment you log out or type <code>/waymark sync</code>, and this page picks it up within 30 seconds. WoW doesn\'t let '
               'addons send data while you play, so second-by-second updates aren\'t possible.</div>')
    out.append(f'<form method="post" action="/use"><input type="hidden" name="key" value="{esc(key)}">'
               f'<button class="btn" type="submit">{esc(use_label)}</button></form>')
    return page(name or "Character", "".join(out), back="/", refresh=PAGE_REFRESH_SECONDS)


# --------------------------------------------------------------------------
# Web server
# --------------------------------------------------------------------------
# 0.6 pages: plan, poetry book and verses, hotfixes, alerts, trade record, Safety Net
# --------------------------------------------------------------------------
def note_card(note, good=True):
    if not note:
        return ""
    return (f'<div class="card" style="border-color:{"#2C5A55" if good else "#7A3B2E"};background:{"#10201F" if good else "#22140F"}">'
            f'<span class="{"tip" if good else "bad"}">{esc(note)}</span></div>')


def tools_card():
    links = [("/plan", "Plan for tonight", "Quests, shopping list, map pins and notes. In the game at your next login."),
             ("/verses", "Poetry book", "Verses of Azeroth you found, and your own verses."),
             ("/hotfixes", "Hotfixes", "Blizzard's latest changes for your class, professions and zone."),
             ("/alerts", "Away alerts", "Rested XP full, letters, auctions and resets, on your phone."),
             ("/ledger", "Trade record", "Every trade, letter and sale. Export it for an appeal."),
             ("/safety", "Safety Net", "Backups of all add-on data after every session. Restore in one click.")] + wp.tools_links()
    rows = "".join(f'<a class="row" style="text-decoration:none;color:#E9EDF7" href="{h}"><span><b>{esc(t)}</b><br>'
                   f'<span class="small muted">{esc(d)}</span></span><span class="muted" style="font-size:20px">&#8250;</span></a>'
                   for h, t, d in links)
    return f'<div class="card"><h2>Your Waymark tools</h2>{rows}</div>'


def in_game_line(app):
    at = app.inbox_written_at()
    if app.inbox_note:
        return f'<p class="small bad">{esc(app.inbox_note)}</p>'
    if at:
        return (f'<p class="small muted">Sent to the game add-on {esc(ago(time.time() - at))}. The game reads it when you '
                'log in or type <code>/reload</code>.</p>')
    return '<p class="small warn">Not in the game yet: install the add-on (Status &gt; Game add-on), then log in.</p>'


def _chips(app, current, base):
    out = []
    for k, label in app.char_choices():
        on = k == current
        out.append(f'<a class="chip{"" if on else " off"}" style="text-decoration:none;margin:0 6px 6px 0;font-size:13px;padding:5px 10px" '
                   f'href="{base}?c={urllib.parse.quote(k)}">{esc(label)}</a>')
    return '<div style="display:flex;flex-wrap:wrap">' + "".join(out) + "</div>"


def _remove_btn(who, section, eid):
    return (f'<form method="post" action="/plan/remove" style="margin:0"><input type="hidden" name="c" value="{esc(who)}">'
            f'<input type="hidden" name="section" value="{esc(section)}"><input type="hidden" name="id" value="{esc(eid)}">'
            '<button type="submit" aria-label="Remove" style="background:none;border:0;color:#A3AECB;font-size:18px;cursor:pointer">&#215;</button></form>')


def chain_note(e, picked_up):
    """Quest chains line under a planned quest: can you take it, where it starts, the step."""
    if not e:
        return ""
    bits = []
    if e.get("chain") and e.get("total"):
        bits.append(f'step {e.get("step")} of {e.get("total")} in {e.get("chain")}')
    if not picked_up:
        if e.get("status") in ("locked", "notforyou") and e.get("why"):
            bits.append("not yet: " + e["why"])
            if (e.get("needs") or {}).get("start"):
                bits.append(f'{e["needs"].get("title")} starts at {e["needs"]["start"]}')
        elif e.get("status") == "available" and e.get("start"):
            bits.append("starts at " + e["start"])
    return (" · " + " · ".join(bits)) if bits else ""


def render_chains_card(who, chains, planned):
    """Your quest chains (from the add-on) with a button to put the next step on the plan."""
    have = {str(q.get("questID")) for q in planned if q.get("questID")} | {(q.get("title") or "").lower() for q in planned}
    rows = []
    for e in chains:
        if e.get("planned") or not e.get("chain"):
            continue
        nx = e.get("next") or {}
        line = f'{esc(e.get("chain"))}: step {esc(e.get("step"))} of {esc(e.get("total"))} ({esc(e.get("title"))})'
        sub = ""
        add = ""
        if nx.get("title"):
            sub = f'next: {esc(nx["title"])}' + (f' · starts at {esc(nx["start"])}' if nx.get("start") else "") + \
                  (f' · from level {esc(nx["min"])}' if nx.get("min") else "")
            if str(nx.get("id")) not in have and nx["title"].lower() not in have:
                add = (f'<form method="post" action="/plan/add" style="margin:0"><input type="hidden" name="c" value="{esc(who)}">'
                       f'<input type="hidden" name="section" value="quests"><input type="hidden" name="title" value="{esc(nx["title"])}">'
                       f'<input type="hidden" name="questID" value="{esc(nx.get("id"))}">'
                       '<button class="ghost" type="submit" style="margin:0;padding:4px 10px">Plan it</button></form>')
        for m in e.get("party") or []:
            sub += f'<br>{esc(m.get("name"))}: step {esc(m.get("step"))}/{esc(m.get("total"))} {esc(m.get("quest"))} - {esc(m.get("status"))}'
        rows.append(f'<div class="row small"><span>{line}<br><span class="muted">{sub}</span></span>{add}</div>')
    if not rows:
        return ""
    return (f'<div class="card"><h2>Quest chains <small>{len(rows)}</small></h2>'
            '<p class="small muted" style="margin-top:0">From your quest log at your last save. "Plan it" puts the next step on '
            'tonight\'s plan; in game it gets a map pin.</p>' + "".join(rows) + "</div>")


def render_plan(app, who, note=None, error=None):
    choices = app.char_choices()
    if who not in [k for k, _ in choices]:
        who = choices[0][0]
    payload, _, _ = app.save_file()
    done = payload.get("planDone") or {}
    addon_c = next((c for c in payload.get("characters", []) if wf.first_name(c.get("name")) == who), None)
    p = app.plan.for_char(who)
    parts = ['<h1>Plan for tonight</h1><p class="muted" style="margin-top:0">Pick quests, build a shopping list, drop map pins and '
             'write notes. Waymark puts them in the game: the Login Brief shows them, pins appear on the world map, and items tick '
             'themselves off when they are in your bags.</p>', note_card(note), note_card(error, False), _chips(app, who, "/plan"),
             in_game_line(app)]
    # quests
    log = {q.get("id"): q for q in ((addon_c or {}).get("quests") or [])}
    chains = (addon_c or {}).get("chains") or []
    by_plan = {e.get("planned"): e for e in chains if e.get("planned")}
    rows = []
    for q in p["quests"]:
        lq = log.get(q.get("questID"))
        st = "done" if q.get("id") in done else ("ready to turn in" if lq and lq.get("complete") else
                                                  "in the quest log" if lq else "not picked up yet")
        ce = by_plan.get(q.get("id"))
        st += chain_note(ce, lq is not None or q.get("id") in done)
        rows.append(f'<div class="row small"><span>{esc(q.get("title"))}<br><span class="muted">{esc(st)}'
                    f'{(" · " + esc(q.get("note"))) if q.get("note") else ""}</span></span>{_remove_btn(who, "quests", q["id"])}</div>')
    opts = "".join(f'<option value="{esc(q.get("id"))}|{esc(q.get("title"))}">{esc(q.get("title"))}</option>'
                   for q in ((addon_c or {}).get("quests") or []) if not q.get("complete"))
    pick = (f'<label>From {esc(addon_c.get("name"))}\'s quest log</label><select name="from_log"><option value="">Choose…</option>{opts}</select>'
            if opts else "")
    parts.append(f'''<div class="card"><h2>Quests <small>{len(p["quests"])}</small></h2>{"".join(rows) or '<p class="small muted">No quests picked yet.</p>'}
<form method="post" action="/plan/add"><input type="hidden" name="c" value="{esc(who)}"><input type="hidden" name="section" value="quests">
{pick}<label>{"Or type" if opts else "Type"} a quest to pick up</label><input name="title" placeholder="e.g. The Defias Brotherhood" maxlength="80">
<label>Note (optional)</label><input name="note" placeholder="e.g. with Ana, after the Deadmines" maxlength="120">
<button class="ghost" type="submit" style="margin-top:0">Add quest</button></form></div>''')
    parts.append(render_chains_card(who, chains, p["quests"]))
    # shopping
    done_tag = ' <span class="tip">done</span>'
    rows = [f'<div class="row small"><span>{esc(s.get("name"))} &#215; {esc(s.get("count"))}'
            f'{done_tag if s.get("id") in done else ""}</span>{_remove_btn(who, "shopping", s["id"])}</div>'
            for s in p["shopping"]]
    parts.append(f'''<div class="card"><h2>Shopping list <small>{len(p["shopping"])}</small></h2>{"".join(rows) or '<p class="small muted">Nothing to buy yet.</p>'}
<form method="post" action="/plan/add"><input type="hidden" name="c" value="{esc(who)}"><input type="hidden" name="section" value="shopping">
<label>Item, exactly as the game names it</label><input name="name" placeholder="e.g. Linen Cloth" maxlength="60" required>
<label>How many</label><input name="count" type="number" min="1" max="1000" value="1">
<button class="ghost" type="submit" style="margin-top:0">Add to the list</button></form></div>''')
    # pins
    rows = []
    for pin in p["pins"]:
        when = time.strftime("%a %H:%M", time.localtime(pin["at"])) if pin.get("at") else ""
        rows.append(f'<div class="row small"><span>{esc(pin.get("label"))}<br><span class="muted">{esc(pin.get("zone") or "map " + str(pin.get("mapID")))} '
                    f'{round(pin.get("x", 0) * 100, 1)}, {round(pin.get("y", 0) * 100, 1)}{(" · " + esc(when)) if when else ""}</span></span>'
                    f'{_remove_btn(who, "pins", pin["id"])}</div>')
    for gp in payload.get("pins") or []:
        if wf.first_name(gp.get("char")) == who:
            rows.append(f'<div class="row small"><span>{esc(gp.get("label"))}<br><span class="muted">dropped in game · {esc(gp.get("zone"))} '
                        f'{round((gp.get("x") or 0) * 100, 1)}, {round((gp.get("y") or 0) * 100, 1)}</span></span></div>')
    zones = "".join(f'<option>{esc(z)}</option>' for z in sorted(wf.ZONES))
    here = ""
    if addon_c and (addon_c.get("location") or {}).get("x") is not None:
        loc = addon_c["location"]
        here = (f'<label style="display:flex;gap:8px;align-items:center;font-weight:400"><input type="checkbox" name="here" value="1" style="width:auto;min-height:0;margin:0">'
                f'Where {esc(addon_c.get("name"))} logged out ({esc(loc.get("zone"))} {round(loc["x"] * 100, 1)}, {round(loc["y"] * 100, 1)})</label>')
    parts.append(f'''<div class="card"><h2>Map pins <small>{len(rows)}</small></h2>{"".join(rows) or '<p class="small muted">No pins yet.</p>'}
<form method="post" action="/plan/add"><input type="hidden" name="c" value="{esc(who)}"><input type="hidden" name="section" value="pins">
<label>What happens there</label><input name="label" placeholder="e.g. Meet Ana here" maxlength="60" required>
{here}<label>Zone</label><select name="zone"><option value="">Choose…</option>{zones}</select>
<label>Map position (as coordinate add-ons show it)</label><input name="pos" placeholder="e.g. 45.2, 61.3">
<label>Time (optional)</label><div style="display:flex;gap:8px"><select name="day" style="flex:1"><option value="0">Today</option><option value="1">Tomorrow</option><option value="2">In 2 days</option></select>
<input name="time" type="time" style="flex:1"></div>
<button class="ghost" type="submit" style="margin-top:0">Drop the pin</button></form>
<p class="small muted" style="margin-bottom:0">In game, <code>/waymark pin meet here</code> drops a pin where you stand.</p></div>''')
    # notes
    rows = [f'<div class="row small"><span>{esc(n.get("text"))}</span>{_remove_btn(who, "notes", n["id"])}</div>' for n in p["notes"]]
    parts.append(f'''<div class="card"><h2>Notes <small>{len(p["notes"])}</small></h2>{"".join(rows) or '<p class="small muted">No notes yet.</p>'}
<form method="post" action="/plan/add"><input type="hidden" name="c" value="{esc(who)}"><input type="hidden" name="section" value="notes">
<input name="text" placeholder="e.g. Repair before the Deadmines" maxlength="200" required>
<button class="ghost" type="submit" style="margin-top:0">Add note</button></form></div>''')
    if done:
        parts.append('<form method="post" action="/plan/clear"><button class="ghost" type="submit">Clear everything you finished in game</button></form>')
    return page("Plan", "".join(parts), back="/")


def _verse_html(v, found=None, author=None):
    text = esc(v.get("text") or "").replace("\n", "<br>")
    meta = []
    if v.get("kind") == "place":
        meta.append(" · ".join(x for x in (v.get("zone"), v.get("subzone")) if x))
    elif v.get("kind") == "campfire":
        meta.append("at a campfire")
    else:
        meta.append("riddle · " + (v.get("zone") or ""))
    if found:
        meta.append(f"found {time.strftime('%d %b %Y', time.localtime(found.get('t') or 0))}"
                    + (f" by {found.get('char')}" if found.get("char") else ""))
    by = "sample verse" if v.get("sample") else (author or "")
    reveal = (f'<p class="small tip" style="margin:8px 0 0">{esc(v.get("reveal")).replace(" / ", "<br>")}</p>'
              if v.get("kind") == "riddle" and found and v.get("reveal") else "")
    sign = f'<p class="small muted" style="margin:8px 0 0;text-align:right">— {esc(by)}</p>' if by else ""
    return (f'<div class="card" style="background:#1E1912;border-color:#5A4A2E"><h2 style="color:#FFDB8C">{esc(v.get("title") or "Untitled")}'
            f'<small>{esc(" · ".join(m for m in meta if m))}</small></h2>'
            f'<p style="font-family:Georgia,serif;font-size:16px;line-height:1.6;margin:0">{text}</p>{reveal}{sign}</div>')


def book_data(app):
    vd = app.verses.load()
    mine = [dict(v) for v in vd.get("list") or []]
    samples = [] if vd.get("replaceSamples") else wf.sample_verses(wad.bundled_dir() or app.addon_dir())
    payload, _, _ = app.save_file()
    found = (payload.get("verses") or {}).get("found") or {}
    return vd, mine + samples, found


def render_verses(app, note=None, error=None, tab="book"):
    vd, allv, found = book_data(app)
    author = vd.get("author")
    parts = ['<h1>Verses of Azeroth</h1>', note_card(note), note_card(error, False),
             '<div style="display:flex;gap:8px;margin-bottom:12px">'
             f'<a class="chip{"" if tab == "book" else " off"}" style="text-decoration:none;padding:6px 12px" href="/verses">Poetry book</a>'
             f'<a class="chip{"" if tab == "write" else " off"}" style="text-decoration:none;padding:6px 12px" href="/verses?tab=write">Write verses</a></div>']
    if tab == "book":
        got = [v for v in allv if v.get("id") in found]
        parts.append(f'<p class="muted" style="margin-top:0">{len(got)} of {len(allv)} verses found. They open in the game when you '
                     'discover a place, sit at a campfire, or solve a riddle by walking to its hidden spot.</p>')
        for v in sorted(got, key=lambda v: -(found[v["id"]].get("t") or 0)):
            parts.append(_verse_html(v, found[v["id"]], author))
        waiting = [v for v in allv if v.get("id") not in found]
        if waiting:
            rows = []
            for v in waiting:
                if v.get("kind") == "riddle":
                    rows.append(f'<div class="row small"><span><b>{esc(v.get("title"))}</b> · riddle in {esc(v.get("zone"))}<br>'
                                f'<span class="muted" style="font-family:Georgia,serif">{esc(v.get("text")).replace(chr(10), "<br>")}</span></span></div>')
                elif v.get("kind") == "place":
                    rows.append(f'<div class="row small"><span>A verse waits in {esc(v.get("zone"))}</span></div>')
                else:
                    rows.append('<div class="row small"><span>A verse waits by a campfire</span></div>')
            parts.append(f'<div class="card"><h2>Still to find <small>{len(waiting)}</small></h2>{"".join(rows)}</div>')
        if vd.get("credit"):
            link = (f'<a style="color:#F2A93B" href="{esc(vd["creditUrl"])}" target="_blank" rel="noopener">{esc(vd["credit"])}</a>'
                    if vd.get("creditUrl") else esc(vd["credit"]))
            parts.append(f'<p class="small muted" style="text-align:center">{link}</p>')
        return page("Poetry book", "".join(parts), back="/")
    # write
    rows = "".join(f'<div class="row small"><span><b>{esc(v.get("title") or "Untitled")}</b> · {esc(v.get("kind"))}'
                   f'{(" · " + esc(v.get("zone"))) if v.get("zone") else ""}{(" / " + esc(v.get("subzone"))) if v.get("subzone") else ""}</span>'
                   f'<form method="post" action="/verses/remove" style="margin:0"><input type="hidden" name="id" value="{esc(v["id"])}">'
                   '<button type="submit" style="background:none;border:0;color:#A3AECB;font-size:18px;cursor:pointer">&#215;</button></form></div>'
                   for v in vd.get("list") or [])
    zones = "".join(f'<option>{esc(z)}</option>' for z in sorted(wf.ZONES))
    payload, _, _ = app.save_file()
    here_opts = "".join(f'<option value="{esc(c.get("key"))}">{esc(c.get("name"))}: {esc((c.get("location") or {}).get("zone"))} '
                        f'{round(((c.get("location") or {}).get("x") or 0) * 100, 1)}, {round(((c.get("location") or {}).get("y") or 0) * 100, 1)}</option>'
                        for c in payload.get("characters", []) if (c.get("location") or {}).get("x") is not None)
    parts.append(f'''<div class="card"><h2>Your verses <small>{len(vd.get("list") or [])}</small></h2>{rows or '<p class="small muted">None yet. Until you add yours, players see the sample verses.</p>'}</div>
<div class="card"><h2>Write a verse</h2>
<form method="post" action="/verses/add">
<label>When it opens</label><select name="kind"><option value="place">When a player first reaches a place</option>
<option value="campfire">When a player sits at a campfire</option><option value="riddle">A riddle that leads to a hidden spot</option></select>
<label>Title</label><input name="title" maxlength="60" placeholder="e.g. Goldshire, first evening">
<label>The verse (one line per line, up to 10 lines)</label>
<textarea name="text" rows="6" maxlength="1200" style="width:100%;border-radius:12px;border:1px solid #33406A;background:#0E1528;color:#E9EDF7;padding:10px;font:15px/1.5 Georgia,serif;margin:4px 0 12px" required></textarea>
<label>Zone (places and riddles), exactly as the game shows it</label><input name="zone" list="zones" maxlength="40" placeholder="e.g. Westfall"><datalist id="zones">{zones}</datalist>
<label>Subzone (optional, places only)</label><input name="subzone" maxlength="40" placeholder="e.g. Sentinel Hill">
<label>Riddles: the hidden spot</label>
{f'<select name="here"><option value="">Type the position below</option>{here_opts}</select>' if here_opts else ''}
<input name="pos" placeholder="map position, e.g. 30.6, 86.0">
<label>Riddles: how close the player must get (in % of the map, 1 to 10)</label><input name="radius" type="number" min="0.5" max="10" step="0.5" value="2">
<label>Riddles: what the player reads when they find it</label><input name="reveal" maxlength="300" placeholder="e.g. You found the lighthouse…">
<button class="btn" type="submit">Save the verse</button></form>
<p class="small muted" style="margin-bottom:0">Your verses reach the game at the next login or <code>/reload</code>. They live in the add-on's files,
so anyone who opens those files can read them (Blizzard requires add-on code to be readable); in the game they are only shown, never shared.</p></div>
<div class="card"><h2>Book settings</h2><form method="post" action="/verses/settings">
<label>Your name under each verse</label><input name="author" maxlength="40" value="{esc(vd.get("author"))}" placeholder="e.g. Victor">
<label style="display:flex;gap:8px;align-items:center;font-weight:400"><input type="checkbox" name="replace" value="1" style="width:auto;min-height:0;margin:0" {"checked" if vd.get("replaceSamples") else ""}>
Hide the sample verses (use only mine)</label>
<label>Credit line in the app's poetry book (never shown in the game)</label><input name="credit" maxlength="80" value="{esc(vd.get("credit"))}" placeholder="e.g. More poems at Words &amp; Worlds">
<label>Link for the credit (https only)</label><input name="credit_url" maxlength="200" value="{esc(vd.get("creditUrl"))}" placeholder="https://…">
<button class="ghost" type="submit" style="margin-top:0">Save settings</button></form></div>''')
    return page("Write verses", "".join(parts), back="/verses")


def render_hotfixes(app, note=None):
    hf = app.hotfixes.load()
    payload, _, _ = app.save_file()
    chars = payload.get("characters") or []
    parts = ['<h1>Hotfixes</h1><p class="muted" style="margin-top:0">From Blizzard\'s "WoW: Forever Hotfixes" notes, last 3 weeks. '
             'Lines that touch one of your characters (class, profession or last zone) are marked and also open in the game\'s Login Brief.</p>',
             note_card(note), note_card(app.hotfixes.error, False)]
    fetched = hf.get("fetchedAt")
    parts.append(f'<div class="card small"><div class="row"><span class="muted">Last checked</span><span>{esc(ago(time.time() - fetched) if fetched else "never")}</span></div>'
                 f'<div class="row"><span class="muted">Source</span><span style="word-break:break-all;text-align:right">{esc(hf.get("url") or wf.HOTFIX_ARTICLE.format(locale=wf.HOTFIX_LOCALE.get(app.bz.region, "en-us")))}</span></div>'
                 '<form method="post" action="/hotfixes/refresh"><button class="ghost" type="submit">Check now</button></form></div>')

    def for_whom(h):
        who = []
        for c in chars:
            profs = {p.get("name") for p in c.get("professions") or []}
            if (c.get("class") in (h.get("classes") or []) or profs & set(h.get("professions") or [])
                    or (c.get("location") or {}).get("zone") in (h.get("zones") or [])):
                who.append(c.get("name"))
        return who
    by_date = {}
    for h in hf.get("items") or []:
        by_date.setdefault(h.get("date"), []).append(h)
    for date, items in by_date.items():
        rows = []
        for h in items:
            who = for_whom(h)
            chip = (' <span class="chip">' + esc(", ".join(who)) + "</span>") if who else ""
            rows.append(f'<div class="row small"><span>{"<b>" if who else ""}{esc(h.get("text"))}{"</b>" if who else ""}<br>'
                        f'<span class="muted">{esc(h.get("category") or "")}</span>{chip}</span></div>')
        parts.append(f'<div class="card"><h2>{esc(date)} <small>{len(items)}</small></h2>{"".join(rows)}</div>')
    if not hf.get("items"):
        parts.append('<div class="card small muted">No hotfixes loaded yet. Waymark checks every 3 hours while it runs.</div>')
    parts.append(f'''<div class="card small"><h2>If Blizzard starts a new hotfix article</h2>
<form method="post" action="/hotfixes/url"><input name="url" placeholder="https://news.blizzard.com/en-gb/article/…" value="{esc(app.store.get("hotfix_url") or "")}">
<button class="ghost" type="submit" style="margin-top:0">Use this address</button></form></div>''')
    return page("Hotfixes", "".join(parts), back="/")


def render_alerts(app):
    alerts = app.alerts()
    rows = "".join(f'<div class="row small"><span><b>{esc(a["title"])}</b><br><span class="muted">{esc(a["text"])}</span></span>'
                   f'<span style="white-space:nowrap">{esc(time.strftime("%a %H:%M", time.localtime(a["at"])))}</span></div>' for a in alerts)
    return page("Away alerts", f'''<h1>Away alerts</h1>
<p class="muted" style="margin-top:0">What Waymark can predict from your last save: an alt's rested XP is full, a letter or auction gold has
arrived, an auction is about to end, a raid you're saved to resets tomorrow, a pin's time is close.</p>
<div class="card"><h2>Coming up <small>{len(alerts)}</small></h2>{rows or '<p class="small muted">Nothing to warn about yet. Log out of the game (or /waymark sync) so Waymark sees your latest save.</p>'}</div>
<div class="card small"><h2>On your phone</h2>
<p style="margin-top:0">The Waymark app for Android keeps these alerts and shows them at the right time, even when you're away from home
and the PC is off. It updates them each time it opens this PC's Waymark on your Wi-Fi.</p>
<p class="muted" style="margin-bottom:0">They are predictions from your last save: if you play in between (open the mailbox, cancel an
auction), the phone learns it the next time it connects. World buff and boss timers need Waymark online (later).</p></div>''', back="/")


def render_ledger(app):
    entries = app.ledger()
    rows = []
    for e in reversed(entries[-100:]):
        gm, gi = wf._side(e.get("gave"))
        rm, ri = wf._side(e.get("got"))

        def amt(m, i):
            m = money(m)
            s = " ".join(x for x in ((f"{m[0]}g {m[1]}s {m[2]}c" if m and any(m) else ""), i) if x)
            return s or "nothing"
        rows.append(f'<div class="row small"><span><b>{esc(wf.KIND_LABEL.get(e.get("kind"), e.get("kind")))}</b>'
                    f'{(" with " + esc(e.get("partner"))) if e.get("partner") else ""}{(" · " + esc(e.get("item"))) if e.get("item") else ""}<br>'
                    f'<span class="muted">gave {esc(amt(gm, gi))} · got {esc(amt(rm, ri))}</span></span>'
                    f'<span class="muted" style="white-space:nowrap;text-align:right">{esc(time.strftime("%d %b %H:%M", time.localtime(e.get("t") or 0)))}'
                    f'<br>{esc(e.get("char") or "")}</span></div>')
    return page("Trade record", f'''<h1>Trade record</h1>
<p class="muted" style="margin-top:0">Trade Shield keeps a clean record of your own trades, letters and sales. If Blizzard ever puts an
economy hold on your account, this export helps you explain where your gold came from in an appeal.</p>
<div class="card"><h2>Export <small>{len(entries)} records</small></h2>
<a class="btn" href="/ledger.csv">Download as a spreadsheet (CSV)</a><a class="ghost" href="/ledger.json">Download as JSON</a>
<p class="small muted" style="margin-bottom:0">Kept on this PC only ({esc(wf.LEDGER_PATH)}); never sent to Waymark online. It includes the
names of the players you traded or wrote with, and nothing else about them.</p></div>
<div class="card"><h2>Latest <small>{min(100, len(entries))}</small></h2>{"".join(rows) or '<p class="small muted">Nothing recorded yet. Trades, letters and sales show up after your next save.</p>'}</div>''', back="/")


def render_safety(app, note=None, error=None):
    root = app.wow_path
    backs = ws.list_backups()
    w = app.safety
    rows = "".join(f'<div class="row small"><span>{esc(time.strftime("%a %d %b %Y, %H:%M", time.localtime(b["at"])))}<br>'
                   f'<span class="muted">{esc(b["kind"])} · {round(b["size"] / 1048576, 1)} MB</span></span>'
                   f'<form method="post" action="/safety/restore" style="margin:0"><input type="hidden" name="name" value="{esc(b["name"])}">'
                   f'<button class="chip" type="submit" style="border:0;cursor:pointer;padding:6px 10px">Restore</button></form></div>' for b in backs[:15])
    return page("Safety Net", f'''<h1>Safety Net</h1>
<p class="muted" style="margin-top:0">After every play session Waymark backs up the game's <code>WTF</code> folder: the data of all your add-ons,
key bindings, macros and interface layout. Restore any backup in one click, or move everything to a new PC.</p>
{note_card(note)}{note_card(error, False)}{note_card(w.last_error, False)}
<div class="card small"><div class="row"><span class="muted">Game folder</span><span style="word-break:break-all;text-align:right">{esc(root or "not chosen yet")}</span></div>
<div class="row"><span class="muted">Backups</span><span>{len(backs)} · the last {ws.KEEP_AUTO} automatic ones are kept</span></div>
<div class="row"><span class="muted">Kept in</span><span style="word-break:break-all;text-align:right">{esc(ws.BACKUP_DIR)}</span></div>
<form method="post" action="/safety/backup"><button class="btn" type="submit">Back up now</button></form>
<form method="post" action="/safety/open"><button class="ghost" type="submit">Open the backups folder</button></form></div>
<div class="card"><h2>Restore</h2><p class="small" style="margin-top:0">Close World of Warcraft first. Your current settings are kept as
<code>WTF-before-restore-&lt;date&gt;</code>, so you can go back.</p>{rows or '<p class="small muted">No backups yet. The first one is made a minute after you log out of the game.</p>'}</div>
<div class="card"><h2>Move to a new PC</h2>
<form method="post" action="/safety/export"><button class="ghost" type="submit" style="margin-top:0">Make a "move to new PC" file</button></form>
<p class="small muted">One zip with your settings, all your add-ons and your Waymark plan and verses, saved in Documents. Your Battle.net
keys and sign-in are not included: sign in again on the new PC.</p>
<form method="post" action="/safety/import"><button class="ghost" type="submit">Bring settings from another PC…</button></form></div>''', back="/")


def parse_pos(text):
    """ "45.2, 61.3" or "45.2 61.3" -> (45.2, 61.3) """
    nums = re.findall(r"\d+(?:[.,]\d+)?", (text or "").replace(", ", " ").replace(";", " "))
    if len(nums) < 2:
        raise wf.PlanError("Type the map position like 45.2, 61.3.")
    return float(nums[0].replace(",", ".")), float(nums[1].replace(",", "."))


def plan_entry_from_form(app, section, f, who):
    if section == "quests":
        e = {"title": f.get("title"), "note": f.get("note")}
        if str(f.get("questID") or "").strip().isdigit():
            e["questID"] = f["questID"].strip()
        if f.get("from_log") and not (f.get("title") or "").strip():
            qid, _, title = f["from_log"].partition("|")
            e.update(questID=qid, title=title)
        return e
    if section == "shopping":
        return {"name": f.get("name"), "count": f.get("count")}
    if section == "notes":
        return {"text": f.get("text")}
    if section == "pins":
        e = {"label": f.get("label"), "zone": f.get("zone")}
        if f.get("here") == "1":
            c = next((c for c in app.addon()[0] if wf.first_name(c.get("name")) == who), None)
            loc = (c or {}).get("location") or {}
            if loc.get("x") is None:
                raise wf.PlanError("Waymark doesn't know where that character logged out.")
            e.update(x=loc["x"], y=loc["y"], mapID=loc.get("mapID"), zone=loc.get("zone"))
        else:
            e["x"], e["y"] = parse_pos(f.get("pos"))
        t = (f.get("time") or "").strip()
        if t:
            m = re.fullmatch(r"(\d{1,2}):(\d{2})", t)
            if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
                raise wf.PlanError("Type the time like 21:00.")
            day = max(0, min(2, int(f.get("day") or 0)))
            lt = time.localtime()
            e["at"] = int(time.mktime((lt.tm_year, lt.tm_mon, lt.tm_mday + day, int(m.group(1)), int(m.group(2)), 0, 0, 0, -1)))
        return e
    raise wf.PlanError("Unknown list.")


def _phone_people(social):
    keep = ("class", "level", "guild", "note", "count", "last", "lastPlace", "places", "gave", "endorsedMe")
    players = sorted((social.get("players") or {}).items(), key=lambda kv: -(kv[1].get("last") or 0))[:500]
    return {"players": {n: {k: p.get(k) for k in keep} for n, p in players},
            "runs": (social.get("runs") or [])[-200:]}


def phone_bundle(app):
    """What the Android app keeps for when it's away from home Wi-Fi."""
    payload, _, _ = app.save_file()
    vd, allv, found = book_data(app)
    book = [dict(v, found=found[v["id"]]) for v in allv if v.get("id") in found]
    book.sort(key=lambda v: -(v["found"].get("t") or 0))
    return {
        "generatedAt": int(time.time()), "pcVersion": VERSION,
        "alerts": app.alerts(),
        "plan": app.plan.load(), "done": payload.get("planDone") or {},
        # 0.7: People Book to search away from home (stays on your phone), crew sessions
        "people": _phone_people(app.social()),
        "crew": wsoc.crew_view(app.social(), app.social_store.load()),
        "choices": app.char_choices(), "zones": sorted(wf.ZONES),
        "book": {"found": book, "total": len(allv), "author": vd.get("author"),
                 "credit": vd.get("credit"), "creditUrl": vd.get("creditUrl")},
    }


# --------------------------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    app = None
    redirect_uri = None
    access_key = None   # needed for requests from other devices (phone mode)
    phone_url = None    # the private address for phones, when phone mode is on
    phone_toggle = None # set by the Windows app (waymark_app.py) to switch phone mode on/off
    states = {}

    def log_message(self, fmt, *args):  # quiet
        pass

    def _local(self):
        return self.client_address[0] in ("127.0.0.1", "::1")

    def _allowed(self, q):
        if self._local():
            return True
        if not self.access_key:
            return False
        if q.get("k") == self.access_key:
            return True
        cookie = self.headers.get("Cookie") or ""
        return f"wmk={self.access_key}" in cookie

    def _same_site_post(self):
        """True for forms posted by this app's own pages, false for other websites."""
        site = (self.headers.get("Sec-Fetch-Site") or "").lower()
        if site in ("same-origin", "none"):
            return True
        if site in ("cross-site", "same-site"):
            return False
        origin = self.headers.get("Origin")
        if not origin or origin == "null":
            return True   # older browsers without Sec-Fetch-Site; the access key still protects phone mode
        o = urllib.parse.urlsplit(origin)
        port = self.server.server_address[1]
        allowed = {self.headers.get("Host"), f"localhost:{port}", f"127.0.0.1:{port}"}
        return o.netloc in allowed

    def _phone_extras(self, body):
        """Adds the Android bits to pages a phone sees: 'Change PC' inside the Waymark app,
        'Open in the Waymark app' and 'Get the Android app' in Android browsers."""
        if self._local() or "</footer>" not in body:
            return body
        ua = self.headers.get("User-Agent") or ""
        if "WaymarkApp/" in ua:
            link = (f'<p style="margin-top:10px"><a style="color:#F2A93B" href="{ASSETS_ORIGIN}/start.html#connect">Change PC</a>'
                    f' · <a style="color:#F2A93B" href="{ASSETS_ORIGIN}/start.html#about">About the app</a></p>')
            return body.replace("</footer>", link + "</footer>", 1)
        if "Android" not in ua or urllib.parse.urlsplit(self.path).path != "/" or not self.phone_url:
            return body
        target = urllib.parse.quote(self.phone_url, safe="")
        card = '<div class="card small"><h2 style="margin-top:0">Waymark app for Android</h2>'
        if find_apk():
            fallback = urllib.parse.quote(self.phone_url.split("?")[0] + "app.apk", safe="")
            intent = (f"intent://connect?u={target}#Intent;scheme=waymark;package={ANDROID_PACKAGE};"
                      f"S.browser_fallback_url={fallback};end")
            card += ('<p style="margin-top:0">Opens straight to your characters, with no address to type.</p>'
                     f'<a class="btn" href="{esc(intent)}">Open in the Waymark app</a>'
                     '<a class="ghost" href="/app.apk">Get the Android app</a>')
        else:
            intent = f"intent://connect?u={target}#Intent;scheme=waymark;package={ANDROID_PACKAGE};end"
            card += ('<p style="margin-top:0">Have the Waymark app? It opens straight to your characters.</p>'
                     f'<a class="btn" href="{esc(intent)}">Open in the Waymark app</a>')
        return body.replace("</header>", "</header>\n" + card + "</div>", 1)

    def _send(self, code, body, ctype="text/html; charset=utf-8", headers=None):
        if isinstance(body, str) and ctype.startswith("text/html"):
            body = self._phone_extras(body)
        data = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")   # no-referrer makes browsers send "Origin: null" on our own forms
        if self.access_key and not self._local():
            self.send_header("Set-Cookie", f"wmk={self.access_key}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, to):
        self._send(303, "", headers={"Location": to})

    def _raw(self, limit=200000):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(min(n, limit)).decode("utf-8", "replace")

    def _form(self):
        return {k: v[0] for k, v in urllib.parse.parse_qs(self._raw(100000)).items()}

    def _post_social(self, app, path, f):
        """0.7 forms: Chronicle (Discord), Market (alerts, prices), crew (friends, times, votes), duel nights."""
        st = app.social_store
        back = "/" + path.split("/")[1]
        q = lambda k, v: back + ("?m=" + urllib.parse.quote(f.get("m")) + "&" if f.get("m") else "?") + k + "=" + urllib.parse.quote(v)
        try:
            if path == "/chronicle/webhook":
                if not self._local():
                    return self._send(403, "Change this on the PC")
                st.set_discord(f.get("url"))
                return self._redirect(q("note", "Discord saved." if f.get("url") else "Discord removed."))
            if path == "/chronicle/discord":
                hook = st.load()["discord"].get("webhook")
                png = self._card_png(app, f.get("i") or "")
                if not png:
                    raise wsoc.SocialError("That page has no share card.")
                e = (app.social().get("chronicle") or [])[int(f["i"])]
                wsoc.post_discord(hook, f"**{e.get('char')}**: {e.get('title')}", png)
                return self._redirect(q("note", "Posted to Discord."))
            if path == "/chronicle/saga":
                y, m = wp._month_arg(f.get("m"))
                social = app.social()
                guilds = sorted({c.get("guild") for c in (social.get("characters") or {}).values() if c.get("guild")})
                saga = wsoc.month_saga(social, y, m, guild=guilds[0] if guilds else None)
                wsoc.post_discord(st.load()["discord"].get("webhook"), saga["text"])
                return self._redirect(q("note", "The saga is on Discord."))
            if path == "/market/watch":
                price = wsoc.parse_money(f.get("price"))
                names = {v.lower(): k for k, v in ((app.social().get("market") or {}).get("names") or {}).items()}
                st.add_watch(f.get("name"), f.get("op"), price, names.get((f.get("name") or "").strip().lower()))
                app.sync_inbox()
                return self._redirect(q("note", "Alert added. Your phone tells you when the price crosses it."))
            if path == "/market/unwatch":
                st.remove_watch(f.get("id"))
                app.sync_inbox()
                return self._redirect(q("note", "Removed."))
            if path == "/market/refresh":
                ok = app.refresh_prices(force=True)
                return self._redirect(q("note", "Prices updated.") if ok else q("error", app.prices.error or "Couldn't fetch prices."))
            if path == "/market/path":
                if not self._local():
                    return self._send(403, "Change this on the PC")
                p = (f.get("path") or "").strip()
                if p and not (p.startswith("/data/wow/") or p.startswith("https://") and ".api.blizzard.com/" in p):
                    raise wsoc.SocialError("Use a Blizzard API path that starts with /data/wow/.")
                app.store.update(auction_path=p or None)
                return self._redirect(q("note", "Saved."))
            if path == "/crew/add":
                n = st.crew_add(f.get("name"))
                app.sync_inbox()
                return self._redirect(q("note", f"{n} is in your crew. It reaches the game at your next login or /reload."))
            if path == "/crew/remove":
                st.crew_remove(f.get("name"))
                app.sync_inbox()
                return self._redirect(q("note", "Removed."))
            if path == "/crew/propose":
                at = wp.parse_local_datetime(f.get("date"), f.get("time"))
                st.propose(at, f.get("title"), f.get("who") or "")
                app.sync_inbox()
                return self._redirect(q("note", "Proposed. Your crew sees it in the game."))
            if path == "/crew/vote":
                st.vote(f.get("id"), f.get("who") or "me", f.get("a"))
                app.sync_inbox()
                return self._redirect(q("note", "Vote saved."))
            if path == "/crew/unpropose":
                st.remove_session(f.get("id"))
                app.sync_inbox()
                return self._redirect(q("note", "Removed."))
            if path == "/duels/tournament":
                at = wp.parse_local_datetime(f.get("date"), f.get("time"))
                players = re.split(r"[,\n]+", f.get("players") or "")
                t = st.add_tournament(f.get("name"), at, f.get("ruleset"), players)
                app.sync_inbox()
                return self._redirect(q("note", f"{t['name']} is set: {len(t['matches'])} matches."))
        except (wsoc.SocialError, ValueError, IndexError, KeyError) as e:
            return self._redirect(q("error", str(e)))
        return self._send(404, "Not found")

    @staticmethod
    def _card_png(app, idx):
        """Share card for Chronicle page number idx (its place in the save file's list)."""
        try:
            i = int(idx)
        except ValueError:
            return None
        entries = app.social().get("chronicle") or []
        if not 0 <= i < len(entries):
            return None
        shots = wsoc.match_screenshots(entries, wsoc.list_screenshots(wsoc.screenshots_dir(app.wow_path)))
        img = wp.safe_shot_path(app, shots.get(i)) if i in shots else None
        return wsoc.share_card_png(entries[i], img)

    def do_GET(self):
        u = urllib.parse.urlsplit(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        if u.path in ("/icon-192.png", "/icon-512.png"):   # not secret: the Waymark pin
            return self._send(200, waymark_icons.ICON_192 if "192" in u.path else waymark_icons.ICON_512, "image/png",
                              headers={"Cache-Control": "max-age=86400"})
        if not self._allowed(q):
            return self._send(403, page("Locked", "<h1>Locked</h1><p>Open the address with the key that the app printed on your PC.</p>"))
        app = self.app
        try:
            if u.path == "/":
                if not app.bz.configured():
                    return self._send(200, render_setup(self.redirect_uri))
                if app.bz.signed_in() and not app.store.get("confirmed"):
                    return self._redirect("/confirm")
                return self._send(200, render_home(app, self.redirect_uri, q.get("note")))
            if u.path == "/confirm":
                if not app.bz.signed_in():
                    return self._redirect("/")
                prev = app.store.get("switched_from")
                same = bool(prev) and prev == app.store.get("bnet_id")
                return self._send(200, render_confirm(app, same))
            if u.path == "/switch":
                if not self._local():
                    return self._send(200, page("Switch on your PC", "<h1>Switch accounts on your PC</h1><p>Battle.net sign-in returns to this PC, so switch accounts from the browser on the PC.</p>", back="/"))
                app.store.update(switched_from=app.store.get("bnet_id"))
                app.store.forget("user_token", "user_token_exp", "confirmed", "bnet_tag", "bnet_id")
                app.chars = {k: v for k, v in app.chars.items() if v["source"] != "battlenet"}
                app.bz.cache.clear()
                return self._redirect("/login?switch=1")
            if u.path == "/login":
                if not self._local():
                    return self._send(200, page("Sign in on your PC", "<h1>Sign in on your PC</h1><p>Battle.net sign-in returns to "
                                                "this PC, so start it from the browser on the PC. Your phone sees the result afterwards.</p>", back="/"))
                state = secrets.token_urlsafe(24)
                Handler.states[state] = time.time()
                return self._redirect(app.bz.authorize_url(self.redirect_uri, state, force_login=q.get("switch") == "1"))
            if u.path == "/callback":
                if q.get("error"):
                    return self._send(200, page("Sign-in cancelled", f"<h1>Sign-in didn't finish</h1><p>{esc(q.get('error_description') or q['error'])}</p><a class='btn' href='/'>Back</a>"))
                st = q.get("state")
                if not st or st not in Handler.states or time.time() - Handler.states.pop(st) > 600:
                    return self._send(400, page("Try again", "<h1>Please try again</h1><p>That sign-in link expired or didn't come from this app.</p><a class='btn' href='/'>Back</a>"))
                app.bz.exchange_code(q.get("code", ""), self.redirect_uri)
                return self._redirect("/confirm")
            if u.path.startswith("/c/"):
                key = urllib.parse.unquote(u.path[3:])
                d = app.character(key, fresh=q.get("fresh") == "1")
                if d is None:
                    return self._redirect("/")
                return self._send(200, render_character(app, key, d))
            if u.path.startswith("/api/c/"):
                key = urllib.parse.unquote(u.path[7:])
                d = app.character(key) or {}
                d.pop("errors", None)
                return self._send(200, json.dumps(d, default=str), "application/json")
            if u.path == "/signout":
                app.store.forget("user_token", "user_token_exp", "confirmed", "bnet_tag", "bnet_id", "switched_from")
                app.chars = {k: v for k, v in app.chars.items() if v["source"] != "battlenet"}
                return self._redirect("/?note=" + urllib.parse.quote("Signed out of Battle.net on this app."))
            if u.path == "/addon":
                if not self._local():
                    return self._send(200, page("On your PC", "<h1>Manage the add-on on your PC</h1><p>The game add-on is installed from the Waymark app on the PC.</p>", back="/"))
                return self._send(200, render_addon(app))
            if u.path == "/plan":
                return self._send(200, render_plan(app, q.get("c") or app.store.get("plan_char") or "", q.get("note"), q.get("error")))
            if u.path == "/verses":
                return self._send(200, render_verses(app, q.get("note"), q.get("error"), "write" if q.get("tab") == "write" else "book"))
            if u.path == "/hotfixes":
                return self._send(200, render_hotfixes(app, q.get("note")))
            if u.path == "/alerts":
                return self._send(200, render_alerts(app))
            if u.path == "/ledger":
                return self._send(200, render_ledger(app))
            if u.path in ("/ledger.csv", "/ledger.json"):
                entries = app.ledger()
                stamp = time.strftime("%Y-%m-%d")
                if u.path.endswith(".csv"):
                    return self._send(200, "\ufeff" + wf.ledger_csv(entries), "text/csv; charset=utf-8",
                                      headers={"Content-Disposition": f'attachment; filename="waymark-trade-record-{stamp}.csv"'})
                return self._send(200, json.dumps({"exported": int(time.time()), "records": entries}, indent=1, ensure_ascii=False),
                                  "application/json; charset=utf-8",
                                  headers={"Content-Disposition": f'attachment; filename="waymark-trade-record-{stamp}.json"'})
            if u.path == "/safety":
                if not self._local():
                    return self._send(200, page("On your PC", "<h1>Safety Net works on your PC</h1><p>Backups and restores happen on the PC, where the game is.</p>", back="/"))
                return self._send(200, render_safety(app, q.get("note"), q.get("error")))
            # ----- 0.7 -----
            if u.path == "/people":
                return self._send(200, wp.render_people(app, q.get("q") or "", q.get("note")))
            if u.path == "/chronicle":
                return self._send(200, wp.render_chronicle(app, q.get("m"), q.get("note"), q.get("error"), self._local()))
            if u.path.startswith("/chronicle/shot/"):
                p = wp.safe_shot_path(app, urllib.parse.unquote(u.path[16:]))
                if not p:
                    return self._send(404, "Not found", "text/plain")
                with open(p, "rb") as fh:
                    data = fh.read()
                ctype = "image/png" if p.lower().endswith(".png") else "image/jpeg"
                return self._send(200, data, ctype, headers={"Cache-Control": "max-age=86400"})
            if u.path.startswith("/chronicle/card/") and u.path.endswith(".png"):
                png = self._card_png(app, u.path[16:-4])
                if not png:
                    return self._send(404, page("No card", "<h1>No share card</h1><p>That page isn't there, or the image "
                                                "library (Pillow) is missing.</p>", back="/chronicle"))
                return self._send(200, png, "image/png",
                                  headers={"Content-Disposition": 'inline; filename="waymark-chronicle.png"'})
            if u.path == "/crowd":
                return self._send(200, wp.render_crowd(app, q.get("zone")))
            if u.path == "/market":
                return self._send(200, wp.render_market(app, q.get("note"), q.get("error"), self._local()))
            if u.path == "/crew":
                return self._send(200, wp.render_crew(app, q.get("me"), q.get("note"), q.get("error")))
            if u.path == "/duels":
                return self._send(200, wp.render_duels(app, q.get("note"), q.get("error")))
            if u.path == "/api/phone":
                return self._send(200, json.dumps(phone_bundle(app), ensure_ascii=False), "application/json; charset=utf-8")
            if u.path == "/manifest.webmanifest":
                return self._send(200, json.dumps(web_manifest(self.access_key)), "application/manifest+json")
            if u.path == "/app.apk":
                apk = find_apk()
                if not apk:
                    return self._send(404, page("No Android app here", "<h1>The Android app isn't on this PC</h1>"
                                                "<p>Put <code>Waymark-Android-…apk</code> next to Waymark.exe, or get it from the Waymark project.</p>", back="/"))
                with open(apk, "rb") as fh:
                    data = fh.read()
                return self._send(200, data, "application/vnd.android.package-archive",
                                  headers={"Content-Disposition": f'attachment; filename="{os.path.basename(apk)}"'})
            if u.path == "/online" or u.path.startswith("/online/"):
                if not self._local():
                    return self._send(403, page("On the PC", "<h1>Link from the PC</h1><p>Open Waymark on the PC to link it to Waymark online.</p>"))
                if u.path == "/online/pair/poll":
                    try:
                        body = app.online.pair_poll()
                    except wo.OnlineError as e:
                        body = {"status": "error", "error": str(e)}
                    return self._send(200, json.dumps(body), "application/json")
                return self._send(200, render_online(app, q.get("note"), q.get("error")))
            if u.path == "/phone":
                if not self._local():
                    return self._redirect("/")
                return self._send(200, render_phone(self.phone_url, self.phone_toggle is not None))
            if u.path == "/reset":
                if not self._local():
                    return self._redirect("/")
                app.store.forget("client_id", "client_secret", "app_token", "app_token_exp", "user_token", "user_token_exp")
                app.chars = {}
                return self._redirect("/")
            return self._send(404, page("Not found", "<h1>Not found</h1>", back="/"))
        except BlizzardError as e:
            return self._send(200, page("Battle.net problem", error_block("Battle.net", e) + "<a class='btn' href='/'>Back</a>"))

    def do_POST(self):
        u = urllib.parse.urlsplit(self.path)
        if not self._allowed({}):
            return self._send(403, "Locked")
        # Only accept forms sent by this app's own pages.
        if not self._same_site_post():
            return self._send(403, page("Refused", "<h1>Form refused</h1><p>This form didn't come from the Waymark app page. "
                                        "Go back to <a style='color:#F2A93B' href='/'>the start page</a> and try again.</p>"))
        app = self.app
        if u.path != "/api/plan/merge" and not u.path.startswith(("/plan/", "/verses/", "/hotfixes/", "/safety/", "/use")):
            f = self._form()
        if u.path == "/setup":
            if not self._local():
                return self._send(403, "Set up keys from the PC")
            cid, sec, region = f.get("client_id", "").strip(), f.get("client_secret", "").strip(), f.get("region", "eu")
            if region not in LOCALES or not cid or not sec:
                return self._send(200, render_setup(self.redirect_uri, "Please fill in both keys."))
            app.store.update(client_id=cid, client_secret=sec, region=region)
            app.store.forget("app_token", "app_token_exp")
            try:
                app.bz.app_token()
            except BlizzardError as e:
                app.store.forget("client_id", "client_secret")
                return self._send(200, render_setup(self.redirect_uri, f"Blizzard didn't accept these keys: {e}"))
            app.restore_added()
            return self._redirect("/?note=" + urllib.parse.quote("Keys saved. Now sign in with Battle.net."))
        if u.path == "/add":
            nm = f.get("name", "").strip()
            if not nm or len(nm) > 60:
                return self._redirect("/")
            key = app.add_by_name(nm, app.bz.region)
            return self._redirect("/c/" + urllib.parse.quote(key))
        if u.path == "/confirm":
            app.store.update(confirmed=True)
            app.store.forget("switched_from")
            tag = app.store.get("bnet_tag")
            return self._redirect("/?note=" + urllib.parse.quote(f"Connected to {tag}." if tag else "Battle.net account confirmed."))
        if u.path.startswith("/addon/"):
            if not self._local():
                return self._send(403, "Manage the add-on from the PC")
            if u.path == "/addon/install":
                try:
                    st = wad.install(app.wow_path)
                    app.addon_note = f"Installed add-on {st['installed']}. If the game is open, type /reload."
                except wad.InstallError as e:
                    app.addon_note = str(e)
                return self._redirect("/addon")
            if u.path in ("/addon/folder", "/addon/pick"):
                path = f.get("path") if u.path == "/addon/folder" else wad.pick_folder_dialog(app.wow_path)
                if not path:
                    return self._redirect("/addon")
                root = wad.normalize_root(path)
                if not wad.has_forever(root):
                    app.addon_note = f"{root} has no _forever_ folder. Choose the World of Warcraft folder that contains _forever_."
                    return self._redirect("/addon")
                app._wow_path = None
                app.store.update(wow_path=root)
                if wad.status(root)["state"] in ("missing", "outdated", "nested"):
                    try:
                        st = wad.install(root)
                        app.addon_note = f"Installed add-on {st['installed']} in {root}. If the game is open, type /reload."
                    except wad.InstallError as e:
                        app.addon_note = str(e)
                return self._redirect("/addon")
            return self._send(404, "Not found")
        if u.path == "/phone" and f.get("rekey") == "1":
            if not self._local() or not self.access_key:
                return self._redirect("/")
            new_phone_key(app.store, self.server.server_address[1])
            return self._redirect("/phone")
        if u.path == "/phone":
            if not self._local() or self.phone_toggle is None:
                return self._redirect("/")
            # The server restarts on another address, so switch after this reply is sent.
            threading.Timer(0.3, self.phone_toggle, args=(f.get("on") == "1",)).start()
            return self._send(200, page("Switching", "<h1>Switching phone mode…</h1><p class='muted'>One moment.</p>",
                                        refresh=2).replace('content="2"', 'content="2;url=/phone"'))
        if u.path.startswith("/online/"):
            if not self._local():
                return self._send(403, "Link this PC from the PC itself")
            on = app.online
            try:
                if u.path == "/online/server":
                    on.set_server(f.get("server"))
                    return self._redirect("/online")
                if u.path == "/online/code":
                    ans = on.link_with_code(f.get("code"))
                    return self._redirect("/online?note=" + urllib.parse.quote(f"Linked to {ans.get('battletag') or 'your account'}. Sending your add-on data now."))
                if u.path == "/online/pair/start":
                    on.pair_start()
                    return self._redirect("/online")
                if u.path == "/online/pair/confirm":
                    ans = on.pair_confirm()
                    return self._redirect("/online?note=" + urllib.parse.quote(f"Linked to {ans.get('battletag') or 'your account'}. Sending your add-on data now."))
                if u.path == "/online/pair/cancel":
                    on.pair_cancel()
                    return self._redirect("/online")
                if u.path == "/online/unlink":
                    on.unlink()
                    return self._redirect("/online?note=" + urllib.parse.quote("This PC is unlinked and sends nothing any more."))
                if u.path == "/online/sync":
                    res = on.sync_once(force=True)
                    msg = {"no file": "No add-on data on this PC yet: log in to the game with the add-on on, then log out.",
                           "not linked": "This PC isn't linked."}.get(res, "Sent.")
                    return self._redirect("/online?note=" + urllib.parse.quote(msg))
            except wo.OnlineError as e:
                on.pair_cancel() if u.path.startswith("/online/pair/") else None
                return self._redirect("/online?error=" + urllib.parse.quote(str(e)))
            return self._send(404, "Not found")
        if u.path.startswith(("/chronicle/", "/market/", "/crew/", "/duels/")):
            return self._post_social(app, u.path, f)
        if u.path == "/api/plan/merge":
            try:
                ops = json.loads(self._raw())
            except ValueError:
                return self._send(400, json.dumps({"applied": 0, "errors": ["bad request"]}), "application/json")
            applied, errors = app.plan.merge(ops)
            if applied:
                app.sync_inbox()
            return self._send(200, json.dumps({"applied": applied, "errors": errors}), "application/json")
        f = self._form()
        if u.path.startswith("/plan/"):
            who = f.get("c") or ""
            try:
                if u.path == "/plan/add":
                    entry = plan_entry_from_form(app, f.get("section"), f, who)
                    app.plan.add(who, f.get("section"), entry)
                    msg = "Added. It reaches the game at your next login or /reload."
                elif u.path == "/plan/remove":
                    app.plan.remove(who, f.get("section"), f.get("id"))
                    msg = "Removed."
                elif u.path == "/plan/clear":
                    payload, _, _ = app.save_file()
                    app.plan.clear_done(set((payload.get("planDone") or {}).keys()))
                    msg = "Cleared what you finished."
                else:
                    return self._send(404, "Not found")
            except wf.PlanError as e:
                return self._redirect(f"/plan?c={urllib.parse.quote(who)}&error=" + urllib.parse.quote(str(e)))
            app.store.update(plan_char=who)
            app.sync_inbox()
            return self._redirect(f"/plan?c={urllib.parse.quote(who)}&note=" + urllib.parse.quote(msg))
        if u.path.startswith("/verses/"):
            try:
                if u.path == "/verses/add":
                    v = dict(f)
                    if f.get("here"):
                        c = next((c for c in app.addon()[0] if str(c.get("key")) == f["here"]), None)
                        loc = (c or {}).get("location") or {}
                        if loc.get("x") is not None:
                            v.update(x=loc["x"], y=loc["y"], mapID=loc.get("mapID"), zone=v.get("zone") or loc.get("zone"))
                    elif f.get("pos"):
                        v["x"], v["y"] = parse_pos(f["pos"])
                    app.verses.add(v)
                    msg = "Saved. Players meet it after their next login or /reload."
                elif u.path == "/verses/remove":
                    app.verses.remove(f.get("id"))
                    msg = "Removed."
                elif u.path == "/verses/settings":
                    app.verses.save_settings(f.get("author", ""), f.get("replace") == "1", f.get("credit", ""), f.get("credit_url", ""))
                    msg = "Settings saved."
                else:
                    return self._send(404, "Not found")
            except wf.PlanError as e:
                return self._redirect("/verses?tab=write&error=" + urllib.parse.quote(str(e)))
            app.sync_inbox()
            return self._redirect("/verses?tab=write&note=" + urllib.parse.quote(msg))
        if u.path.startswith("/hotfixes/"):
            if u.path == "/hotfixes/url":
                if not self._local():
                    return self._send(403, "Change this on the PC")
                url = (f.get("url") or "").strip()
                if url and not url.startswith("https://news.blizzard.com/"):
                    return self._redirect("/hotfixes?note=" + urllib.parse.quote("Use an address on news.blizzard.com."))
                app.store.update(hotfix_url=url or None)
            ok = app.hotfixes.refresh(app.bz.region, app.store.get("hotfix_url"))
            app.sync_inbox()
            return self._redirect("/hotfixes?note=" + urllib.parse.quote("Updated." if ok else "Kept the last list."))
        if u.path.startswith("/safety/"):
            if not self._local():
                return self._send(403, "Use Safety Net on the PC")
            root = app.wow_path
            try:
                if not root:
                    raise ws.SafetyError("Choose your game folder first (Status > Game add-on).")
                if u.path == "/safety/backup":
                    info = ws.backup(root, "manual")
                    app.sync_inbox()
                    return self._redirect("/safety?note=" + urllib.parse.quote(f"Backed up {info['files']} files."))
                if u.path == "/safety/open":
                    os.makedirs(ws.BACKUP_DIR, exist_ok=True)
                    ws.open_folder(ws.BACKUP_DIR)
                    return self._redirect("/safety")
                if u.path == "/safety/restore":
                    b = next((b for b in ws.list_backups() if b["name"] == f.get("name")), None)
                    if not b:
                        raise ws.SafetyError("That backup isn't there any more.")
                    ws.backup(root, "before-restore")
                    r = ws.restore(root, b["path"])
                    return self._redirect("/safety?note=" + urllib.parse.quote(
                        f"Restored {r['restored']} files from {time.strftime('%d %b %H:%M', time.localtime(b['at']))}. "
                        f"Your previous settings are kept in {os.path.basename(r['kept'] or '')}."))
                if u.path == "/safety/export":
                    r = ws.export_for_new_pc(root)
                    ws.open_folder(os.path.dirname(r["path"]))
                    return self._redirect("/safety?note=" + urllib.parse.quote(
                        f"Saved {os.path.basename(r['path'])} in {os.path.dirname(r['path'])}. Copy it to the new PC (USB stick or cloud drive)."))
                if u.path == "/safety/import":
                    path = ws.pick_file_dialog()
                    if not path:
                        return self._redirect("/safety")
                    r = ws.import_from_old_pc(root, path)
                    app.sync_inbox()
                    return self._redirect("/safety?note=" + urllib.parse.quote(
                        f"Brought over {r['WTF']} settings files, {r['AddOns']} add-on files and {r['waymark']} Waymark files."))
            except (ws.SafetyError, OSError, zipfile.BadZipFile) as e:
                return self._redirect("/safety?error=" + urllib.parse.quote(str(e)))
            return self._send(404, "Not found")
        if u.path == "/use":
            app.store.update(active=f.get("key"))
            return self._redirect("/?note=" + urllib.parse.quote("Saved. Waymark will plan around this character."))
        return self._send(404, "Not found")


wp.setup(sys.modules[__name__])


def find_apk():
    """The Android app, if it was put next to Waymark.exe (or this script) or in ~/.waymark."""
    dirs = [os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)),
            os.path.dirname(STATE_PATH)]
    found = []
    for d in dirs:
        found += glob.glob(os.path.join(d, "Waymark-Android-*.apk"))
    return max(found, key=os.path.getmtime) if found else None


def web_manifest(key):
    """Lets "Add to Home screen" make a proper Waymark icon that opens without the browser bar."""
    start = f"/?k={key}" if key else "/"
    return {"name": "Waymark towards Forever", "short_name": "Waymark", "start_url": start, "scope": "/",
            "display": "standalone", "background_color": "#0B1020", "theme_color": "#0B1020",
            "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png"},
                      {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"}]}


def new_phone_key(store, port):
    """Makes a new private phone address; phones with the old one are locked out."""
    Handler.access_key = secrets.token_urlsafe(9)
    store.update(phone_key=Handler.access_key)
    Handler.phone_url = f"http://{lan_ip()}:{port}/?k={Handler.access_key}"


def lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))  # no packet is sent; this just picks the network card
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


class Server(ThreadingHTTPServer):
    """On Windows, SO_REUSEADDR lets a second copy bind the same port, so it's switched
    off there and the port is claimed exclusively (a second start then fails cleanly)."""
    daemon_threads = True
    allow_reuse_address = os.name != "nt"

    def server_bind(self):
        if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(port=DEFAULT_PORT, phone=False, wow_path=None, store=None, app=None):
    """Pass app= to restart the server (e.g. phone mode on/off) without losing what's loaded."""
    if app is None:
        app = App(store or Store(), wow_path)
        app.restore_added()
    server = Server(("0.0.0.0" if phone else "127.0.0.1", port), Handler)
    Handler.app = app
    Handler.redirect_uri = f"http://localhost:{port}/callback"
    # The phone key is kept, so a phone (or the Android app) that saved the address keeps working after a restart.
    if phone and not app.store.get("phone_key"):
        app.store.update(phone_key=secrets.token_urlsafe(9))
    Handler.access_key = app.store.get("phone_key") if phone else None
    Handler.phone_url = f"http://{lan_ip()}:{port}/?k={Handler.access_key}" if phone else None
    app.online.start()   # idle until this PC is linked to Waymark online
    return server, app


def main(argv=None):
    ap = argparse.ArgumentParser(description="Waymark towards Forever local test app")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--phone", action="store_true", help="also allow a phone on the same Wi-Fi (prints a private address)")
    ap.add_argument("--wow-path", help="World of Warcraft folder (the one that contains _forever_)")
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = ap.parse_args(argv)
    try:
        server, app = make_server(args.port, args.phone, args.wow_path)
    except OSError as e:
        print(f"Could not start on port {args.port}: {e}. Try --port 8766 (and use that port in the Blizzard redirect URL).")
        return 1
    if args.wow_path:
        app.store.update(wow_path=args.wow_path)
    app.start_background()   # hotfixes, Safety Net backups, Inbox.lua for the game
    url = f"http://localhost:{args.port}/"
    print(f"Waymark towards Forever test app {VERSION}")
    print(f"Open on this PC: {url}")
    if args.phone:
        print(f"Open on your phone (same Wi-Fi): {Handler.phone_url}")
        print("Anyone with that address on your Wi-Fi can see your characters, so keep it private.")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
