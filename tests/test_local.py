"""Tests the local test app against a fake Blizzard API and a real addon save file."""
import http.client, json, os, shutil, sys, tempfile, threading, unittest, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "pc-app"))
import waymark_local as wl  # noqa: E402

CALLS = []
H = "https://eu.api.blizzard.com"
PROFILE = H + "/profile/wow/character/andrei-stormvale"


def fake_fetch(url, token=None, form=None, basic=None):
    CALLS.append((url, token, form, basic))
    assert "access_token" not in url
    if url == wl.TOKEN_URL:
        assert basic == ("cid", "secret")
        if form["grant_type"] == "client_credentials":
            return 200, {"access_token": "APP", "expires_in": 86399}
        if form["grant_type"] == "authorization_code" and form["code"] in ("good", "other"):
            assert form["redirect_uri"].endswith("/callback")
            return 200, {"access_token": "USER" if form["code"] == "good" else "USER2", "expires_in": 86399}
        return 400, {"error": "invalid_grant"}
    if url in wl.USERINFO_URLS:
        if url != wl.USERINFO_URLS[0]:
            raise AssertionError("first userinfo address should have worked")
        return 200, ({"sub": "111", "id": 111, "battletag": "Andrei#2417"} if token == "USER"
                     else {"sub": "222", "id": 222, "battletag": "Mira#5531"})
    u = urllib.parse.urlsplit(url)
    q = dict(urllib.parse.parse_qsl(u.query))
    assert q["namespace"] == "profile-forever-eu" and q["locale"] == "en_GB", url
    if u.path == "/profile/user/wow":
        assert token in ("USER", "USER2")
        if token == "USER2":
            return 200, {"wow_accounts": [{"id": 2, "characters": [{"character": {"href": H + "/profile/wow/character/mira-ashgrove?namespace=profile-forever-eu"},
                         "name": "Mira", "surname": "Ashgrove", "level": 12, "playable_class": {"name": "Mage"}}]}]}
        return 200, {"wow_accounts": [{"id": 1, "characters": [{
            "character": {"href": PROFILE + "?namespace=profile-forever-eu"}, "name": "Andrei", "surname": "Stormvale",
            "level": 15, "playable_class": {"name": "Hunter"}, "playable_race": {"name": "Human"},
            "faction": {"type": "ALLIANCE", "name": "Alliance"}, "ruleset": {"name": "Normal"}}]}]}
    assert token == "APP", (url, token)
    if u.path == "/profile/wow/character/andrei-stormvale":
        return 200, {"name": "Andrei", "surname": "Stormvale", "level": 15, "character_class": {"name": "Hunter"},
                     "race": {"name": "Human"}, "faction": {"name": "Alliance"}, "guild": {"name": "Lanternwatch"},
                     "ruleset": {"name": "Normal"}, "equipped_item_level": 13, "last_login_timestamp": 1733390000000,
                     "equipment": {"href": PROFILE + "/equipment?namespace=profile-forever-eu"}}
    if u.path.endswith("/equipment"):
        return 200, {"equipped_items": [
            {"slot": {"type": "CHEST", "name": "Chest"}, "name": "Embossed Leather Vest", "quality": {"type": "COMMON"}, "level": {"value": 12},
             "durability": {"value": 52, "display_string": "Durability 52 / 70"}},
            {"slot": {"type": "RANGED", "name": "Ranged"}, "name": "Laminated Recurve Bow", "quality": {"type": "UNCOMMON"}, "level": {"value": 18}}]}
    if u.path.endswith("/professions"):
        return 200, {"primaries": [{"profession": {"name": "Skinning"}, "skill_points": 72, "max_skill_points": 150},
                                   {"profession": {"name": "Leatherworking"}, "tiers": [{"skill_points": 60, "max_skill_points": 150,
                                                                                         "known_recipes": [{"id": 1}, {"id": 2}]}]}]}
    if u.path.endswith("/specializations"):
        return 200, {"specialization_groups": [{"is_active": True, "specializations": [
            {"specialization_name": "Beast Mastery", "spent_points": 6, "talents": [{"talent": {"name": "Endurance Training"}, "talent_rank": 5},
                                                                                {"talent": {"name": "Improved Aspect of the Hawk"}, "talent_rank": 1}]}]}]}
    if u.path.endswith("/statistics"):
        return 200, {"health": 412, "power": 380, "power_type": {"name": "Mana"}, "agility": {"base": 40, "effective": 46}, "armor": {"effective": 310}}
    return 404, {"code": 404, "type": "BLZWEBAPI00000404", "detail": "Not Found"}


class LocalAppTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        wl.FETCH = fake_fetch
        cls.tmp = tempfile.mkdtemp()
        sv_dir = os.path.join(cls.tmp, "wow", "_forever_", "WTF", "Account", "ACC", "SavedVariables")
        os.makedirs(sv_dir)
        shutil.copy(os.path.join(ROOT, "tests", "WaymarkTowardsForever.lua"), os.path.join(sv_dir, "WaymarkTowardsForever.lua"))
        store = wl.Store(os.path.join(cls.tmp, "battlenet.json"))
        cls.server, cls.app = wl.make_server(0, False, os.path.join(cls.tmp, "wow"), store)
        cls.port = cls.server.server_address[1]
        wl.Handler.redirect_uri = f"http://localhost:{cls.port}/callback"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        shutil.rmtree(cls.tmp)

    def req(self, method, path, body=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {"Content-Type": "application/x-www-form-urlencoded", "Origin": f"http://127.0.0.1:{self.port}"} if body else {}
        c.request(method, path, body=urllib.parse.urlencode(body) if body else None, headers=headers)
        r = c.getresponse()
        return r.status, r.getheader("Location"), r.read().decode()

    def test_full_flow(self):
        st, _, body = self.req("GET", "/")
        self.assertIn("Create Client", body)
        self.assertIn(f"http://localhost:{self.port}/callback", body)
        st, loc, _ = self.req("POST", "/setup", {"client_id": "cid", "client_secret": "secret", "region": "eu"})
        self.assertEqual(st, 303)
        st, _, body = self.req("GET", "/")
        self.assertIn("Sign in with Battle.net", body)
        self.assertIn("Found by the game addon", body)          # addon works before sign-in
        st, loc, _ = self.req("GET", "/login")
        self.assertEqual(st, 303)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(loc).query))
        self.assertTrue(loc.startswith(wl.AUTHORIZE_URL))
        self.assertEqual(q["scope"], "openid wow.profile")
        self.assertNotIn("prompt", q)
        self.assertEqual(q["client_id"], "cid")
        st, loc, _ = self.req("GET", "/callback?code=good&state=wrong")
        self.assertEqual(st, 400)                                # forged state refused
        st, loc, _ = self.req("GET", "/callback?" + urllib.parse.urlencode({"code": "good", "state": q["state"]}))
        self.assertEqual((st, loc), (303, "/confirm"))
        st, loc, _ = self.req("GET", "/")
        self.assertEqual((st, loc), (303, "/confirm"))          # must confirm the account first
        st, _, body = self.req("GET", "/confirm")
        for want in ["Is this the right Battle.net account?", "Andrei#2417", "Andrei Stormvale", "1 Forever character found", "No, use a different account"]:
            self.assertIn(want, body, want)
        self.assertNotIn("straight back in", body)
        st, loc, _ = self.req("POST", "/confirm", {"ok": "1"})
        self.assertEqual(st, 303)
        st, _, body = self.req("GET", "/")
        self.assertIn("Signed in as Andrei#2417", body)
        self.assertIn("Use a different Battle.net account", body)
        self.assertIn("Andrei Stormvale", body)
        self.assertIn("Live Sync on", body)
        self.assertNotIn("addon-Player-0000-0A1B2C3D", body)     # same character is merged, not listed twice
        self.assertIn("addon-Player-0000-ALT", body)             # the alt only the add-on knows is listed
        self.assertIn("Your Waymark tools", body)
        st, _, body = self.req("GET", "/c/eu-andrei-stormvale")
        for want in ["Embossed Leather Vest", "Laminated Recurve Bow", "#1EFF00", "Durability 52 / 70", "3g", "45s", "67c",
                     "Skinning", "Leatherworking", "2 recipes known", "Endurance Training", "Beast Mastery", "Health",
                     "Westfall", "Goldshire", "Wolf", "Red Leather Bandanas", "Ready to turn in", "&lt;Lanternwatch&gt;",
                     "Normal ruleset", 'http-equiv="refresh"', "64% overall", "lowest item 27%", "Rested bonus"]:
            self.assertIn(want, body, want)
        st, loc, _ = self.req("POST", "/use", {"key": "eu-andrei-stormvale"})
        st, _, body = self.req("GET", "/")
        self.assertIn("Your Waymark character", body)
        st, loc, _ = self.req("POST", "/add", {"name": "Rasha Duskhorn"})
        st, _, body = self.req("GET", loc)
        self.assertIn("Community Sites and Apps", body)          # helpful 404 message
        st, _, body = self.req("GET", "/api/c/eu-andrei-stormvale")
        self.assertEqual(json.loads(body)["summary"]["name"], "Andrei Stormvale")
        # Tokens only ever travel in the Authorization header.
        self.assertTrue(all("USER" not in u and "APP" not in u for u, *_ in CALLS))
        # Edge/Chrome style same-origin post with "Origin: null" is accepted (the 0.2.0 bug).
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/use", body="key=eu-andrei-stormvale", headers={"Origin": "null", "Sec-Fetch-Site": "same-origin", "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(c.getresponse().status, 303)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/use", body="key=x", headers={"Origin": f"http://localhost:{self.port}", "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(c.getresponse().status, 303)
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/use", body="key=x", headers={"Origin": "null", "Sec-Fetch-Site": "cross-site", "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(c.getresponse().status, 403)
        # Cross-site form posts are refused.
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("POST", "/use", body="key=x", headers={"Origin": "https://evil.example", "Content-Type": "application/x-www-form-urlencoded"})
        self.assertEqual(c.getresponse().status, 403)

    def test_switch_account(self):
        self.test_full_flow() if not self.app.bz.signed_in() else None
        # Same account comes straight back: warn and explain how to log out.
        st, loc, _ = self.req("GET", "/switch")
        self.assertEqual((st, loc), (303, "/login?switch=1"))
        st, loc, _ = self.req("GET", loc)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(loc).query))
        self.assertEqual(q.get("prompt"), "login")
        self.req("GET", "/callback?" + urllib.parse.urlencode({"code": "good", "state": q["state"]}))
        st, _, body = self.req("GET", "/confirm")
        self.assertIn("straight back in", body)
        # A different account: no warning, its own characters, old ones gone.
        st, loc, _ = self.req("GET", "/switch")
        st, loc, _ = self.req("GET", loc)
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(loc).query))
        self.req("GET", "/callback?" + urllib.parse.urlencode({"code": "other", "state": q["state"]}))
        st, _, body = self.req("GET", "/confirm")
        self.assertIn("Mira#5531", body)
        self.assertIn("Mira Ashgrove", body)
        self.assertNotIn("Andrei Stormvale", body)
        self.assertNotIn("straight back in", body)
        self.req("POST", "/confirm", {"ok": "1"})
        st, _, body = self.req("GET", "/")
        self.assertIn("Signed in as Mira#5531", body)

    def test_refuses_foreign_links(self):
        with self.assertRaises(wl.BlizzardError):
            self.app.bz.url("https://evil.example/profile")


if __name__ == "__main__":
    unittest.main(verbosity=2)
