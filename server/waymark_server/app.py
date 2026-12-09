"""Waymark towards Forever - online server.

Phone app:  Battle.net sign-in (our Blizzard client), characters, link codes, QR pairing, delete my data.
PC uploader: POST /v1/link (code -> device token), POST /v1/sync (addon data), QR pairing.
The uploader protocol matches pc-app/waymark_uploader.py 0.2.x unchanged.
"""
import json
import logging
import os
import threading
import time
import urllib.parse
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse, Response

from . import __version__
from .blizzard import ATTRIBUTION, REGIONS, Blizzard, BlizzardError
from .config import Settings
from .db import DB
from . import social
from .security import (Box, RateLimiter, load_or_create_key, new_id, new_link_code, new_token,
                       normalize_code, pkce_matches, sha256)

log = logging.getLogger("waymark")
MAX_CHARACTERS = 60
MAX_CHARACTER_BYTES = 256_000
CLAIM_GRACE_SECONDS = 600     # a lost /v1/link answer can be retried for 10 minutes
CALLBACK_PATH = "/v1/auth/battlenet/callback"
WEBAPP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "webapp")
WEBAPP_FILES = {"app.css": "text/css", "app.js": "application/javascript", "jsQR.min.js": "application/javascript",
                "icon.png": "image/png", "jsQR-LICENSE.txt": "text/plain"}
WEBAPP_CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
              "connect-src 'self'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")


def now():
    return int(time.time())


