"""
Waymark towards Forever - "Link to Waymark online" for the PC app (MIT licence).

Links this PC to a Waymark online account, then sends the game add-on's save file
(WaymarkTowardsForever.lua) to the server every time the game writes it (logout,
/reload, /waymark sync). That is what lets the phone show gold, bags, location and
quests away from home, on mobile data.

Three ways to link, all ending with a device token in ~/.waymark/config.json
(the same file and format the stand-alone uploader uses):
  - QR code: the PC shows a QR code, the phone scans and approves, the PC confirms.
  - Link code: the phone shows WMF-XXXXXX, the player types it on the PC page.
  - In game: /waymark link WMF-XXXXXX (the code travels in the save file).

Only the add-on's own file is read and only the server you linked to is contacted.
Python 3.8+ standard library only.
"""
import json
import os
import platform
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

import waymark_uploader as wu

VERSION = "0.7.0"
# The Waymark online address built into this release ("" = typed on the page until the server is live).
DEFAULT_SERVER = os.environ.get("WAYMARK_SERVER", "")
CHECK_EVERY = 5          # seconds between looks at the save file
RETRY_AFTER = 60         # seconds to wait after the server could not be reached


class OnlineError(Exception):
    pass


def _request(method, url, body=None, token=None, timeout=20):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", f"WaymarkPC/{VERSION}")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8") or "{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode("utf-8") or "{}").get("error")
        except ValueError:
            msg = None
        err = OnlineError(msg or f"Waymark online answered {e.code}")
        err.status = e.code
        raise err
    except (urllib.error.URLError, OSError, ValueError) as e:
        err = OnlineError("Can't reach Waymark online. Check this PC's internet connection.")
        err.status = 0
        raise err from e


def normalize_server(raw):
    s = (raw or "").strip().rstrip("/")
    if not s:
        return ""
    if "://" not in s:
        s = "https://" + s
    host = s.split("://", 1)[1].split("/")[0].split(":")[0]
    local = host in ("localhost",) or host.startswith(("127.", "10.", "192.168."))
    if not s.startswith("https://") and not local:
        raise OnlineError("Use the https:// address of Waymark online.")
    return s


