import json
import os
import threading
import time
import urllib.parse

import pytest
import uvicorn

import waymark_uploader as wu
from conftest import APP_REDIRECT, PUBLIC, SAMPLE_SV, app_return, make_settings, pkce, sign_in
from waymark_server.app import create_app
from waymark_server.fake_blizzard import FakeBattleNet
from waymark_server.security import normalize_code


def sample_payload(link_code=None):
    with open(SAMPLE_SV, encoding="utf-8") as f:
        sv = wu.parse_saved_variables(f.read())
    p = wu.build_payload(sv, os.path.getmtime(SAMPLE_SV))
    p["linkCode"] = link_code
    return p


# ---------------------------------------------------------------- sign-in
def test_signin_shows_account_and_characters(client):
    j, h = sign_in(client)
    assert j["account"] == {"battletag": "Andrei#2148", "region": "EU"}
    assert j["newAccount"] is True
    names = {c["name"] for c in j["characters"]}
    assert names == {"Andrei Lightfoot", "Mira Ashvale"}
    assert "Blizzard" in j["attribution"]
    # second sign-in: same account, not new
    j2, _ = sign_in(client)
    assert j2["newAccount"] is False


def test_start_sends_player_to_battlenet_with_our_client(client):
    _, ch = pkce()
    r = client.get("/v1/auth/battlenet/start", params={"app_redirect": APP_REDIRECT, "code_challenge": ch, "switch": 1},
                   follow_redirects=False)
    u = urllib.parse.urlsplit(r.headers["location"])
    q = dict(urllib.parse.parse_qsl(u.query))
    assert u.netloc == "oauth.battle.net" and q["client_id"] == "cid"
    assert q["scope"] == "openid wow.profile" and q["prompt"] == "login"
    assert q["redirect_uri"] == "http://testserver/v1/auth/battlenet/callback"
    assert "csecret" not in r.headers["location"]


def test_unknown_app_redirect_refused(client):
    _, ch = pkce()
    r = client.get("/v1/auth/battlenet/start", params={"app_redirect": "https://evil.example/x", "code_challenge": ch})
    assert r.status_code == 400


def test_ticket_needs_matching_pkce_and_is_single_use(client):
    v, ch = pkce()
    r = client.get("/v1/auth/battlenet/start", params={"app_redirect": APP_REDIRECT, "code_challenge": ch},
                   follow_redirects=False)
    state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["location"]).query))["state"]
    r = client.get("/v1/auth/battlenet/callback", params={"code": "fake-code", "state": state}, follow_redirects=False)
    ticket = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(app_return(r)).query))["ticket"]
    other_v, _ = pkce()
    assert client.post("/v1/auth/session", json={"ticket": ticket, "codeVerifier": other_v}).status_code == 400
    # the failed try used the ticket up
    assert client.post("/v1/auth/session", json={"ticket": ticket, "codeVerifier": v}).status_code == 400
    # state is single use too
    r = client.get("/v1/auth/battlenet/callback", params={"code": "fake-code", "state": state}, follow_redirects=False)
    assert r.status_code == 400


def test_cancel_on_battlenet_returns_error_to_app(client):
    _, ch = pkce()
    r = client.get("/v1/auth/battlenet/start", params={"app_redirect": APP_REDIRECT, "code_challenge": ch,
                                                       "app_state": "xyz"}, follow_redirects=False)
    state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["location"]).query))["state"]
    r = client.get("/v1/auth/battlenet/callback", params={"error": "access_denied", "state": state}, follow_redirects=False)
    assert app_return(r).startswith("waymark://auth?")
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(app_return(r)).query))
    assert q == {"error": "access_denied", "app_state": "xyz"}


def test_blizzard_token_encrypted_at_rest(client):
    sign_in(client)
    row = client.app.state.db.one("SELECT enc_token FROM bnet_tokens")
    assert "user-token" not in row["enc_token"]


def test_wrong_account_flow_deletes_new_account(client):
    j, h = sign_in(client)
    assert client.delete("/v1/me", headers=h).json()["deleted"]
    assert client.get("/v1/me", headers=h).status_code == 401
    assert client.app.state.db.one("SELECT COUNT(*) n FROM users")["n"] == 0


