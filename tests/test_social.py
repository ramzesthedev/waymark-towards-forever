"""Tests the PC side of the 0.7 social features (People Book search, Chronicle photo book,
share cards and saga, Crowd map, Market, Leveling with friends, Ranked duels) through
the real local web app, with the sample save file written by run_addon_test.py.

    python -m pytest tests/test_social.py
"""
import http.client
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="waymark-social-")
os.environ["USERPROFILE"] = os.environ["HOME"] = HOME
sys.path.insert(0, os.path.join(ROOT, "pc-app"))
import waymark_local as wl  # noqa: E402
import waymark_social as wsoc  # noqa: E402
import waymark_uploader as wu  # noqa: E402
import waymark_addon as wad  # noqa: E402

SAMPLE = os.path.join(ROOT, "tests", "WaymarkTowardsForever.lua")


def sample_social():
    with open(SAMPLE, encoding="utf-8") as f:
        return wu.read_social(wu.parse_saved_variables(f.read()))


class FakeBlizzard:
    region = "eu"

    def __init__(self, body):
        self.body = body
        self.paths = []

    def configured(self):
        return True

    def get(self, path, fresh=False, user=False):
        self.paths.append(path)
        if "commodities" in path:
            return self.body, None
        raise wl.BlizzardError(404, "not here")


class SearchTests(unittest.TestCase):
    def test_parse_the_priest_from_deadmines_last_tuesday(self):
        now = int(time.mktime((2026, 12, 9, 20, 0, 0, 0, 0, -1)))   # a Wednesday
        f = wsoc.parse_query("the priest from Deadmines last Tuesday", ["The Deadmines", "Westfall"], now)
        self.assertEqual(f["classes"], {"PRIEST"})
        self.assertEqual(f["place"], "The Deadmines")
        tue = int(time.mktime((2026, 12, 8, 21, 0, 0, 0, 0, -1)))
        self.assertTrue(f["since"] <= tue <= f["until"], f)
        self.assertFalse(f["since"] <= now - 3 * 86400 <= f["until"])
        self.assertEqual(f["words"], [])

    def test_aliases_roles_and_words(self):
        f = wsoc.parse_query("healer from dm yesterday", ["The Deadmines"])
        self.assertEqual(f["place"], "The Deadmines")
        self.assertIn("PRIEST", f["classes"])
        self.assertIsNotNone(f["since"])
        f = wsoc.parse_query("level 15 mage patient")
        self.assertEqual((f["level"], f["classes"], f["words"]), (15, {"MAGE"}, ["patient"]))

    def test_search_sample_people(self):
        s = sample_social()
        names = lambda q: [r["name"] for r in wsoc.search_people(s, q)[0]]
        self.assertEqual(sorted(names("hunter from Deadmines")), ["Ana", "Bela"])
        self.assertEqual(names("healer"), [])
        self.assertEqual(names("patient"), ["Ana"])          # your note
        self.assertEqual(names("lifesaver"), ["Ana"])        # endorsed you
        self.assertEqual(names("Lanternwatch Bela"), ["Bela"])
        run_t = s["runs"][0]["t"]
        day = time.strftime("%A", time.localtime(run_t)).lower()
        r = wsoc.search_people(s, f"hunter from the deadmines on {day}", now=run_t + 3 * 86400)[0]
        self.assertEqual(sorted(x["name"] for x in r), ["Ana", "Bela"])
        self.assertTrue(any("ran The Deadmines" in w for w in r[0]["why"]))