class Online:
    """Link state plus the background sender. find_file() returns the add-on save file path or None."""

    def __init__(self, find_file, config_path=None, device_name=None):
        self.find_file = find_file
        self.config_path = config_path or wu.CONFIG_PATH
        self.device_name = (device_name or platform.node() or "PC")[:60]
        self.lock = threading.RLock()
        self.pairing = None      # {"pairId", "pollSecret", "confirmCode", "url", "status", "battletag"}
        self.wake = threading.Event()
        self.stopped = threading.Event()
        self.thread = None

    # ----- config (~/.waymark/config.json, shared with waymark_uploader.py) -----
    def cfg(self):
        try:
            with open(self.config_path, encoding="utf-8") as f:
                c = json.load(f)
                return c if isinstance(c, dict) else {}
        except (OSError, ValueError):
            return {}

    def save(self, **kw):
        with self.lock:
            c = self.cfg()
            for k, v in kw.items():
                if v is None:
                    c.pop(k, None)
                else:
                    c[k] = v
            os.makedirs(os.path.dirname(self.config_path), exist_ok=True)
            tmp = self.config_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(c, f, indent=2)
            os.replace(tmp, self.config_path)
            return c

    def server(self):
        return (self.cfg().get("api") or DEFAULT_SERVER or "").rstrip("/")

    def set_server(self, raw):
        s = normalize_server(raw)
        if s != self.server():
            self.save(api=s or None, token=None, battletag=None, deviceId=None, lastSentMtime=None)
        return s

    def linked(self):
        c = self.cfg()
        return bool(c.get("token") and self.server())

    def status(self):
        c = self.cfg()
        return {"server": self.server(), "linked": self.linked(), "battletag": c.get("battletag"),
                "deviceName": c.get("deviceName") or self.device_name, "linkedAt": c.get("linkedAt"),
                "lastSyncAt": c.get("lastSyncAt"), "lastError": c.get("lastError"),
                "lastCharacters": c.get("lastCharacters")}

    def _linked_now(self, answer, method):
        self.save(api=self.server(), token=answer["token"], deviceId=answer.get("deviceId"),
                  battletag=answer.get("battletag"), deviceName=self.device_name, linkedAt=int(time.time()),
                  linkMethod=method, lastSentMtime=None, lastError=None)
        self.wake.set()   # send the save file right away

    # ----- linking -----
    def link_with_code(self, code):
        if not self.server():
            raise OnlineError("Type the Waymark online address first.")
        code = (code or "").strip().upper()
        if not code:
            raise OnlineError("Type the code your phone shows (it looks like WMF-7K3Q9P).")
        ans = _request("POST", self.server() + "/v1/link",
                       {"code": code, "uploaderVersion": VERSION, "deviceName": self.device_name})
        self._linked_now(ans, "code")
        self.save(linkCode=self._addon_code())   # so an old in-game code isn't tried again
        return ans

    def pair_start(self):
        if not self.server():
            raise OnlineError("Type the Waymark online address first.")
        st = _request("POST", self.server() + "/v1/pair/start",
                      {"deviceName": self.device_name, "uploaderVersion": VERSION})
        with self.lock:
            self.pairing = {"pairId": st["pairId"], "pollSecret": st["pollSecret"], "confirmCode": st["confirmCode"],
                            "url": st["url"], "expiresAt": st.get("expiresAt"), "status": "pending", "battletag": None}
            return dict(self.pairing)

    def pair_poll(self):
        with self.lock:
            p = self.pairing
        if not p:
            return {"status": "none"}
        if p["status"] in ("pending", "approved"):
            st = _request("POST", f"{self.server()}/v1/pair/{p['pairId']}/poll", {"pollSecret": p["pollSecret"]})
            with self.lock:
                p["status"] = st.get("status", "expired")
                p["battletag"] = st.get("battletag")
        return {k: p[k] for k in ("status", "battletag", "confirmCode")}

    def pair_confirm(self):
        with self.lock:
            p = self.pairing
        if not p or p["status"] != "approved":
            raise OnlineError("Your phone hasn't approved this PC yet.")
        ans = _request("POST", f"{self.server()}/v1/pair/{p['pairId']}/confirm", {"pollSecret": p["pollSecret"]})
        ans.setdefault("battletag", p.get("battletag"))
        self._linked_now(ans, "qr")
        self.save(linkCode=self._addon_code())
        with self.lock:
            self.pairing = None
        return ans

    def pair_cancel(self):
        with self.lock:
            self.pairing = None

    def unlink(self):
        """Forgets the token on this PC. The phone's Link my PC screen removes it from the account."""
        self.save(token=None, deviceId=None, battletag=None, linkedAt=None, lastSentMtime=None,
                  lastSyncAt=None, lastError=None, lastCharacters=None)

    # ----- sending -----
    def _addon_code(self):
        path = self.find_file()
        if not path:
            return None
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                db = wu.parse_saved_variables(f.read()).get("WaymarkDB") or {}
            return (db.get("link") or {}).get("code")
        except (OSError, ValueError):
            return None

    def sync_once(self, force=False):
        """Sends the save file if it changed (or force). Returns a short result string."""
        if not self.server():
            return "no server"
        path = self.find_file()
        if not path or not os.path.exists(path):
            return "no file"
        c = self.cfg()
        mtime = os.path.getmtime(path)
        with open(path, encoding="utf-8", errors="replace") as f:
            payload = wu.build_payload(wu.parse_saved_variables(f.read()), mtime)
        payload["uploaderVersion"] = VERSION
        code = payload.get("linkCode")
        # /waymark link CODE typed in game: link (or re-link) with it, like the stand-alone uploader.
        if code and code != c.get("linkCode"):
            try:
                ans = _request("POST", self.server() + "/v1/link",
                               {"code": code, "uploaderVersion": VERSION, "deviceName": self.device_name})
                self._linked_now(ans, "game")
            except OnlineError as e:
                if getattr(e, "status", 0) == 0:
                    raise
                self.save(lastError=f"The in-game code {code} didn't work: {e}")
            self.save(linkCode=code)
            c = self.cfg()
        if not c.get("token"):
            return "not linked"
        if not force and c.get("lastSentMtime") == mtime:
            return "unchanged"
        try:
            ans = _request("POST", self.server() + "/v1/sync", payload, token=c["token"], timeout=30)
        except OnlineError as e:
            if getattr(e, "status", 0) == 401:
                self.save(token=None, lastError="Waymark online doesn't know this PC any more (it was unlinked). Link it again.")
                return "unlinked"
            raise
        names = ", ".join(f"{x.get('name')} ({x.get('level')})" for x in payload["characters"]) or "no characters"
        self.save(lastSentMtime=mtime, lastSyncAt=int(time.time()), lastError=None, lastCharacters=names)
        with self.lock:
            self._social = {}   # new runs and duels may have been checked: ask again next time
        return f"sent {ans.get('characters', 0)}"

    # ----- 0.7: what Waymark online works out from everyone (checked endorsements, ladders, crowd forecast) -----
    def social(self, max_age=600, params=None):
        """GET /v1/social. Returns (answer or None, error text or None). Cached for max_age seconds."""
        if not self.linked():
            return None, "needs Waymark online"
        key = json.dumps(params or {}, sort_keys=True)
        with self.lock:
            hit = getattr(self, "_social", {}).get(key)
        if hit and time.time() - hit[0] < max_age:
            return hit[1], None
        q = ("?" + urllib.parse.urlencode(params)) if params else ""
        try:
            ans = _request("GET", self.server() + "/v1/social" + q, token=self.cfg().get("token"), timeout=15)
        except OnlineError as e:
            return (hit[1] if hit else None), str(e)
        with self.lock:
            if not hasattr(self, "_social"):
                self._social = {}
            self._social[key] = (time.time(), ans)
        return ans, None

    def run(self):
        wait = CHECK_EVERY
        while not self.stopped.is_set():
            self.wake.wait(wait)
            force = self.wake.is_set()
            self.wake.clear()
            if self.stopped.is_set():
                break
            try:
                self.sync_once(force=force)
                wait = CHECK_EVERY
            except OnlineError as e:
                self.save(lastError=str(e))
                wait = RETRY_AFTER if getattr(e, "status", 0) in (0, 429, 500, 502, 503, 504) else CHECK_EVERY * 6
            except (ValueError, OSError) as e:   # file half-written or unreadable: try again soon
                self.save(lastError=f"Couldn't read the add-on file: {e}")
                wait = CHECK_EVERY * 2

    def start(self):
        if self.thread is None or not self.thread.is_alive():
            self.stopped.clear()
            self.thread = threading.Thread(target=self.run, name="waymark-online", daemon=True)
            self.thread.start()
        return self

    def stop(self):
        self.stopped.set()
        self.wake.set()
