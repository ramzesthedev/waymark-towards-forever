"""Tests the PC side of the 0.6 features: plan, verses, hotfixes, Inbox.lua, away alerts,
trade record and Safety Net, through the real local web app.

    python -m unittest discover -s source/tests -p test_features.py

Uses a throwaway home folder; the sample save file comes from run_addon_test.py.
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
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOME = tempfile.mkdtemp(prefix="waymark-feat-")
os.environ["USERPROFILE"] = os.environ["HOME"] = HOME
sys.path.insert(0, os.path.join(ROOT, "pc-app"))
import waymark_local as wl  # noqa: E402
import waymark_features as wf  # noqa: E402
import waymark_safety as ws  # noqa: E402
import waymark_addon as wad  # noqa: E402
import waymark_uploader as wu  # noqa: E402

ADDON_SRC = os.path.join(ROOT, "addon", "WaymarkTowardsForever")


def recent(days_ago):
    return time.strftime("%B %d, %Y", time.localtime(time.time() - days_ago * 86400)).replace(" 0", " ")


HOTFIX_HTML = f"""<html><head><script>var x = "<li>not me</li>";</script></head><body>
<nav><ul><li>Menu item</li></ul></nav>
<div class="detail">
<h3>{recent(1)}</h3>
<p><strong>Classes</strong></p>
<ul><li>Hunter<ul><li>Hunter's Mark now grants 90 Ranged Attack Power at max rank (was 143).</li>
<li>Summon Hawk damage reduced by approximately 25%.</li></ul></li>
<li>Rogue<ul><li>Rupture damage increased by 18%.</li></ul></li>
<li>Fixed an issue where some Priest and Hunter talents were unintentionally accessible.</li></ul>
<p><strong>Professions</strong></p>
<ul><li>Skinning now yields more Light Leather in Westfall.</li></ul>
<h4>Dungeons</h4>
<ul><li>Bosses in The Deadmines now drop &amp; share loot correctly.</li></ul>
<h3>{recent(40)}</h3>
<p><strong>Quests</strong></p>
<ul><li>An old fix that is too old to keep.</li></ul>
</div></body></html>"""


class FeatureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.wow = os.path.join(cls.tmp, "World of Warcraft")
        sv_dir = os.path.join(cls.wow, "_forever_", "WTF", "Account", "ACC", "SavedVariables")
        os.makedirs(sv_dir)
        shutil.copy(os.path.join(ROOT, "tests", "WaymarkTowardsForever.lua"), os.path.join(sv_dir, "WaymarkTowardsForever.lua"))
        with open(os.path.join(sv_dir, "OtherAddon.lua"), "w") as f:
            f.write("OtherDB = { setting = true }\n")
        with open(os.path.join(cls.wow, "_forever_", "WTF", "Config.wtf"), "w") as f:
            f.write('SET locale "enGB"\n')
        os.makedirs(os.path.join(cls.wow, "_forever_", "Interface", "AddOns"))
        wad.install(cls.wow)
        store = wl.Store(os.path.join(HOME, ".waymark", "battlenet.json"))
        store.update(client_id="cid", client_secret="secret", region="eu")
        cls.server, cls.app = wl.make_server(0, False, cls.wow, store)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def req(self, method, path, form=None, raw=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        body = raw if raw is not None else (urllib.parse.urlencode(form) if form is not None else None)
        h = {"Content-Type": "application/x-www-form-urlencoded"} if form is not None else {}
        h.update(headers or {})
        c.request(method, path, body=body, headers=h)
        r = c.getresponse()
        data = r.read()
        return r.status, r.getheader("Location"), data.decode("utf-8", "replace") if not r.getheader("Content-Type", "").startswith("application/zip") else data

    def inbox(self):
        from lupa.lua51 import LuaRuntime
        lua = LuaRuntime(unpack_returned_tuples=True)
        with open(os.path.join(self.app.addon_dir(), "Inbox.lua"), encoding="utf-8") as f:
            lua.execute(f.read())
        return lua, lua.globals().WaymarkInbox

    # ------------------------------------------------------------ hotfixes
    def test_hotfix_parser(self):
        items = wf.fetch_hotfixes("eu", fetch=lambda url: HOTFIX_HTML)["items"]
        texts = [i["text"] for i in items]
        self.assertEqual(len(items), 6, texts)
        mark = items[0]
        self.assertEqual(mark["category"], "Classes")
        self.assertEqual(mark["classes"], ["HUNTER"])
        self.assertTrue(mark["text"].startswith("Hunter's Mark"))
        self.assertTrue(items[1]["text"].startswith("Hunter: Summon Hawk"))
        rup = next(i for i in items if "Rupture" in i["text"])
        self.assertEqual(rup["classes"], ["ROGUE"])
        both = next(i for i in items if "talents" in i["text"])
        self.assertEqual(both["classes"], ["HUNTER", "PRIEST"])
        skin = next(i for i in items if "Skinning" in i["text"])
        self.assertEqual((skin["category"], skin["professions"], skin["zones"]), ("Professions", ["Skinning"], ["Westfall"]))
        dm = next(i for i in items if "Deadmines" in i["text"])
        self.assertEqual(dm["category"], "Dungeons")
        self.assertIn("The Deadmines", dm["zones"])
        self.assertIn("& share", dm["text"])
        self.assertNotIn("Menu item", texts)
        self.assertFalse(any("too old" in t for t in texts))

    def test_hotfix_refresh_keeps_old_list_on_error(self):
        h = wf.Hotfixes(os.path.join(HOME, "hf-test.json"))
        self.assertTrue(h.refresh(fetch=lambda u: HOTFIX_HTML))

        def boom(url):
            raise OSError("offline")
        self.assertFalse(h.refresh(fetch=boom))
        self.assertIn("offline", h.error)
        self.assertEqual(len(h.load()["items"]), 6)

    # ------------------------------------------------------------ plan and Inbox.lua
    def test_plan_pages_and_inbox(self):
        st, loc, _ = self.req("POST", "/plan/add", {"c": "andrei", "section": "quests", "from_log": "102|Red Leather Bandanas"})
        self.assertEqual(st, 303, loc)
        self.assertIn("note=", loc)
        self.req("POST", "/plan/add", {"c": "andrei", "section": "shopping", "name": "Linen Cloth", "count": "20"})
        self.req("POST", "/plan/add", {"c": "andrei", "section": "pins", "label": "Meet Ana here", "zone": "Westfall",
                                       "pos": "45.2, 61.3", "day": "1", "time": "21:00"})
        self.req("POST", "/plan/add", {"c": "*", "section": "notes", "text": "Guild event |cffff0000Friday"})
        st, loc, _ = self.req("POST", "/plan/add", {"c": "andrei", "section": "pins", "label": "x", "zone": "Westfall", "pos": "abc"})
        self.assertIn("error=", loc)
        st, _, body = self.req("GET", "/plan?c=andrei")
        for want in ("Red Leather Bandanas", "Linen Cloth", "Meet Ana here", "Westfall 45.2, 61.3", "Sent to the game add-on"):
            self.assertIn(want, body, want)
        lua, ib = self.inbox()
        a = ib.plan.chars.andrei
        self.assertEqual(a.quests[1].questID, 102)
        shop = {a.shopping[i].name: a.shopping[i].count for i in range(1, len(a.shopping) + 1)}
        self.assertEqual(shop["Linen Cloth"], 20)
        pin = a.pins[1]
        self.assertEqual((pin.mapID, round(pin.x, 3), round(pin.y, 3)), (1436, 0.452, 0.613))
        lt = time.localtime(pin.at)
        self.assertEqual((lt.tm_hour, lt.tm_min), (21, 0))
        star = ib.plan.chars["*"].notes
        self.assertIn("Guild event  cffff0000Friday", [star[i].text for i in range(1, len(star) + 1)])   # no WoW escape codes
        # remove
        qid = a.quests[1].id
        self.req("POST", "/plan/remove", {"c": "andrei", "section": "quests", "id": qid})
        self.assertEqual(self.app.plan.for_char("andrei")["quests"], [])

    def test_quest_chains_on_the_plan(self):
        """0.7: the add-on's Quest chains reach the phone plan; 'Plan it' puts the next step on it."""
        payload, _, _ = self.app.save_file()
        andrei = next(c for c in payload["characters"] if c["name"] == "Andrei")
        chain = next(e for e in andrei["chains"] if e["id"] == 15)
        self.assertEqual((chain["chain"], chain["step"], chain["total"], chain["next"]["id"]), ("A Threat Within", 3, 5, 21))
        planned = next(e for e in andrei["chains"] if e.get("planned"))
        self.assertEqual(planned["needs"]["title"], "Investigate Echo Ridge")
        self.assertGreaterEqual(andrei["questsDone"], 1)
        st, _, body = self.req("GET", "/plan?c=andrei")
        for want in ("Quest chains", "A Threat Within: step 3 of 5", "next: Skirmish at Echo Ridge", "Marshal McBride, Elwynn Forest", "Plan it",
                     "Ana: step 3/5 Investigate Echo Ridge - can take it"):
            self.assertIn(want, body, want)
        st, loc, _ = self.req("POST", "/plan/add", {"c": "andrei", "section": "quests", "title": "Skirmish at Echo Ridge", "questID": "21"})
        self.assertEqual(st, 303, loc)
        lua, ib = self.inbox()
        qs = ib.plan.chars.andrei.quests
        self.assertIn(21, [qs[i].questID for i in range(1, len(qs) + 1)])
        st, _, body = self.req("GET", "/plan?c=andrei")
        self.assertNotIn('name="questID" value="21"', body)   # already on the plan: no second button
        note = wl.chain_note({"chain": "A Threat Within", "step": 4, "total": 5, "status": "locked",
                              "why": "first finish 'Investigate Echo Ridge'",
                              "needs": {"title": "Investigate Echo Ridge", "start": "Marshal McBride, Elwynn Forest 48.9, 41.6"}}, False)
        self.assertIn("step 4 of 5 in A Threat Within", note)
        self.assertIn("not yet: first finish", note)
        self.assertIn("Investigate Echo Ridge starts at Marshal McBride", note)
        for e in list(self.app.plan.for_char("andrei")["quests"]):
            self.req("POST", "/plan/remove", {"c": "andrei", "section": "quests", "id": e["id"]})

    def test_phone_merge_and_bundle(self):
        ops = [{"op": "add", "char": "andrei", "section": "notes", "item": {"id": "n1a2b3c4d", "text": "Written on the bus"}},
               {"op": "add", "char": "andrei", "section": "notes", "item": {"id": "n1a2b3c4d", "text": "Written on the bus"}},
               {"op": "add", "char": "andrei", "section": "shopping", "item": {"name": ""}},
               {"op": "bogus"}]
        st, _, body = self.req("POST", "/api/plan/merge", raw=json.dumps(ops), headers={"Content-Type": "application/json"})
        res = json.loads(body)
        self.assertEqual(res["applied"], 2)
        self.assertEqual(len(res["errors"]), 1)
        notes = [n["text"] for n in self.app.plan.for_char("andrei")["notes"]]
        self.assertEqual(notes.count("Written on the bus"), 1)
        st, _, body = self.req("GET", "/api/phone")
        b = json.loads(body)
        self.assertIn("alerts", b)
        self.assertIn(["*", "All characters"], b["choices"])
        self.assertGreaterEqual(b["book"]["total"], 13)
        self.assertTrue(any(v["id"] == "s-riddle-lighthouse" for v in b["book"]["found"]))
        # other websites can't post into the plan
        st, _, _ = self.req("POST", "/api/plan/merge", raw="[]", headers={"Content-Type": "application/json",
                                                                          "Sec-Fetch-Site": "cross-site"})
        self.assertEqual(st, 403)

    # ------------------------------------------------------------ verses
    def test_android_plan_ops_are_accepted(self):
        """Ops shaped exactly like android/assets/plan.html makes them (ids "<s>p" + 12 hex, pins in 0..1)."""
        plan = wf.Plan(os.path.join(HOME, "android-plan.json"))
        ops = [
            {"op": "add", "char": "*", "section": "notes", "item": {"id": "np0a1b2c3d4e5f", "text": "Bring the cloth"}},
            {"op": "add", "char": "andrei", "section": "quests", "item": {"id": "qp0a1b2c3d4e5f", "title": "The Defias Brotherhood", "questID": 155}},
            {"op": "add", "char": "andrei", "section": "shopping", "item": {"id": "sp0a1b2c3d4e5f", "name": "Linen Cloth", "count": 20}},
            {"op": "add", "char": "andrei", "section": "pins", "item": {"id": "pp0a1b2c3d4e5f", "label": "Meet Ana",
                                                                          "zone": "Westfall", "x": 0.421, "y": 0.658, "at": int(time.time()) + 3600}},
            {"op": "add", "char": "andrei", "section": "notes", "item": {"id": "np999999999999", "text": "gone"}},
            {"op": "remove", "char": "andrei", "section": "notes", "id": "np999999999999"},
        ]
        applied, errors = plan.merge(ops)
        self.assertEqual(errors, [])
        self.assertEqual(applied, 6)
        mine = plan.for_char("andrei")
        self.assertEqual(mine["pins"][0]["id"], "pp0a1b2c3d4e5f")
        self.assertEqual(mine["pins"][0]["mapID"], wf.ZONES["Westfall"])
        self.assertEqual(mine["notes"], [])
        self.assertEqual(plan.for_char("*")["notes"][0]["id"], "np0a1b2c3d4e5f")
        self.assertEqual(plan.merge(ops[:1]), (1, []))   # sent twice: kept once
        self.assertEqual(len(plan.for_char("*")["notes"]), 1)

    def test_verses(self):
        st, loc, _ = self.req("POST", "/verses/add", {"kind": "place", "title": "Moonbrook", "zone": "Westfall",
                                                      "subzone": "Moonbrook", "text": "line one\r\nline two"})
        self.assertIn("note=", loc)
        st, loc, _ = self.req("POST", "/verses/add", {"kind": "riddle", "title": "R", "zone": "Westfall", "text": "find me",
                                                      "pos": "30.6, 86", "radius": "2", "reveal": "found"})
        self.assertIn("note=", loc)
        st, loc, _ = self.req("POST", "/verses/add", {"kind": "place", "text": "no zone"})
        self.assertIn("error=", loc)
        self.req("POST", "/verses/settings", {"author": "Victor", "replace": "1", "credit": "Words & Worlds",
                                              "credit_url": "javascript:alert(1)"})
        vd = self.app.verses.load()
        self.assertEqual((vd["author"], vd["replaceSamples"], vd["creditUrl"]), ("Victor", True, ""))
        lua, ib = self.inbox()
        self.assertTrue(ib.verses.replaceSamples)
        texts = [ib.verses.list[i].text for i in range(1, len(ib.verses.list) + 1)]
        self.assertIn("line one\nline two", texts)
        riddle = next(ib.verses.list[i] for i in range(1, len(ib.verses.list) + 1) if ib.verses.list[i].kind == "riddle")
        self.assertEqual((riddle.mapID, round(riddle.x, 3), round(riddle.radius, 3)), (1436, 0.306, 0.02))
        st, _, body = self.req("GET", "/verses")
        self.assertIn("A verse waits in Westfall", body)
        self.assertIn("find me", body)            # an unsolved riddle shows its text as the hint
        self.assertIn("Words &amp; Worlds", body)
        self.req("POST", "/verses/settings", {"author": "Victor"})   # samples back on
        st, _, body = self.req("GET", "/verses")
        self.assertIn("You found the lighthouse", body)   # sample riddle solved in the sample save file
        self.assertIn("sample verse", body)

    # ------------------------------------------------------------ alerts
    def test_alerts(self):
        now = int(time.time())
        payload = {"characters": [
            {"key": "a", "name": "Bela", "restedFullAt": now + 3600,
             "auctions": [{"item": "Linen Cloth", "count": 20, "expiresAt": now + 7200}],
             "lockouts": [{"name": "Onyxia's Lair", "resetAt": now + 2 * 86400}]},
            {"key": "b", "name": "Old", "restedFullAt": now - 10}],
            "mail": [{"id": "m1", "kind": "letter", "fromName": "Andrei", "to": "Ana", "arrivesAt": now + 1800},
                     {"id": "m2", "kind": "ahsale", "item": "Wool Cloth", "to": "Andrei", "arrivesAt": now + 900}]}
        alerts = wf.build_alerts(payload, now=now)
        titles = [a["title"] for a in alerts]
        self.assertEqual(titles, ["Auction gold is in your mailbox", "Your letter has arrived", "Bela: rested XP is full",
                                  "Auction ends in 1 hour", "Onyxia's Lair resets tomorrow"])
        self.assertEqual(alerts[3]["at"], now + 3600)
        st, _, body = self.req("GET", "/alerts")
        self.assertIn("Away alerts", body)

    # ------------------------------------------------------------ trade record
    def test_ledger_export(self):
        st, _, body = self.req("GET", "/ledger.csv")
        self.assertEqual(st, 200)
        self.assertIn("Trade,Ana,0,1x Linen Cloth... ".split("...")[0][:9], body)
        self.assertIn("COD paid,Scammer,500000", body)
        st, _, body = self.req("GET", "/ledger.json")
        recs = json.loads(body)["records"]
        self.assertTrue(any(r["kind"] == "trade" and r["partner"] == "Ana" for r in recs))
        n = len(recs)
        self.app.ledger()   # archive again: no duplicates
        with open(wf.LEDGER_PATH, encoding="utf-8") as f:
            self.assertEqual(sum(1 for _ in f), n)
        payload = wu.build_payload(wu.parse_saved_variables(open(os.path.join(ROOT, "tests", "WaymarkTowardsForever.lua")).read()), 0)
        self.assertNotIn("ledger", payload)   # never sent to Waymark online

    # ------------------------------------------------------------ Safety Net
    def test_safety_net(self):
        ws.game_running = lambda: False
        st, loc, _ = self.req("POST", "/safety/backup", {})
        self.assertIn("note=", loc, loc)
        backs = ws.list_backups()
        self.assertEqual(len(backs), 1)
        other = os.path.join(self.wow, "_forever_", "WTF", "Account", "ACC", "SavedVariables", "OtherAddon.lua")
        with open(other, "w") as f:
            f.write("OtherDB = { broken = true }\n")
        st, loc, _ = self.req("POST", "/safety/restore", {"name": backs[0]["name"]})
        self.assertIn("Restored", urllib.parse.unquote(loc))
        with open(other) as f:
            self.assertIn("setting = true", f.read())
        kept = [d for d in os.listdir(os.path.join(self.wow, "_forever_")) if d.startswith("WTF-before-restore")]
        self.assertEqual(len(kept), 1)
        self.assertEqual(len(ws.list_backups()), 2)     # a "before restore" backup was made first
        # automatic backup after a session
        w = ws.Watcher(lambda: self.wow, log=lambda *a: None)
        w.last_done = 0
        for base, _, files in os.walk(os.path.join(self.wow, "_forever_", "WTF")):
            for fn in files:
                os.utime(os.path.join(base, fn), (time.time() - 100, time.time() - 100))
        self.assertIsNotNone(w.check_once())
        self.assertIsNone(w.check_once())               # nothing new since
        # move to a new PC and back
        r = ws.export_for_new_pc(self.wow, out_dir=self.tmp)
        self.assertGreater(r["counts"]["AddOns"], 5)
        new_pc = os.path.join(self.tmp, "newpc")
        os.makedirs(os.path.join(new_pc, "_forever_"))
        res = ws.import_from_old_pc(new_pc, r["path"])
        self.assertTrue(os.path.isfile(os.path.join(new_pc, "_forever_", "Interface", "AddOns", "WaymarkTowardsForever", "Core.lua")))
        self.assertTrue(os.path.isfile(os.path.join(new_pc, "_forever_", "WTF", "Config.wtf")))
        self.assertGreater(res["WTF"], 2)
        # a zip with a path that climbs out is refused
        bad = os.path.join(self.tmp, "bad.zip")
        with zipfile.ZipFile(bad, "w") as z:
            z.writestr("WTF/../../evil.txt", "x")
        with self.assertRaises(ws.SafetyError):
            ws.restore(new_pc, bad)
        # the game must be closed
        ws.game_running = lambda: True
        with self.assertRaises(ws.SafetyError):
            ws.restore(self.wow, backs[0]["path"])
        ws.game_running = lambda: False

    # ------------------------------------------------------------ installer keeps Inbox.lua
    def test_install_keeps_inbox(self):
        self.app.plan.add("andrei", "notes", {"text": "keep me"})
        self.app.sync_inbox()
        wad.install(self.wow)
        with open(os.path.join(self.app.addon_dir(), "Inbox.lua"), encoding="utf-8") as f:
            self.assertIn("keep me", f.read())

    def test_inbox_is_valid_lua_for_the_addon(self):
        """The add-on itself reads the Inbox.lua the PC wrote (plan merged for the character)."""
        from lupa.lua51 import LuaRuntime
        self.app.plan.add("andrei", "shopping", {"name": "Wool Cloth", "count": 5})
        self.app.sync_inbox()
        lua = LuaRuntime(unpack_returned_tuples=True)
        with open(os.path.join(self.app.addon_dir(), "Inbox.lua"), encoding="utf-8") as f:
            lua.execute(f.read())
        ns = lua.eval("{}")
        lua.globals().WaymarkDB = lua.eval("{pins = {}, planDone = {}, characters = {}}")
        lua.execute("""
          function ns_setup(ns)
            ns.db = function() return WaymarkDB end
            ns.firstName = function(n) return n and n:match('^([^%s%-]+)'):lower() end
            ns.inbox = function() return WaymarkInbox end
            ns.on = function() end; ns.command = function() end; ns.hook = function() end
            ns.say = print; ns.call = function(f, ...) if f then return f(...) end end; ns.safe = function(v) return v end
          end""")
        lua.globals().ns_setup(ns)
        chunk = lua.eval("loadfile")(os.path.join(ADDON_SRC, "Plan.lua"))
        chunk("WaymarkTowardsForever", ns)
        plan = ns.planFor("Andrei")
        names = [plan.shopping[i].name for i in range(1, len(plan.shopping) + 1)]
        self.assertIn("Wool Cloth", names)


if __name__ == "__main__":
    unittest.main()