def test_signout(client):
    _, h = sign_in(client)
    assert client.post("/v1/auth/signout", headers=h).status_code == 200
    assert client.get("/v1/me", headers=h).status_code == 401


# ---------------------------------------------------------------- link code + sync
def test_link_code_and_sync_with_uploader_payload(client):
    _, h = sign_in(client)
    code = client.post("/v1/link-codes", headers=h).json()
    assert code["code"].startswith("WMF-") and len(code["code"]) == 10
    assert code["inGameCommand"] == f"/waymark link {code['code']}"
    # the addon accepts 6-12 characters A-Z, 0-9 and '-'
    assert 6 <= len(code["code"]) <= 12
    tok = client.post("/v1/link", json={"code": code["code"].lower(), "uploaderVersion": "0.2.0"}).json()["token"]
    r = client.post("/v1/sync", json=sample_payload(code["code"]), headers={"Authorization": "Bearer " + tok})
    assert r.status_code == 200 and r.json()["characters"] >= 1
    chars = client.get("/v1/characters", headers=h).json()["characters"]
    andrei = next(c for c in chars if c["name"] == "Andrei Lightfoot")
    assert andrei["sources"] == ["battlenet", "addon"]
    detail = client.get(f"/v1/characters/{andrei['key']}", headers=h).json()
    assert detail["battlenet"]["profile"]["level"] == 15
    assert detail["addon"]["name"] == "Andrei"
    assert detail["addon"]["quests"]


def test_code_single_use_with_short_retry_window(client):
    _, h = sign_in(client)
    code = client.post("/v1/link-codes", headers=h).json()["code"]
    t1 = client.post("/v1/link", json={"code": code}).json()["token"]
    # uploader retried because the first answer was lost: same PC, new token, old one stops working
    t2 = client.post("/v1/link", json={"code": code}).json()["token"]
    assert t1 != t2
    assert client.post("/v1/sync", json={"characters": []}, headers={"Authorization": "Bearer " + t1}).status_code == 401
    assert client.post("/v1/sync", json={"characters": []}, headers={"Authorization": "Bearer " + t2}).status_code == 200
    assert len(client.get("/v1/devices", headers=h).json()["devices"]) == 1
    # after the window the code is dead
    client.app.state.db.run("UPDATE link_codes SET claimed_at = claimed_at - 700")
    assert client.post("/v1/link", json={"code": code}).status_code == 410


def test_expired_and_unknown_codes(client):
    _, h = sign_in(client)
    code = client.post("/v1/link-codes", headers=h).json()["code"]
    client.app.state.db.run("UPDATE link_codes SET expires_at = 0")
    assert client.post("/v1/link", json={"code": code}).status_code == 410
    assert client.post("/v1/link", json={"code": "WMF-AAAAAA"}).status_code == 404


def test_new_code_replaces_unused_one(client):
    _, h = sign_in(client)
    c1 = client.post("/v1/link-codes", headers=h).json()["code"]
    client.post("/v1/link-codes", headers=h)
    assert client.post("/v1/link", json={"code": c1}).status_code == 404


def test_link_is_rate_limited(client):
    codes = [client.post("/v1/link", json={"code": f"WMF-AAAA{i:02d}"}).status_code for i in range(12)]
    assert 429 in codes


def test_normalize_code():
    assert normalize_code("wmf-7k3q9p") == normalize_code("WMF7K3Q9P") == normalize_code(" 7k3q9p ") == "WMF7K3Q9P"


def test_sync_rejects_bad_token_and_huge_body(client):
    assert client.post("/v1/sync", json={"characters": []}).status_code == 401
    assert client.post("/v1/sync", json={"characters": []}, headers={"Authorization": "Bearer nope"}).status_code == 401
    _, h = sign_in(client)
    code = client.post("/v1/link-codes", headers=h).json()["code"]
    tok = client.post("/v1/link", json={"code": code}).json()["token"]
    big = {"characters": [{"key": "x", "blob": "a" * 1_100_000}]}
    assert client.post("/v1/sync", json=big, headers={"Authorization": "Bearer " + tok}).status_code == 413


