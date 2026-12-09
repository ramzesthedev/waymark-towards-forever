"""Battle.net OAuth and the WoW Forever profile API, called only from the server.
Our client secret never leaves the server."""
import threading
import time
import urllib.parse

import httpx

AUTHORIZE_URL = "https://oauth.battle.net/authorize"
TOKEN_URL = "https://oauth.battle.net/token"
USERINFO_URL = "https://oauth.battle.net/oauth/userinfo"
LOCALES = {"eu": "en_GB", "us": "en_US"}
REGIONS = tuple(LOCALES)
ATTRIBUTION = ("Character data from the Battle.net API by Blizzard Entertainment. "
               "Waymark towards Forever is not affiliated with or endorsed by Blizzard.")


class BlizzardError(Exception):
    def __init__(self, status, detail=""):
        self.status = status
        super().__init__(f"Blizzard answered {status or 'no connection'} {detail}".strip())


def name_of(v):
    if isinstance(v, dict):
        v = v.get("name") or v.get("type")
        if isinstance(v, dict):  # localized
            v = v.get("en_GB") or v.get("en_US") or next(iter(v.values()), None)
    return v if isinstance(v, str) else None


def slugify(full_name):
    return "-".join((full_name or "").strip().lower().split())


def find_character_entries(obj):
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


def summary_from_entry(e, region):
    href = (e.get("character") or {}).get("href")
    first = name_of(e.get("name"))
    surname = name_of(e.get("surname"))
    full = " ".join(x for x in (first, surname) if x)
    path = urllib.parse.urlsplit(href or "").path
    slug = path.rstrip("/").split("/character/", 1)[1].split("/")[-1] if "/character/" in path else slugify(full or first)
    return {
        "key": f"{region}-{slug}", "slug": slug, "name": full or first, "first": first,
        "level": e.get("level"), "className": name_of(e.get("playable_class")),
        "raceName": name_of(e.get("playable_race")), "faction": name_of(e.get("faction")),
        "ruleset": name_of(e.get("ruleset")) or name_of(e.get("realm")), "region": region.upper(),
    }


class Blizzard:
    def __init__(self, client_id, client_secret, transport=None, user_agent="WaymarkServer"):
        self.client_id, self.client_secret = client_id, client_secret
        self.http = httpx.Client(transport=transport, timeout=20, headers={"User-Agent": user_agent,
                                                                           "Accept": "application/json"})
        self._app_token = (None, 0)
        self.lock = threading.Lock()
        self.calls = 0  # counted for the 36,000/hour limit (terms 2.17)

    def configured(self):
        return bool(self.client_id and self.client_secret)

    # ----- OAuth -----
    def authorize_url(self, redirect_uri, state, force_login=False):
        q = {"client_id": self.client_id, "response_type": "code", "scope": "openid wow.profile",
             "redirect_uri": redirect_uri, "state": state}
        if force_login:
            q["prompt"] = "login"
        return AUTHORIZE_URL + "?" + urllib.parse.urlencode(q)

    def _post_token(self, form):
        self.calls += 1
        try:
            r = self.http.post(TOKEN_URL, data=form, auth=(self.client_id, self.client_secret))
        except httpx.HTTPError as e:
            raise BlizzardError(0, str(e))
        body = _json(r)
        if r.status_code != 200 or "access_token" not in body:
            raise BlizzardError(r.status_code, body.get("error_description") or body.get("error") or "")
        return body

    def exchange_code(self, code, redirect_uri):
        """Returns (access_token, expires_at, bnet_id, battletag)."""
        body = self._post_token({"grant_type": "authorization_code", "code": code,
                                 "redirect_uri": redirect_uri, "scope": "openid wow.profile"})
        token = body["access_token"]
        exp = int(time.time()) + int(body.get("expires_in", 86399))
        info = self.get_json(USERINFO_URL, token)
        bnet_id = str(info.get("id") or info.get("sub") or "")
        if not bnet_id:
            raise BlizzardError(502, "no account id in userinfo")
        return token, exp, bnet_id, info.get("battletag") or info.get("battle_tag")

    def app_token(self):
        with self.lock:
            tok, exp = self._app_token
            if tok and exp > time.time() + 60:
                return tok
            body = self._post_token({"grant_type": "client_credentials"})
            self._app_token = (body["access_token"], time.time() + int(body.get("expires_in", 3600)))
            return body["access_token"]

    # ----- API -----
    def api_url(self, region, path_or_url):
        if path_or_url.startswith("http"):
            u = urllib.parse.urlsplit(path_or_url)
            if not (u.hostname or "").endswith(".api.blizzard.com"):
                raise BlizzardError(400, "refused a link outside Blizzard's API")
        else:
            u = urllib.parse.urlsplit(f"https://{region}.api.blizzard.com{path_or_url}")
        q = dict(urllib.parse.parse_qsl(u.query))
        q.setdefault("namespace", f"profile-forever-{region}")
        q.setdefault("locale", LOCALES.get(region, "en_US"))
        return urllib.parse.urlunsplit(("https", u.netloc, u.path, urllib.parse.urlencode(q), ""))

    def get_json(self, url, token):
        self.calls += 1
        try:
            r = self.http.get(url, headers={"Authorization": f"Bearer {token}"})
        except httpx.HTTPError as e:
            raise BlizzardError(0, str(e))
        if r.status_code != 200:
            raise BlizzardError(r.status_code, (_json(r).get("detail") or "")[:200])
        return _json(r)

    def account_characters(self, region, user_token):
        body = self.get_json(self.api_url(region, "/profile/user/wow"), user_token)
        return [summary_from_entry(e, region) for e in find_character_entries(body)]

    def character(self, region, slug):
        """Profile plus equipment, professions and talents. Uses our app token."""
        token = self.app_token()
        path = f"/profile/wow/character/{urllib.parse.quote(slug)}"
        out = {"profile": self.get_json(self.api_url(region, path), token)}
        for part in ("equipment", "professions", "specializations", "statistics"):
            try:
                out[part] = self.get_json(self.api_url(region, f"{path}/{part}"), token)
            except BlizzardError as e:
                if e.status != 404:  # missing parts are normal for low-level characters
                    raise
                out[part] = None
        return out


def _json(r):
    try:
        v = r.json()
        return v if isinstance(v, dict) else {"value": v}
    except ValueError:
        return {"detail": r.text[:300]}
