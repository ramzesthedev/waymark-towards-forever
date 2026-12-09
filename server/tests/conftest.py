import base64
import hashlib
import os
import secrets
import sys
import urllib.parse

import pytest
from fastapi.testclient import TestClient

HERE = os.path.dirname(os.path.abspath(__file__))
SERVER = os.path.dirname(HERE)
SOURCE = os.path.dirname(SERVER)
sys.path.insert(0, SERVER)
sys.path.insert(0, os.path.join(SOURCE, "pc-app"))
sys.path.insert(0, os.path.join(SERVER, "clients"))

from waymark_server.app import create_app  # noqa: E402
from waymark_server.config import Settings  # noqa: E402
from waymark_server.fake_blizzard import FakeBattleNet  # noqa: E402

SAMPLE_SV = os.path.join(SOURCE, "tests", "WaymarkTowardsForever.lua")
APP_REDIRECT = "waymark://auth"
PUBLIC = "http://testserver"


def make_settings(tmp_path, **kw):
    s = Settings(public_url=PUBLIC, bnet_client_id="cid", bnet_client_secret="csecret",
                 data_dir=str(tmp_path), background_jobs=False)
    for k, v in kw.items():
        setattr(s, k, v)
    return s


@pytest.fixture
def fake():
    return FakeBattleNet()


@pytest.fixture
def client(tmp_path, fake):
    app = create_app(make_settings(tmp_path), blizzard_transport=fake.transport())
    with TestClient(app) as c:
        c.fake = fake
        yield c


def pkce():
    v = secrets.token_urlsafe(48)
    c = base64.urlsafe_b64encode(hashlib.sha256(v.encode()).digest()).rstrip(b"=").decode()
    return v, c


def app_return(r):
    """Where the callback sends the player: a 302 for web addresses, a page with a link for waymark://."""
    if r.status_code == 302:
        return r.headers["location"]
    assert r.status_code == 200, r.text
    import html as _h, re as _re
    return _h.unescape(_re.search(r'<a href="([^"]+)"', r.text).group(1))


def sign_in(c, switch=0):
    """Runs the whole phone sign-in; returns (session json, headers)."""
    verifier, challenge = pkce()
    r = c.get("/v1/auth/battlenet/start", params={"app_redirect": APP_REDIRECT, "code_challenge": challenge,
                                                  "region": "eu", "switch": switch}, follow_redirects=False)
    assert r.status_code == 302, r.text
    q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(r.headers["location"]).query))
    r = c.get("/v1/auth/battlenet/callback", params={"code": "fake-code", "state": q["state"]}, follow_redirects=False)
    back = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(app_return(r)).query))
    r = c.post("/v1/auth/session", json={"ticket": back["ticket"], "codeVerifier": verifier})
    assert r.status_code == 200, r.text
    j = r.json()
    return j, {"Authorization": "Bearer " + j["sessionToken"]}