def test_older_save_does_not_overwrite_newer(client):
    _, h = sign_in(client)
    tok = client.post("/v1/link", json={"code": client.post("/v1/link-codes", headers=h).json()["code"]}).json()["token"]
    auth = {"Authorization": "Bearer " + tok}
    client.post("/v1/sync", json={"savedAt": 2000, "characters": [{"key": "k", "name": "Andrei", "level": 16}]}, headers=auth)
    client.post("/v1/sync", json={"savedAt": 1000, "characters": [{"key": "k", "name": "Andrei", "level": 15}]}, headers=auth)
    row = client.app.state.db.one("SELECT level FROM addon_characters")
    assert row["level"] == 16


# ---------------------------------------------------------------- QR pairing
def test_qr_pairing_flow(client):
    _, h = sign_in(client)
    st = client.post("/v1/pair/start", json={"deviceName": "VICTOR-PC", "uploaderVersion": "0.3.0"}).json()
    assert st["url"].endswith("/pair/" + st["pairId"])
    svg = client.get(f"/v1/pair/{st['pairId']}/qr.svg")
    assert svg.status_code == 200 and svg.text.lstrip().startswith("<?xml") or "<svg" in svg.text
    secret = {"pollSecret": st["pollSecret"]}
    assert client.post(f"/v1/pair/{st['pairId']}/poll", json=secret).json()["status"] == "pending"
    assert client.post(f"/v1/pair/{st['pairId']}/poll", json={"pollSecret": "wrong"}).status_code == 403
    # phone side
    info = client.get(f"/v1/pair/{st['pairId']}", headers=h).json()
    assert info["deviceName"] == "VICTOR-PC" and info["confirmCode"] == st["confirmCode"]
    # confirming before approval fails
    assert client.post(f"/v1/pair/{st['pairId']}/confirm", json=secret).status_code == 409
    assert client.post(f"/v1/pair/{st['pairId']}/approve", headers=h).status_code == 200
    poll = client.post(f"/v1/pair/{st['pairId']}/poll", json=secret).json()
    assert poll == {"status": "approved", "confirmCode": st["confirmCode"], "battletag": "Andrei#2148"}
    got = client.post(f"/v1/pair/{st['pairId']}/confirm", json=secret).json()
    assert got["token"].startswith("wmd_")
    assert client.post(f"/v1/pair/{st['pairId']}/confirm", json=secret).status_code == 409  # only once
    r = client.post("/v1/sync", json=sample_payload(None), headers={"Authorization": "Bearer " + got["token"]})
    assert r.status_code == 200
    devs = client.get("/v1/devices", headers=h).json()["devices"]
    assert devs[0]["method"] == "qr" and devs[0]["name"] == "VICTOR-PC"


def test_pairing_deny_and_expiry(client):
    _, h = sign_in(client)
    st = client.post("/v1/pair/start", json={}).json()
    client.post(f"/v1/pair/{st['pairId']}/deny", headers=h)
    assert client.post(f"/v1/pair/{st['pairId']}/poll", json={"pollSecret": st["pollSecret"]}).json()["status"] == "denied"
    st2 = client.post("/v1/pair/start", json={}).json()
    client.app.state.db.run("UPDATE pairings SET expires_at = 0 WHERE id=?", (st2["pairId"],))
    assert client.post(f"/v1/pair/{st2['pairId']}/approve", headers=h).status_code == 410
    assert client.get(f"/v1/pair/{st2['pairId']}/qr.svg").status_code == 410


def test_pair_needs_signed_in_phone(client):
    st = client.post("/v1/pair/start", json={}).json()
    assert client.post(f"/v1/pair/{st['pairId']}/approve").status_code == 401


# ---------------------------------------------------------------- privacy
def test_export_and_delete_everything(client):
    _, h = sign_in(client)
    tok = client.post("/v1/link", json={"code": client.post("/v1/link-codes", headers=h).json()["code"]}).json()["token"]
    client.post("/v1/sync", json=sample_payload(), headers={"Authorization": "Bearer " + tok})
    ex = client.get("/v1/me/export", headers=h).json()
    assert ex["account"]["battletag"] == "Andrei#2148" and ex["addonCharacters"] and ex["linkedPCs"]
    assert client.delete("/v1/me", headers=h).status_code == 200
    db = client.app.state.db
    for table in ("users", "sessions", "devices", "addon_characters", "bnet_cache", "bnet_tokens", "link_codes"):
        assert db.one(f"SELECT COUNT(*) n FROM {table}")["n"] == 0, table
    assert client.post("/v1/sync", json={"characters": []}, headers={"Authorization": "Bearer " + tok}).status_code == 401