def create_app(settings: Settings = None, blizzard_transport=None):
    s = settings or Settings.from_env()
    os.makedirs(s.data_dir, exist_ok=True)
    db = DB(os.path.join(s.data_dir, "waymark.sqlite3") if s.data_dir != ":memory:" else ":memory:")
    db.conn.executescript(social.SCHEMA)
    box = Box(load_or_create_key(s.secret_key, s.data_dir))
    limiter = RateLimiter()

    if s.fake_blizzard and blizzard_transport is None:
        from .fake_blizzard import FakeBattleNet
        blizzard_transport = FakeBattleNet().transport()
        s.bnet_client_id = s.bnet_client_id or "fake-client"
        s.bnet_client_secret = s.bnet_client_secret or "fake-secret"
    bz = Blizzard(s.bnet_client_id, s.bnet_client_secret, transport=blizzard_transport,
                  user_agent=f"WaymarkServer/{__version__}")

    stop = threading.Event()

    def purge_loop():
        while not stop.wait(3600):
            try:
                log.info("purge %s", db.purge(now(), s.battlenet_ttl_days, s.inactive_days))
            except Exception:  # keep the loop alive
                log.exception("purge failed")

    @asynccontextmanager
    async def lifespan(_app):
        db.purge(now(), s.battlenet_ttl_days, s.inactive_days)
        if s.background_jobs:
            threading.Thread(target=purge_loop, daemon=True).start()
        yield
        stop.set()

    app = FastAPI(title="Waymark towards Forever server", version=__version__, lifespan=lifespan,
                  docs_url="/docs" if s.fake_blizzard else None, redoc_url=None)
    app.state.settings, app.state.db, app.state.blizzard = s, db, bz
    # The phone web app (/app/) receives its own sign-in result, in the Waymark app or any phone browser.
    web_redirect = s.public_url + "/app/"
    if web_redirect not in s.app_redirects:
        s.app_redirects = list(s.app_redirects) + [web_redirect]

    # ------------------------------------------------------------------ helpers
    def client_ip(request: Request):
        if s.trust_proxy:
            fwd = request.headers.get("x-forwarded-for")
            if fwd:
                return fwd.split(",")[0].strip()
        return request.client.host if request.client else "?"

    def limit(request, bucket, n, per):
        if not limiter.allow(bucket, client_ip(request), n, per):
            raise HTTPException(429, "Too many tries. Wait a minute and try again.")

    def bearer(authorization):
        if not authorization or not authorization.lower().startswith("bearer "):
            raise HTTPException(401, "Missing sign-in")
        return authorization.split(" ", 1)[1].strip()

    def current_user(authorization: str = Header(None)):
        tok = bearer(authorization)
        r = db.one("SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id "
                   "WHERE s.token_hash=? AND s.expires_at > ?", (sha256(tok), now()))
        if not r:
            raise HTTPException(401, "Signed out. Sign in with Battle.net again.")
        t = now()
        if t - r["last_seen_at"] > 3600:
            db.run("UPDATE users SET last_seen_at=? WHERE id=?", (t, r["id"]))
            db.run("UPDATE sessions SET expires_at=? WHERE token_hash=?", (t + s.session_days * 86400, sha256(tok)))
        return dict(r)

    def current_device(authorization: str = Header(None)):
        tok = bearer(authorization)
        r = db.one("SELECT * FROM devices WHERE token_hash=?", (sha256(tok),))
        if not r:
            raise HTTPException(401, "This PC is not linked any more. Link it again from the app.")
        return dict(r)

    def user_token(user):
        r = db.one("SELECT enc_token, expires_at FROM bnet_tokens WHERE user_id=?", (user["id"],))
        if not r or r["expires_at"] < now() + 60:
            return None
        return box.open(r["enc_token"])

    async def body_json(request, max_bytes):
        raw = await request.body()
        if len(raw) > max_bytes:
            raise HTTPException(413, "Too much data in one update.")
        try:
            data = json.loads(raw or b"{}")
        except ValueError:
            raise HTTPException(400, "Not JSON")
        if not isinstance(data, dict):
            raise HTTPException(400, "Expected a JSON object")
        return data

    def account_characters(user, refresh=False):
        """Battle.net list, cached up to account_cache_seconds; returns (list, fetched_at, needs_sign_in)."""
        cached, at = db.cache_get(user["id"], "account")
        if cached is not None and not refresh and now() - at < s.account_cache_seconds:
            return cached, at, False
        tok = user_token(user)
        if not tok:
            return (cached or []), at, True
        try:
            chars = bz.account_characters(user["region"], tok)
        except BlizzardError as e:
            if e.status == 401:
                db.run("DELETE FROM bnet_tokens WHERE user_id=?", (user["id"],))
                return (cached or []), at, True
            if cached is not None:
                return cached, at, False
            raise HTTPException(502, str(e))
        at = db.cache_put(user["id"], "account", chars)
        # Characters gone from the account: drop their cached details (API terms 2.18).
        keep = {c["key"] for c in chars}
        for r in db.q("SELECT cache_key FROM bnet_cache WHERE user_id=? AND cache_key LIKE 'char:%'", (user["id"],)):
            if r["cache_key"][5:] not in keep:
                db.run("DELETE FROM bnet_cache WHERE user_id=? AND cache_key=?", (user["id"], r["cache_key"]))
        return chars, at, False

    def addon_rows(user_id):
        out = []
        for r in db.q("SELECT * FROM addon_characters WHERE user_id=? ORDER BY received_at DESC", (user_id,)):
            d = json.loads(r["data"])
            d.update(savedAt=r["saved_at"], receivedAt=r["received_at"])
            out.append(d)
        return out

    def match_addon(addon_chars, first, level=None):
        want = (first or "").strip().lower()
        best = None
        for c in addon_chars:
            n = (c.get("name") or "").strip().lower()
            if want and (n == want or n.split("-")[0] == want):
                if best is None or (level and c.get("level") and
                                    abs(c["level"] - level) < abs((best.get("level") or 0) - level)):
                    best = c
        return best

    def merged_characters(user, refresh=False):
        bnet, at, needs = account_characters(user, refresh)
        addon = addon_rows(user["id"])
        used, out = set(), []
        for c in bnet:
            a = match_addon(addon, c.get("first"), c.get("level"))
            item = dict(c, sources=["battlenet"], battlenetFetchedAt=at)
            if a:
                used.add(a["key"])
                item["sources"].append("addon")
                item["addonKey"] = a["key"]
                item["addonUpdatedAt"] = a.get("savedAt")
                item["level"] = max(item.get("level") or 0, a.get("level") or 0) or None
            out.append(item)
        for a in addon:
            if a["key"] not in used:
                out.append({"key": "addon-" + a["key"], "name": a.get("name"), "level": a.get("level"),
                            "className": a.get("className"), "raceName": a.get("raceName"),
                            "faction": a.get("faction"), "region": user["region"].upper(),
                            "sources": ["addon"], "addonKey": a["key"], "addonUpdatedAt": a.get("savedAt")})
        return {"characters": out, "battlenetSignInNeeded": needs, "attribution": ATTRIBUTION}

    def new_session(user_id):
        tok = new_token("wms")
        db.run("INSERT INTO sessions(token_hash, user_id, created_at, expires_at) VALUES (?,?,?,?)",
               (sha256(tok), user_id, now(), now() + s.session_days * 86400))
        return tok

    def new_device(user_id, name, method, version):
        dev_id, tok = new_id(12), new_token("wmd")
        db.run("INSERT INTO devices(id, user_id, token_hash, name, method, uploader_version, created_at) "
               "VALUES (?,?,?,?,?,?,?)", (dev_id, user_id, sha256(tok), (name or "PC")[:60], method,
                                          (version or "")[:20], now()))
        return dev_id, tok

    def redirect_with(base, **params):
        sep = "&" if urllib.parse.urlsplit(base).query else "?"
        to = base + sep + urllib.parse.urlencode({k: v for k, v in params.items() if v})
        if urllib.parse.urlsplit(base).scheme in ("http", "https"):
            return RedirectResponse(to, 302)
        # waymark://auth: some phone browsers only open an app after a tap, so show a page with a button too.
        return HTMLResponse(bounce_html(to), 200, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    # ------------------------------------------------------------------ basics
    @app.get("/healthz")
    def healthz():
        db.one("SELECT 1")
        return {"ok": True, "version": __version__, "battlenet": bz.configured()}

    @app.get("/v1/info")
    def info():
        return {"version": __version__, "regions": list(REGIONS), "defaultRegion": s.default_region,
                "minUploaderVersion": "0.2.0", "attribution": ATTRIBUTION,
                "privacy": f"{s.public_url}/privacy"}

    @app.get("/privacy", response_class=HTMLResponse)
    def privacy():
        return PRIVACY_HTML

    # ------------------------------------------------------------------ Battle.net sign-in (phone)
    @app.get("/v1/auth/battlenet/start")
    def auth_start(request: Request, app_redirect: str, code_challenge: str, region: str = None,
                   app_state: str = None, switch: int = 0):
        limit(request, "auth", 30, 60)
        region = (region or s.default_region).lower()
        if region not in REGIONS:
            raise HTTPException(400, "Unknown region")
        if app_redirect not in s.app_redirects:
            raise HTTPException(400, "This app address is not allowed")
        if not (43 <= len(code_challenge) <= 128):
            raise HTTPException(400, "Bad code_challenge (use PKCE S256)")
        if not bz.configured():
            raise HTTPException(503, "Battle.net is not set up on this server yet")
        state = new_id(24)
        db.run("INSERT INTO auth_states(state, region, app_redirect, app_state, code_challenge, created_at) "
               "VALUES (?,?,?,?,?,?)", (state, region, app_redirect, (app_state or "")[:200], code_challenge, now()))
        redirect_uri = s.public_url + CALLBACK_PATH
        if s.fake_blizzard:
            return RedirectResponse("/dev/fake-battlenet?" + urllib.parse.urlencode(
                {"redirect_uri": redirect_uri, "state": state}), 302)
        return RedirectResponse(bz.authorize_url(redirect_uri, state, force_login=bool(switch)), 302)

    @app.get(CALLBACK_PATH)
    def auth_callback(request: Request, state: str = "", code: str = None, error: str = None):
        limit(request, "auth", 30, 60)
        with db.tx():
            st = db.one("SELECT * FROM auth_states WHERE state=?", (state,))
            if st:
                db.run("DELETE FROM auth_states WHERE state=?", (state,))
        if not st or now() - st["created_at"] > 600:
            return HTMLResponse("<p>This sign-in link has expired. Go back to the app and try again.</p>", 400)
        if error or not code:
            return redirect_with(st["app_redirect"], error=error or "access_denied", app_state=st["app_state"])
        try:
            token, exp, bnet_id, tag = bz.exchange_code(code, s.public_url + CALLBACK_PATH)
        except BlizzardError as e:
            log.warning("token exchange failed: %s", e)
            return redirect_with(st["app_redirect"], error="battlenet_failed", app_state=st["app_state"])
        t = now()
        with db.tx():
            u = db.one("SELECT id FROM users WHERE bnet_id=?", (bnet_id,))
            is_new = u is None
            uid = new_id(12) if is_new else u["id"]
            if is_new:
                db.run("INSERT INTO users(id, bnet_id, battletag, region, created_at, last_seen_at) VALUES (?,?,?,?,?,?)",
                       (uid, bnet_id, tag, st["region"], t, t))
            else:
                db.run("UPDATE users SET battletag=?, region=?, last_seen_at=? WHERE id=?", (tag, st["region"], t, uid))
            db.run("INSERT INTO bnet_tokens(user_id, enc_token, expires_at) VALUES (?,?,?) "
                   "ON CONFLICT(user_id) DO UPDATE SET enc_token=excluded.enc_token, expires_at=excluded.expires_at",
                   (uid, box.seal(token), exp))
            if not is_new and u is not None:
                db.cache_drop_prefix(uid, "account")
            ticket = new_token("wmt")
            db.run("INSERT INTO auth_tickets(ticket_hash, user_id, code_challenge, new_account, expires_at) "
                   "VALUES (?,?,?,?,?)", (sha256(ticket), uid, st["code_challenge"], int(is_new), t + 120))
        return redirect_with(st["app_redirect"], ticket=ticket, app_state=st["app_state"])

    @app.post("/v1/auth/session")
    async def auth_session(request: Request):
        limit(request, "auth", 30, 60)
        data = await body_json(request, 10_000)
        ticket, verifier = str(data.get("ticket") or ""), str(data.get("codeVerifier") or "")
        with db.tx():
            r = db.one("SELECT * FROM auth_tickets WHERE ticket_hash=?", (sha256(ticket),))
            if r:
                db.run("DELETE FROM auth_tickets WHERE ticket_hash=?", (sha256(ticket),))
        if not r or r["expires_at"] < now() or not pkce_matches(verifier, r["code_challenge"]):
            raise HTTPException(400, "Sign-in expired. Try again.")
        user = dict(db.one("SELECT * FROM users WHERE id=?", (r["user_id"],)))
        tok = new_session(user["id"])
        chars = merged_characters(user, refresh=True)
        # The app must now ask "Is this the right account?" showing battletag + characters.
        # "No" = POST /v1/auth/signout (and DELETE /v1/me if newAccount), then start again with switch=1.
        return {"sessionToken": tok, "expiresInDays": s.session_days, "newAccount": bool(r["new_account"]),
                "account": {"battletag": user["battletag"], "region": user["region"].upper()}, **chars}

    @app.post("/v1/auth/signout")
    def auth_signout(authorization: str = Header(None), user=Depends(current_user)):
        db.run("DELETE FROM sessions WHERE token_hash=?", (sha256(bearer(authorization)),))
        return {"ok": True}

    # ------------------------------------------------------------------ account and data (phone)
    @app.get("/v1/me")
    def me(user=Depends(current_user)):
        devices = db.one("SELECT COUNT(*) n FROM devices WHERE user_id=?", (user["id"],))["n"]
        return {"battletag": user["battletag"], "region": user["region"].upper(), "createdAt": user["created_at"],
                "linkedPCs": devices, "battlenetSignInNeeded": user_token(user) is None}

    @app.get("/v1/me/export")
    def me_export(user=Depends(current_user)):
        uid = user["id"]
        cache = {r["cache_key"]: {"fetchedAt": r["fetched_at"], "data": json.loads(r["body"])}
                 for r in db.q("SELECT * FROM bnet_cache WHERE user_id=?", (uid,))}
        return {"exportedAt": now(),
                "account": {"battletag": user["battletag"], "battlenetAccountId": user["bnet_id"],
                            "region": user["region"], "createdAt": user["created_at"], "lastSeenAt": user["last_seen_at"]},
                "linkedPCs": [dict(r) for r in db.q("SELECT id, name, method, uploader_version, created_at, last_sync_at "
                                                    "FROM devices WHERE user_id=?", (uid,))],
                "addonCharacters": addon_rows(uid), "battlenetCache": cache,
                "social": {t: [dict(r) for r in db.q(f"SELECT * FROM {t} WHERE user_id=?", (uid,))]
                           for t in ("social_runs", "social_endorsements", "social_duels")}}

    @app.delete("/v1/me")
    def me_delete(user=Depends(current_user)):
        social.forget_user_chars(db, user["id"])                # ladder names carry no account id
        db.run("DELETE FROM users WHERE id=?", (user["id"],))  # cascades to every table
        return {"ok": True, "deleted": True}

    # ------------------------------------------------------------------ characters (phone)
    @app.get("/v1/characters")
    def characters(refresh: int = 0, user=Depends(current_user)):
        return merged_characters(user, bool(refresh))

    @app.get("/v1/characters/{key}")
    def character(key: str, refresh: int = 0, user=Depends(current_user)):
        addon = addon_rows(user["id"])
        if key.startswith("addon-"):
            a = next((c for c in addon if "addon-" + c["key"] == key), None)
            if not a:
                raise HTTPException(404, "Character not found")
            return {"key": key, "battlenet": None, "addon": a, "attribution": ATTRIBUTION}
        listed, _, _ = account_characters(user)
        summary = next((c for c in listed if c["key"] == key), None)
        if not summary:
            raise HTTPException(404, "Character not found on this Battle.net account")
        ck = "char:" + key
        detail, at = db.cache_get(user["id"], ck)
        if detail is None or refresh or now() - at > s.account_cache_seconds:
            try:
                detail = bz.character(user["region"], summary["slug"])
                at = db.cache_put(user["id"], ck, detail)
            except BlizzardError as e:
                if e.status == 404:  # API terms 2.18: a character that no longer exists is deleted
                    db.run("DELETE FROM bnet_cache WHERE user_id=? AND cache_key=?", (user["id"], ck))
                    raise HTTPException(404, "Battle.net no longer has this character")
                if detail is None:
                    raise HTTPException(502, str(e))
        a = match_addon(addon, summary.get("first"), summary.get("level"))
        return {"key": key, "summary": summary, "battlenet": dict(detail, fetchedAt=at), "addon": a,
                "attribution": ATTRIBUTION}

    # ------------------------------------------------------------------ link codes
    @app.post("/v1/link-codes")
    def make_link_code(request: Request, user=Depends(current_user)):
        limit(request, "codes", 20, 3600)
        with db.tx():
            db.run("DELETE FROM link_codes WHERE user_id=? AND claimed_at IS NULL", (user["id"],))
            for _ in range(5):
                code = new_link_code()
                if not db.one("SELECT 1 FROM link_codes WHERE code=?", (normalize_code(code),)):
                    break
            exp = now() + s.link_code_minutes * 60
            db.run("INSERT INTO link_codes(code, user_id, created_at, expires_at) VALUES (?,?,?,?)",
                   (normalize_code(code), user["id"], now(), exp))
        return {"code": code, "expiresAt": exp, "inGameCommand": f"/waymark link {code}"}

    @app.post("/v1/link")
    async def link(request: Request):
        """Uploader: {"code", "uploaderVersion"} -> {"token"}. Same as waymark_uploader.py 0.2.x."""
        limit(request, "link", 10, 60)
        data = await body_json(request, 10_000)
        code = normalize_code(str(data.get("code") or ""))
        version = str(data.get("uploaderVersion") or "")
        name = str(data.get("deviceName") or "PC")
        t = now()
        with db.tx():
            r = db.one("SELECT * FROM link_codes WHERE code=?", (code,))
            if not r:
                raise HTTPException(404, "Unknown code. Get a new one in the app.")
            if r["claimed_at"] is None:
                if r["expires_at"] < t:
                    raise HTTPException(410, "This code has expired. Get a new one in the app.")
                dev_id, tok = new_device(r["user_id"], name, "code", version)
                db.run("UPDATE link_codes SET claimed_at=?, device_id=? WHERE code=?", (t, dev_id, code))
            elif t - r["claimed_at"] <= CLAIM_GRACE_SECONDS and r["device_id"]:
                # The uploader lost our first answer: give the same PC a fresh token.
                dev_id, tok = r["device_id"], new_token("wmd")
                if not db.run("UPDATE devices SET token_hash=? WHERE id=?", (sha256(tok), dev_id)):
                    raise HTTPException(410, "This code was already used. Get a new one in the app.")
            else:
                raise HTTPException(410, "This code was already used. Get a new one in the app.")
        u = db.one("SELECT battletag FROM users WHERE id=?", (r["user_id"],))
        return {"token": tok, "deviceId": dev_id, "battletag": u["battletag"] if u else None}

    # ------------------------------------------------------------------ sync (uploader)
    @app.post("/v1/sync")
    async def sync(request: Request, device=Depends(current_device)):
        if not limiter.allow("sync", device["id"], 30, 60):
            raise HTTPException(429, "Too many updates. Wait a minute.")
        data = await body_json(request, s.max_sync_bytes)
        chars = data.get("characters")
        if not isinstance(chars, list) or len(chars) > MAX_CHARACTERS:
            raise HTTPException(400, "characters must be a list")
        saved_at = data.get("savedAt") if isinstance(data.get("savedAt"), int) else None
        t = now()
        stored = 0
        with db.tx():
            for c in chars:
                if not isinstance(c, dict) or not isinstance(c.get("key"), str) or not c["key"].strip():
                    continue
                blob = json.dumps(c, ensure_ascii=False)
                if len(blob) > MAX_CHARACTER_BYTES:
                    continue
                key = c["key"][:80]
                prev = db.one("SELECT saved_at FROM addon_characters WHERE user_id=? AND char_key=?",
                              (device["user_id"], key))
                if prev and saved_at and prev["saved_at"] and prev["saved_at"] > saved_at:
                    continue  # an older save arrived late: keep the newer one
                level = c.get("level") if isinstance(c.get("level"), int) else None
                db.run("INSERT INTO addon_characters(user_id, char_key, device_id, name, level, data, saved_at, received_at) "
                       "VALUES (?,?,?,?,?,?,?,?) ON CONFLICT(user_id, char_key) DO UPDATE SET device_id=excluded.device_id, "
                       "name=excluded.name, level=excluded.level, data=excluded.data, saved_at=excluded.saved_at, "
                       "received_at=excluded.received_at",
                       (device["user_id"], key, device["id"], str(c.get("name") or "")[:60], level, blob, saved_at, t))
                stored += 1
            db.run("UPDATE devices SET last_sync_at=?, uploader_version=? WHERE id=?",
                   (t, str(data.get("uploaderVersion") or device["uploader_version"] or "")[:20], device["id"]))
            db.run("UPDATE users SET last_seen_at=? WHERE id=?", (t, device["user_id"]))
        res = {"ok": True, "characters": stored, "receivedAt": t}
        if isinstance(data.get("social"), dict):   # 0.3: runs, endorsements, duels, crowd counts (no notes, no bags)
            res["social"] = social.ingest(db, device["user_id"], data["social"], t)
        return res

    # ------------------------------------------------------------------ 0.3: checked endorsements, ladders, crowd
    def any_account(authorization: str = Header(None)):
        """The phone (session) or a linked PC (device token)."""
        tok = bearer(authorization)
        r = db.one("SELECT user_id FROM sessions WHERE token_hash=? AND expires_at > ?", (sha256(tok), now()))
        r = r or db.one("SELECT user_id FROM devices WHERE token_hash=?", (sha256(tok),))
        if not r:
            raise HTTPException(401, "Signed out. Sign in with Battle.net again.")
        return r["user_id"]

    @app.get("/v1/social")
    def social_summary(crowdZone: str = None, user_id=Depends(any_account)):
        return social.summary(db, user_id, now(), (crowdZone or "")[:60] or None)

    # ------------------------------------------------------------------ QR pairing
    @app.post("/v1/pair/start")
    async def pair_start(request: Request):
        """PC: {"deviceName", "uploaderVersion"} -> QR address, confirm code and a poll secret."""
        limit(request, "pair", 10, 60)
        data = await body_json(request, 10_000)
        pid, secret = new_id(16), new_token("wmp")
        confirm = new_link_code().split("-")[1][:4]
        exp = now() + s.pair_minutes * 60
        db.run("INSERT INTO pairings(id, poll_hash, confirm_code, device_name, uploader_version, status, created_at, expires_at) "
               "VALUES (?,?,?,?,?,?,?,?)", (pid, sha256(secret), confirm, str(data.get("deviceName") or "PC")[:60],
                                            str(data.get("uploaderVersion") or "")[:20], "pending", now(), exp))
        url = f"{s.public_url}/pair/{pid}"
        return {"pairId": pid, "pollSecret": secret, "confirmCode": confirm, "url": url,
                "qrSvg": f"{s.public_url}/v1/pair/{pid}/qr.svg", "expiresAt": exp, "pollEverySeconds": 2}

    def pairing(pid):
        r = db.one("SELECT * FROM pairings WHERE id=?", (pid,))
        if not r:
            raise HTTPException(404, "Unknown pairing")
        if r["expires_at"] < now() and r["status"] in ("pending", "approved"):
            db.run("UPDATE pairings SET status='expired' WHERE id=?", (pid,))
            r = db.one("SELECT * FROM pairings WHERE id=?", (pid,))
        return dict(r)

    @app.get("/v1/pair/{pid}/qr.svg")
    def pair_qr(pid: str):
        p = pairing(pid)
        if p["status"] != "pending":
            raise HTTPException(410, "This QR code is no longer valid")
        import io
        import qrcode
        import qrcode.image.svg
        img = qrcode.make(f"{s.public_url}/pair/{pid}", image_factory=qrcode.image.svg.SvgPathImage, box_size=12)
        buf = io.BytesIO()
        img.save(buf)
        return Response(buf.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})

    @app.get("/pair/{pid}", response_class=HTMLResponse)
    def pair_landing(pid: str):
        # A phone camera that scans the PC's QR code lands here: continue in the Waymark app or this browser.
        safe = urllib.parse.quote(pid, safe="")
        return HTMLResponse(PAIR_HTML.replace("{PID}", safe), headers={"Cache-Control": "no-store"})

    @app.get("/v1/pair/{pid}")
    def pair_info(pid: str, request: Request, user=Depends(current_user)):
        limit(request, "pairinfo", 30, 60)
        p = pairing(pid)
        return {"deviceName": p["device_name"], "confirmCode": p["confirm_code"], "status": p["status"],
                "expiresAt": p["expires_at"]}

    @app.post("/v1/pair/{pid}/approve")
    def pair_approve(pid: str, request: Request, user=Depends(current_user)):
        limit(request, "pairinfo", 30, 60)
        with db.tx():
            p = pairing(pid)
            if p["status"] != "pending":
                raise HTTPException(410, f"This pairing is {p['status']}")
            db.run("UPDATE pairings SET status='approved', user_id=? WHERE id=?", (user["id"], pid))
        return {"ok": True}

    @app.post("/v1/pair/{pid}/deny")
    def pair_deny(pid: str, user=Depends(current_user)):
        with db.tx():
            p = pairing(pid)
            if p["status"] in ("pending", "approved"):
                db.run("UPDATE pairings SET status='denied' WHERE id=?", (pid,))
        return {"ok": True}

    async def pair_secret_ok(pid, request):
        limit(request, "pairpoll", 120, 60)
        data = await body_json(request, 10_000)
        p = pairing(pid)
        if sha256(str(data.get("pollSecret") or "")) != p["poll_hash"]:
            raise HTTPException(403, "Wrong secret")
        return p

    @app.post("/v1/pair/{pid}/poll")
    async def pair_poll(pid: str, request: Request):
        """PC polls every 2 s. 'approved' carries the BattleTag so the PC can ask "Link to Andrei#2148?"."""
        p = await pair_secret_ok(pid, request)
        out = {"status": p["status"], "confirmCode": p["confirm_code"]}
        if p["status"] == "approved":
            u = db.one("SELECT battletag FROM users WHERE id=?", (p["user_id"],))
            out["battletag"] = u["battletag"] if u else None
        return out

    @app.post("/v1/pair/{pid}/confirm")
    async def pair_confirm(pid: str, request: Request):
        """PC said yes: returns the device token once, as {"token"} like /v1/link."""
        p = await pair_secret_ok(pid, request)
        with db.tx():
            p = pairing(pid)
            if p["status"] != "approved" or not p["user_id"]:
                raise HTTPException(409, f"This pairing is {p['status']}")
            dev_id, tok = new_device(p["user_id"], p["device_name"], "qr", p["uploader_version"])
            db.run("UPDATE pairings SET status='done' WHERE id=?", (pid,))
            u = db.one("SELECT battletag FROM users WHERE id=?", (p["user_id"],))
        return {"token": tok, "deviceId": dev_id, "battletag": u["battletag"] if u else None}

    # ------------------------------------------------------------------ linked PCs (phone)
    @app.get("/v1/devices")
    def devices(user=Depends(current_user)):
        rows = db.q("SELECT id, name, method, uploader_version, created_at, last_sync_at FROM devices "
                    "WHERE user_id=? ORDER BY created_at", (user["id"],))
        return {"devices": [{"id": r["id"], "name": r["name"], "method": r["method"],
                             "uploaderVersion": r["uploader_version"], "linkedAt": r["created_at"],
                             "lastSyncAt": r["last_sync_at"]} for r in rows]}

    @app.delete("/v1/devices/{dev_id}")
    def device_delete(dev_id: str, delete_data: int = 0, user=Depends(current_user)):
        with db.tx():
            n = db.run("DELETE FROM devices WHERE id=? AND user_id=?", (dev_id, user["id"]))
            if not n:
                raise HTTPException(404, "Not found")
            if delete_data:
                db.run("DELETE FROM addon_characters WHERE user_id=? AND device_id=?", (user["id"], dev_id))
        return {"ok": True}

    # ------------------------------------------------------------------ phone web app (/app/)
    def webapp_file(name, ctype):
        return FileResponse(os.path.join(WEBAPP_DIR, name), media_type=ctype,
                            headers={"Content-Security-Policy": WEBAPP_CSP, "Cache-Control": "no-cache",
                                     "X-Content-Type-Options": "nosniff"})

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/app/", 302)

    @app.get("/app", include_in_schema=False)
    def app_no_slash(request: Request):
        q = request.url.query
        return RedirectResponse("/app/" + ("?" + q if q else ""), 302)

    @app.get("/app/", include_in_schema=False)
    def app_index():
        return webapp_file("index.html", "text/html; charset=utf-8")

    @app.get("/app/{name}", include_in_schema=False)
    def app_static(name: str):
        if name not in WEBAPP_FILES:
            raise HTTPException(404, "Not found")
        return webapp_file(name, WEBAPP_FILES[name])

    # ------------------------------------------------------------------ local testing only
    if s.fake_blizzard:
        from .dev_pages import register_dev_pages
        register_dev_pages(app, s)

    @app.exception_handler(HTTPException)
    async def http_error(_req, exc: HTTPException):
        return JSONResponse({"error": exc.detail}, status_code=exc.status_code, headers=exc.headers)

    return app