class ChronicleTests(unittest.TestCase):
    def test_screenshots_match_and_card(self):
        s = sample_social()
        shots_at = [e.get("shotAt") for e in s["chronicle"] if e.get("shot")]
        self.assertTrue(shots_at)
        folder = tempfile.mkdtemp()
        t = shots_at[0] + 1
        name = time.strftime("WoWScrnShot_%m%d%y_%H%M%S.jpg", time.localtime(t))
        from PIL import Image
        Image.new("RGB", (1920, 1080), (40, 60, 90)).save(os.path.join(folder, name))
        open(os.path.join(folder, "notes.txt"), "w").close()
        shots = wsoc.list_screenshots(folder)
        self.assertEqual([fn for _, fn in shots], [name])
        m = wsoc.match_screenshots(s["chronicle"], shots)
        self.assertEqual(list(m.values()), [name])
        i = list(m.keys())[0]
        png = wsoc.share_card_png(s["chronicle"][i], os.path.join(folder, name))
        self.assertEqual(png[:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(Image.open(__import__("io").BytesIO(png)).size, (1200, 630))
        self.assertTrue(wsoc.share_card_png({"title": "No picture", "t": 0}).startswith(b"\x89PNG"))

    def test_month_saga(self):
        s = sample_social()
        lt = time.localtime(s["chronicle"][0]["t"])
        saga = wsoc.month_saga(s, lt.tm_year, lt.tm_mon, guild="Lanternwatch")
        self.assertIn("Lanternwatch", saga["title"])
        self.assertIn("**Andrei**", saga["text"])
        self.assertIn("Edwin VanCleef", saga["text"])
        self.assertIn("The Deadmines", saga["text"])
        self.assertIn("Lifesaver", saga["text"])
        self.assertLess(len(saga["text"]), 2000)
        empty = wsoc.month_saga(s, 2001, 1)
        self.assertIn("quiet month", empty["text"])

    def test_discord(self):
        st = wsoc.SocialStore(os.path.join(HOME, "s-discord.json"))
        with self.assertRaises(wsoc.SocialError):
            st.set_discord("https://evil.example.com/api/webhooks/1/x")
        url = "https://discord.com/api/webhooks/123456/abc_DEF-1"
        st.set_discord(url)
        sent = []

        class R:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def opener(req, timeout=0):
            sent.append(req)
            return R()
        self.assertEqual(wsoc.post_discord(url, "hello", b"\x89PNG..", opener=opener), 200)
        body = sent[0].data
        self.assertEqual(sent[0].full_url, url)
        self.assertIn(b'"content": "hello"', body)
        self.assertIn(b'"parse": []', body)       # never pings @everyone
        self.assertIn(b'filename="waymark.png"', body)
        with self.assertRaises(wsoc.SocialError):
            wsoc.post_discord(None, "x")


class DataTests(unittest.TestCase):
    def test_money(self):
        self.assertEqual(wsoc.parse_money("1g 50s"), 15000)
        self.assertEqual(wsoc.parse_money("15s"), 1500)
        self.assertEqual(wsoc.parse_money("2.5g"), 25000)
        self.assertEqual(wsoc.parse_money("150"), 150)
        self.assertIsNone(wsoc.parse_money("free"))
        self.assertEqual(wsoc.money_text(15020), "1g 50s 20c")

    def test_crowd(self):
        base = int(time.mktime((2026, 12, 7, 0, 0, 0, 0, 0, -1)))   # Monday
        samples = [{"t": base + h * 3600, "zone": "Westfall", "n": n} for h, n in ((18, 4), (19, 20), (20, 35))]
        grid = wsoc.crowd_grid(samples, "Westfall")
        self.assertEqual((grid[0][18], grid[0][20], grid[1][18]), (4, 35, None))
        fc = wsoc.crowd_forecast(grid, now=base + 17 * 3600)
        self.assertEqual(time.localtime(fc["quiet"]["at"]).tm_hour, 18)
        self.assertEqual(fc["busy"]["word"], "packed")
        merged = wsoc.merge_grids(grid, [[1] * 24 for _ in range(7)])
        self.assertEqual((merged[0][18], merged[1][18]), (4, 1))

    def test_auctions_prices_and_alerts(self):
        body = {"auctions": [{"item": {"id": 2592}, "quantity": 20, "unit_price": 400},
                             {"item": {"id": 2592}, "quantity": 5, "unit_price": 380},
                             {"item": {"id": 2589}, "quantity": 1, "unit_price": 90},
                             {"item": {"id": 777}, "quantity": 1, "buyout": 5000}]}
        agg = wsoc.aggregate_auctions(body)
        self.assertEqual(agg[2592]["p"], 380)
        self.assertEqual(agg[777]["p"], 5000)
        pr = wsoc.Prices(os.path.join(HOME, "prices-test.json"))
        bz = FakeBlizzard(body)
        self.assertTrue(pr.refresh(bz, {2592, 2589}))
        self.assertEqual(set(pr.load()["prices"]), {"2592", "2589"})
        st = wsoc.SocialStore(os.path.join(HOME, "s-market.json"))
        s = sample_social()
        st.add_watch("Item2592", ">=", 300)
        st.add_watch("Item2589", "<=", 50)
        hits = wsoc.check_watches(st.load(), pr.load(), s)
        self.assertEqual([h["item"] for h in hits], ["Item2592"])
        sell = wsoc.sell_list(s, pr.load(), st.load())
        self.assertEqual([(x["id"], x["where"]) for x in sell], [(2592, "bank")])   # 2589 is on the keep list
        inbox = wsoc.market_inbox(s, pr.load(), st.load())
        self.assertIn(2592, inbox["prices"])
        bad = wsoc.Prices(os.path.join(HOME, "prices-bad.json"))
        self.assertFalse(bad.refresh(FakeBlizzard({"auctions": []}), {1}))
        self.assertIn("didn't answer", bad.error)

    def test_duels(self):
        s = sample_social()
        rating, rec = wsoc.ratings(s["duels"]["list"])
        self.assertEqual(rating, {"level": 1512})
        self.assertEqual(rec["level"], {"w": 1, "l": 0})
        self.assertEqual(rec["unranked"], {"w": 0, "l": 2})
        t = {"id": "t1", "at": s["duels"]["heard"][0]["t"], "ruleset": "level", "players": ["Andrei", "Ana", "Bela"],
             "matches": wsoc.round_robin(["Andrei", "Ana", "Bela"])}
        matches, standings = wsoc.tournament_progress(t, s["duels"]["list"], s["duels"]["heard"])
        won = {(m["a"], m["b"]): m["winner"] for m in matches}
        self.assertEqual(won, {("Andrei", "Ana"): "Andrei", ("Andrei", "Bela"): None, ("Ana", "Bela"): "Ana"})
        self.assertEqual(standings[0][1], 1)
        season = wsoc.current_season(int(time.mktime((2026, 12, 9, 12, 0, 0, 0, 0, -1))))
        self.assertEqual(season["name"], "Season of Harvest 2026")
        self.assertEqual(time.localtime(season["to"])[:3], (2027, 1, 1))

    def test_crew_gap(self):
        gap, top, low = wsoc.gap_warning([{"name": "A", "level": 30}, {"name": "B", "level": 17}, {"name": "C"}])
        self.assertEqual((gap, top["name"], low["name"]), (13, "A", "B"))


class PageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.wow = os.path.join(cls.tmp, "World of Warcraft")
        sv_dir = os.path.join(cls.wow, "_forever_", "WTF", "Account", "ACC", "SavedVariables")
        os.makedirs(sv_dir)
        shutil.copy(SAMPLE, os.path.join(sv_dir, "WaymarkTowardsForever.lua"))
        os.makedirs(os.path.join(cls.wow, "_forever_", "Interface", "AddOns"))
        os.makedirs(os.path.join(cls.wow, "_forever_", "Screenshots"))
        wad.install(cls.wow)
        s = sample_social()
        cls.social = s
        e = next(e for e in s["chronicle"] if e.get("shot"))
        from PIL import Image
        cls.shot = time.strftime("WoWScrnShot_%m%d%y_%H%M%S.jpg", time.localtime(e["shotAt"]))
        Image.new("RGB", (800, 600), (90, 60, 40)).save(os.path.join(cls.wow, "_forever_", "Screenshots", cls.shot))
        store = wl.Store(os.path.join(HOME, ".waymark", "battlenet.json"))
        store.update(client_id="cid", client_secret="secret", region="eu")
        cls.server, cls.app = wl.make_server(0, False, cls.wow, store)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def req(self, method, path, form=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        body = urllib.parse.urlencode(form) if form is not None else None
        c.request(method, path, body=body, headers={"Content-Type": "application/x-www-form-urlencoded"} if form else {})
        r = c.getresponse()
        data = r.read()
        return r.status, r.getheader("Location"), r.getheader("Content-Type"), data

    def page(self, path):
        st, _, _, data = self.req("GET", path)
        self.assertEqual(st, 200, path)
        return data.decode("utf-8")

    def inbox(self):
        from lupa.lua51 import LuaRuntime
        lua = LuaRuntime(unpack_returned_tuples=True)
        with open(os.path.join(self.app.addon_dir(), "Inbox.lua"), encoding="utf-8") as f:
            lua.execute(f.read())
        return lua.globals().WaymarkInbox

    def test_home_links(self):
        html = self.page("/plan")
        self.assertIn("Plan for tonight", html)
        from waymark_local import tools_card
        card = tools_card()
        for p in ("/people", "/chronicle", "/crew", "/crowd", "/market", "/duels"):
            self.assertIn(f'href="{p}"', card)

    def test_people_page(self):
        html = self.page("/people?q=" + urllib.parse.quote("the hunter from Deadmines"))
        self.assertIn("Ana", html)
        self.assertIn("place: The Deadmines", html)
        self.assertIn("Lifesaver ×1", html)
        self.assertIn("checking needs Waymark online", html)

    def test_chronicle_pages(self):
        lt = time.localtime(self.social["chronicle"][0]["t"])
        html = self.page(f"/chronicle?m={lt.tm_year}-{lt.tm_mon:02d}")
        self.assertIn("Defeated Edwin VanCleef", html)
        self.assertIn("/chronicle/shot/" + self.shot, html)
        self.assertIn("Monthly saga", html)
        st, _, ctype, data = self.req("GET", "/chronicle/shot/" + self.shot)
        self.assertEqual((st, ctype), (200, "image/jpeg"))
        self.assertEqual(self.req("GET", "/chronicle/shot/..%5C..%5Cbattlenet.json")[0], 404)
        i = next(i for i, e in enumerate(self.social["chronicle"]) if e.get("shot"))
        st, _, ctype, data = self.req("GET", f"/chronicle/card/{i}.png")
        self.assertEqual((st, ctype), (200, "image/png"))
        self.assertEqual(self.req("GET", "/chronicle/card/999.png")[0], 404)
        st, loc, _, _ = self.req("POST", "/chronicle/webhook", {"url": "https://example.com/x"})
        self.assertIn("error=", loc)

    def test_crowd_market_duels_pages(self):
        self.assertIn("Westfall", self.page("/crowd"))
        html = self.page("/market")
        self.assertIn("Sell list", html)
        self.assertIn("Fetch prices now", html)
        html = self.page("/duels")
        self.assertIn("1512", html)
        self.assertIn("needs Waymark online", html)

    def test_crew_flow_reaches_the_game(self):
        st, loc, _, _ = self.req("POST", "/crew/add", {"name": "ana"})
        self.assertIn("note=", loc)
        self.assertIn("in+your+crew", loc.replace("%20", "+"))
        self.assertIn("error=", self.req("POST", "/crew/add", {"name": "R2-D2"})[1])
        at = time.localtime(time.time() + 2 * 86400)
        st, loc, _, _ = self.req("POST", "/crew/propose", {"who": "Andrei", "date": time.strftime("%Y-%m-%d", at),
                                                           "time": "21:00", "title": "Deadmines night"})
        self.assertIn("note=", loc)
        sid = self.app.social_store.load()["crew"]["sessions"][-1]["id"]
        self.req("POST", "/crew/vote", {"id": sid, "who": "Andrei", "a": "yes"})
        html = self.page("/crew")
        self.assertIn("Deadmines night", html)
        self.assertIn("yes 1 (Andrei)", html)
        self.assertIn("Bela", html)              # added in game
        ib = self.inbox()
        self.assertEqual(list(ib.crew.members.values()), ["Ana"])
        self.assertEqual(ib.crew.sessions[1].title, "Deadmines night")
        self.assertEqual(ib.crew.sessions[1].votes.Andrei, "yes")
        alerts = self.app.alerts()
        self.assertTrue(any(a["title"].startswith("Crew: Deadmines night") for a in alerts))

    def test_market_and_duel_night_reach_the_game(self):
        self.req("POST", "/market/watch", {"name": "Item2592", "op": ">=", "price": "3s"})
        self.assertIn("error=", self.req("POST", "/market/watch", {"name": "Item2592", "op": ">=", "price": "free"})[1])
        self.app.prices = wsoc.Prices(os.path.join(HOME, "prices-page.json"))
        self.assertTrue(self.app.prices.refresh(FakeBlizzard({"auctions": [{"item": {"id": 2592}, "quantity": 3, "unit_price": 410}]}), {2592}))
        self.app.sync_inbox()
        ib = self.inbox()
        self.assertEqual(ib.market.prices[2592].p, 410)     # a number key, as the add-on looks it up
        self.assertIn("Item2592 sells for 4s 10c", ib.market.alerts[1].text)
        html = self.page("/market")
        self.assertIn("Price alerts now", html)
        st, loc, _, _ = self.req("POST", "/duels/tournament", {"name": "Friday duels", "date": time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400)),
                                                               "time": "20:00", "ruleset": "level", "players": "Andrei, Ana\nBela"})
        self.assertIn("3+matches", loc.replace("%20", "+"))
        ib = self.inbox()
        t = ib.duels.tournaments[1]
        self.assertEqual((t.name, t.ruleset, t.matches[1].a, t.matches[1].b), ("Friday duels", "level", "Andrei", "Ana"))
        self.assertTrue(ib.duels.season.name.startswith("Season of"))
        self.assertIn("Friday duels", self.page("/duels"))

    def test_pages_with_waymark_online(self):
        """What the server's /v1/social answers shows up on the pages (checked endorsements, ladders, crowd)."""
        run = self.social["got"][0]
        grid = [[None] * 24 for _ in range(7)]
        grid[3][18] = 22.0
        ans = {"season": {"name": "Season of Harvest 2026"},
               "endorsements": {"checked": [{"run": run["run"], "from": run["from"], "kind": "lifesaver"}]},
               "ladders": [{"realm": "Normal", "rules": "level", "top": [{"name": "Andrei", "rating": 1512}], "me": []}],
               "crowd": {"zones": ["Westfall", "Duskwood"], "zone": "Westfall", "grid": grid, "tz": "UTC"}}
        online = self.app.online
        old = (online.linked, online.social)
        online.linked = lambda: True
        online.social = lambda max_age=600, params=None: (ans, None)
        try:
            self.assertIn("1 checked by Waymark online", self.page("/people"))
            html = self.page("/duels")
            self.assertIn("Normal · Same level", html)
            self.assertIn("Andrei", html)
            html = self.page("/crowd?zone=Westfall")
            self.assertIn("Includes everyone", html)
            self.assertIn("Duskwood", html)
            local = wsoc.utc_grid_to_local(grid)
            self.assertEqual(sum(1 for d in local for v in d if v == 22.0), 1)
        finally:
            online.linked, online.social = old

    def test_phone_bundle(self):
        st, _, _, data = self.req("GET", "/api/phone")
        b = json.loads(data)
        self.assertIn("Ana", b["people"]["players"])
        self.assertEqual(b["people"]["players"]["Ana"]["note"], "great healer, patient")
        self.assertIn("sessions", b["crew"])


if __name__ == "__main__":
    unittest.main()