def test_unlink_pc_with_its_data(client):
    _, h = sign_in(client)
    tok = client.post("/v1/link", json={"code": client.post("/v1/link-codes", headers=h).json()["code"]}).json()["token"]
    client.post("/v1/sync", json=sample_payload(), headers={"Authorization": "Bearer " + tok})
    dev = client.get("/v1/devices", headers=h).json()["devices"][0]
    assert client.delete(f"/v1/devices/{dev['id']}?delete_data=1", headers=h).status_code == 200
    assert client.post("/v1/sync", json={"characters": []}, headers={"Authorization": "Bearer " + tok}).status_code == 401
    assert client.app.state.db.one("SELECT COUNT(*) n FROM addon_characters")["n"] == 0


def test_battlenet_data_older_than_30_days_is_purged(client):
    sign_in(client)
    db = client.app.state.db
    assert db.one("SELECT COUNT(*) n FROM bnet_cache")["n"] >= 1
    db.run("UPDATE bnet_cache SET fetched_at = fetched_at - 31*86400")
    out = db.purge(int(time.time()))
    assert out["bnet_cache"] >= 1


def test_deleted_character_is_dropped(client):
    _, h = sign_in(client)
    key = next(c["key"] for c in client.get("/v1/characters", headers=h).json()["characters"] if c["name"].startswith("Mira"))
    assert client.get(f"/v1/characters/{key}", headers=h).status_code == 200
    client.fake.deleted.add("mira-ashvale")
    assert client.get(f"/v1/characters/{key}?refresh=1", headers=h).status_code == 404
    client.get("/v1/characters?refresh=1", headers=h)
    keys = [r["cache_key"] for r in client.app.state.db.q("SELECT cache_key FROM bnet_cache")]
    assert not any("mira" in k for k in keys)


def test_expired_battlenet_token_asks_to_sign_in_again(client):
    _, h = sign_in(client)
    db = client.app.state.db
    db.run("UPDATE bnet_tokens SET expires_at = 0")
    r = client.get("/v1/characters?refresh=1", headers=h).json()
    assert r["battlenetSignInNeeded"] is True and r["characters"]  # cached list still shown


def test_session_and_device_tokens_stored_hashed(client):
    j, h = sign_in(client)
    tok = client.post("/v1/link", json={"code": client.post("/v1/link-codes", headers=h).json()["code"]}).json()["token"]
    dump = "\n".join(str(tuple(r)) for t in ("sessions", "devices") for r in client.app.state.db.q(f"SELECT * FROM {t}"))
    assert j["sessionToken"] not in dump and tok not in dump


# ---------------------------------------------------------------- real uploader + pairing client over HTTP
@pytest.fixture
def live(tmp_path):
    fake = FakeBattleNet()
    s = make_settings(tmp_path)
    port = 18000 + os.getpid() % 1000
    s.public_url = f"http://127.0.0.1:{port}"
    app = create_app(s, blizzard_transport=fake.transport())
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    for _ in range(100):
        if server.started:
            break
        time.sleep(0.05)
    from fastapi.testclient import TestClient
    phone = TestClient(app)
    yield s.public_url, phone
    server.should_exit = True
    th.join(5)


def test_unchanged_uploader_links_and_syncs(live, tmp_path, monkeypatch):
    api, phone = live
    _, h = sign_in(phone)
    code = phone.post("/v1/link-codes", headers=h).json()["code"]
    monkeypatch.setattr(wu, "CONFIG_PATH", str(tmp_path / "cfg.json"))
    cfg = {}
    answer = wu.send(sample_payload(code), api, cfg)
    assert answer["ok"] and cfg["token"].startswith("wmd_")
    # second update reuses the token (no new /v1/link)
    assert wu.send(sample_payload(code), api, cfg)["ok"]
    assert len(phone.get("/v1/devices", headers=h).json()["devices"]) == 1