PRIVACY_HTML = """<!doctype html><meta name=viewport content='width=device-width'><title>Waymark privacy</title>
<body style="font-family:system-ui;max-width:640px;margin:24px auto;padding:0 16px;line-height:1.5">
<h1>Privacy (draft)</h1>
<p><b>Draft for review before launch.</b> Waymark towards Forever is unofficial and not affiliated with Blizzard.</p>
<h3>What we store</h3><ul>
<li>Your Battle.net account ID and BattleTag, and the region you play on.</li>
<li>A Battle.net access token (encrypted, expires after about 24 hours). We never see your password.</li>
<li>Your character list and details from the Battle.net API, refreshed and never kept longer than 30 days.</li>
<li>What the Waymark game add-on saves about your own characters, sent by your PC when you log out.</li>
<li>The PCs you linked: a name you can see, and when they last sent an update.</li></ul>
<h3>What we never store</h3><p>Your password, chat, other players, payment details, or anything outside the add-on's own file.</p>
<h3>Where</h3><p>On one server in the European Union. We do not sell or share your data with anyone, and show no ads.</p>
<h3>Your choices</h3><p>In the app: My Account &gt; Download my data, Unlink a PC, or Delete my data (deletes everything at once).
Accounts unused for 12 months are deleted automatically.</p></body>"""