def test_pairing_client_then_unchanged_uploader(live, tmp_path, monkeypatch):
    import pc_pairing
    api, phone = live
    _, h = sign_in(phone)
    seen = {}

    def show(url, qr, confirm):
        seen["id"] = url.rsplit("/", 1)[1]
        seen["confirm"] = confirm
        # the phone scans the QR and approves
        assert phone.get(f"/v1/pair/{seen['id']}", headers=h).json()["confirmCode"] == confirm
        phone.post(f"/v1/pair/{seen['id']}/approve", headers=h)

    cfg_path = str(tmp_path / "cfg.json")
    dev = pc_pairing.pair_with_phone(api, "TEST-PC", show, lambda tag: tag == "Andrei#2148",
                                     config_path=cfg_path, sleep=lambda s: None)
    assert dev
    cfg = json.load(open(cfg_path))
    monkeypatch.setattr(wu, "CONFIG_PATH", cfg_path)
    assert wu.send(sample_payload(None), api, cfg)["ok"]   # no in-game code needed


def test_healthz_and_info(client):
    assert client.get("/healthz").json()["ok"]
    assert client.get("/v1/info").json()["defaultRegion"] == "eu"
    assert "Delete my data" in client.get("/privacy").text


# ---------------------------------------------------------------- 0.2.0: phone web app and away-from-home use
def test_web_app_is_served_with_strict_headers(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/app/"
    r = client.get("/app/")
    assert r.status_code == 200 and "Waymark" in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    for name in ("app.js", "app.css", "jsQR.min.js", "icon.png"):
        assert client.get("/app/" + name).status_code == 200
    assert client.get("/app/../waymark_server/app.py").status_code == 404
    assert client.get("/app/secret.py").status_code == 404


def test_browser_sign_in_returns_to_web_app_with_302(client):
    v, ch = pkce()
    r = client.get("/v1/auth/battlenet/start", params={"app_redirect": PUBLIC + "/app/", "code_challenge": ch},
                   follow_redirects=False)
    assert r.status_code == 302
    state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["location"]).query))["state"]
    r = client.get("/v1/auth/battlenet/callback", params={"code": "fake-code", "state": state}, follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].startswith(PUBLIC + "/app/?ticket=")
    ticket = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["location"]).query))["ticket"]
    assert client.post("/v1/auth/session", json={"ticket": ticket, "codeVerifier": v}).status_code == 200


def test_app_sign_in_shows_return_page_with_button(client):
    _, ch = pkce()
    r = client.get("/v1/auth/battlenet/start", params={"app_redirect": APP_REDIRECT, "code_challenge": ch},
                   follow_redirects=False)
    state = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["location"]).query))["state"]
    r = client.get("/v1/auth/battlenet/callback", params={"code": "fake-code", "state": state}, follow_redirects=False)
    assert r.status_code == 200 and "Open the Waymark app" in r.text and "location.replace(" in r.text
    assert r.headers["cache-control"] == "no-store"


def test_other_web_addresses_still_refused(client):
    _, ch = pkce()
    r = client.get("/v1/auth/battlenet/start", params={"app_redirect": "https://evil.example/app/", "code_challenge": ch},
                   follow_redirects=False)
    assert r.status_code == 400


def test_pair_landing_offers_app_and_browser(client):
    start = client.post("/v1/pair/start", json={"deviceName": "Desk PC"}).json()
    r = client.get(f"/pair/{start['pairId']}")
    assert f"waymark://pair?id={start['pairId']}" in r.text and f"/app/#/pair/{start['pairId']}" in r.text


def test_link_answers_carry_battletag(client):
    j, h = sign_in(client)
    code = client.post("/v1/link-codes", headers=h).json()["code"]
    r = client.post("/v1/link", json={"code": code, "uploaderVersion": "0.5.0", "deviceName": "Desk PC"}).json()
    assert r["battletag"] == j["account"]["battletag"] and r["token"]
    start = client.post("/v1/pair/start", json={"deviceName": "Laptop"}).json()
    client.post(f"/v1/pair/{start['pairId']}/approve", headers=h)
    got = client.post(f"/v1/pair/{start['pairId']}/confirm", json={"pollSecret": start["pollSecret"]}).json()
    assert got["battletag"] == j["account"]["battletag"]