def bounce_html(to):
    import html as _h
    link = _h.escape(to, quote=True)
    js = json.dumps(to).replace("<", "\\u003c")
    return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
            "<title>Back to Waymark</title><body style='font-family:system-ui;background:#0B1020;color:#E9EDF7;"
            "padding:28px;text-align:center'><h2>Signed in with Battle.net</h2>"
            "<p style='color:#A3AECB'>Going back to the Waymark app&hellip;</p>"
            f"<a href=\"{link}\" style='display:block;max-width:360px;margin:20px auto;padding:14px;border-radius:12px;"
            "background:#F2A93B;color:#1B1305;font-weight:700;text-decoration:none'>Open the Waymark app</a>"
            f"<script>location.replace({js})</script></body>")


PAIR_HTML = """<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Link your PC · Waymark</title>
<body style="font-family:system-ui;background:#0B1020;color:#E9EDF7;padding:24px;max-width:480px;margin:0 auto;line-height:1.5">
<h2>Link your PC to Waymark</h2>
<p style="color:#A3AECB">Your PC asked to join your Waymark account. Continue in the Waymark app, or in this browser.</p>
<a href="waymark://pair?id={PID}" style="display:block;padding:14px;border-radius:12px;background:#F2A93B;color:#1B1305;font-weight:700;text-align:center;text-decoration:none;margin:12px 0">Open in the Waymark app</a>
<a href="/app/#/pair/{PID}" style="display:block;padding:12px;border-radius:12px;border:1px solid #33406A;color:#E9EDF7;text-align:center;text-decoration:none">Continue in this browser</a>
<p style="font-size:12px;color:#6E7998;margin-top:24px">Unofficial companion for World of Warcraft: Forever. Not affiliated with Blizzard Entertainment.</p></body>"""
