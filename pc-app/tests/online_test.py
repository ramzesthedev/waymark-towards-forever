"""End-to-end check of "Link to Waymark online": the PC app links to a real (fake Battle.net)
Waymark server by link code and by QR pairing, then sends the add-on save file.

    pip install -r ../server/requirements.txt
    python tests/online_test.py
"""
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
PC = os.path.dirname(HERE)
SOURCE = os.path.dirname(PC)
sys.path[:0] = [PC, os.path.join(SOURCE, "server"), os.path.join(SOURCE, "server", "tests")]
tmp = tempfile.mkdtemp()
os.environ["HOME"] = os.environ["USERPROFILE"] = tmp

import uvicorn  # noqa: E402
from conftest import sign_in  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from waymark_server.app import create_app  # noqa: E402
from waymark_server.config import Settings  # noqa: E402

import waymark_local as wl  # noqa: E402
import waymark_online as wo  # noqa: E402

fails = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name)
    if not ok:
        fails.append(name)


# a WoW folder with the add-on's save file
wow = os.path.join(tmp, "World of Warcraft")
sv_dir = os.path.join(wow, "_forever_", "WTF", "Account", "TEST", "SavedVariables")
os.makedirs(sv_dir)
sv = os.path.join(sv_dir, "WaymarkTowardsForever.lua")
shutil.copy(os.path.join(SOURCE, "tests", "WaymarkTowardsForever.lua"), sv)

PORT = 8811
api = f"http://127.0.0.1:{PORT}"
settings = Settings(public_url=api, data_dir=os.path.join(tmp, "server"), fake_blizzard=True, background_jobs=False)
srv_app = create_app(settings)
server = uvicorn.Server(uvicorn.Config(srv_app, host="127.0.0.1", port=PORT, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
for _ in range(50):
    try:
        urllib.request.urlopen(api + "/healthz", timeout=1)
        break
    except OSError:
        time.sleep(0.1)

phone = TestClient(srv_app)   # the phone, talking to the same server
j, h = sign_in(phone)

wo.CHECK_EVERY = 0.2
local, app = wl.make_server(port=0, wow_path=wow)
threading.Thread(target=local.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{local.server_address[1]}"
on = app.online


def get(path):
    with urllib.request.urlopen(base + path, timeout=10) as r:
        return r.read().decode()


def post(path, **form):
    req = urllib.request.Request(base + path, data=urllib.parse.urlencode(form).encode(), method="POST")
    req.add_header("Sec-Fetch-Site", "same-origin")
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.geturl(), r.read().decode()


def wait_for(cond, secs=8):
    end = time.time() + secs
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


body = get("/online")
check("page asks for the server address when none is built in", "/online/server" in body)
post("/online/server", server="ftp://nope.example")
check("refuses a non-https address", not on.server())
post("/online/server", server=api)
check("saves the server address", on.server() == api)

# 1. link code
code = phone.post("/v1/link-codes", headers=h).json()["code"]
url, body = post("/online/code", code=code)
check("link code links this PC", on.linked() and "Linked to" in urllib.parse.unquote(url))
check("battletag remembered", on.status()["battletag"] == j["account"]["battletag"])
check("save file sent by the background sender",
      wait_for(lambda: any("addon" in c["sources"] for c in phone.get("/v1/characters", headers=h).json()["characters"])))
devs = phone.get("/v1/devices", headers=h).json()["devices"]
check("phone lists the PC with its last update", len(devs) == 1 and devs[0]["lastSyncAt"])
before = on.status()["lastSyncAt"]
time.sleep(1.1)
os.utime(sv, None)   # the game saved again (logout)
check("a new save is sent again", wait_for(lambda: (on.status()["lastSyncAt"] or 0) > before))
url, _ = post("/online/code", code="WMF-000000")
check("wrong code shows an error, stays linked", "error=" in url and on.linked())

# 2. unlink on the phone -> PC notices
phone.delete(f"/v1/devices/{devs[0]['id']}", headers=h)
on.wake.set()
check("PC notices it was unlinked", wait_for(lambda: not on.linked()))
check("and says so", "unlinked" in (on.status()["lastError"] or ""))

# 3. QR pairing
post("/online/pair/start")
pair = on.pairing
check("QR code page shows the confirm code", pair and pair["confirmCode"] in get("/online"))
info = phone.get(f"/v1/pair/{pair['pairId']}", headers=h).json()
check("phone sees the PC name and same code", info["confirmCode"] == pair["confirmCode"] and info["deviceName"])
phone.post(f"/v1/pair/{pair['pairId']}/approve", headers=h)
poll = get("/online/pair/poll")
check("PC sees approval with the BattleTag", '"approved"' in poll and j["account"]["battletag"] in poll)
url, _ = post("/online/pair/confirm")
check("QR pairing links this PC", on.linked() and on.status()["battletag"] == j["account"]["battletag"])
check("sends right after linking", wait_for(lambda: on.status()["lastSyncAt"]))
url, body = post("/online/unlink")
check("unlink on the PC forgets the token", not on.linked())

# 4. in-game /waymark link CODE still works (code in the save file)
code = phone.post("/v1/link-codes", headers=h).json()["code"]
with open(sv, encoding="utf-8") as f:
    text = f.read()
with open(sv, "w", encoding="utf-8") as f:
    f.write(text.replace('["schema"]', '["link"] = {\n\t\t["code"] = "%s",\n\t},\n\t["schema"]' % code, 1))
check("in-game code in the save file links this PC", wait_for(lambda: on.linked()))

check("status line for the home page", "Linked to" in wl.online_line(app))

# 5. 0.7: the social part reaches the server and comes back checked
db = srv_app.state.db
check("runs and duels from the save file reached the server",
      wait_for(lambda: db.one("SELECT COUNT(*) n FROM social_runs")["n"] == 1 and db.one("SELECT COUNT(*) n FROM social_duels")["n"] >= 1))
check("People Book notes never reach the server", "patient" not in str([dict(r) for r in db.q("SELECT * FROM social_runs")]))
# Ana (another Waymark player) syncs her side of the same run and the same duel
from waymark_server.security import sha256  # noqa: E402
db.run("INSERT INTO users(id, bnet_id, battletag, region, created_at, last_seen_at) VALUES ('u-ana','b-ana','Ana#1','eu',1,?)", (int(time.time()),))
db.run("INSERT INTO devices(id, user_id, token_hash, name, method, created_at) VALUES ('d-ana','u-ana',?,'PC','code',1)", (sha256("wmd_ana"),))
r0 = db.one("SELECT * FROM social_runs")
d0 = db.one("SELECT * FROM social_duels WHERE won=1")
ana = {"Authorization": "Bearer wmd_ana"}
res = phone.post("/v1/sync", headers=ana, json={"characters": [], "social": {
    "runs": [{"id": "r-ana", "t": r0["t"] + 30, "instance": r0["instance"], "char": "Ana", "roster": ["Andrei", "Bela"]}],
    "given": [{"t": r0["t"] + 1700, "to": "Andrei", "kind": "lifesaver", "run": "r-ana", "char": "Ana"}],
    "duels": [{"t": d0["t"], "opp": "Andrei", "won": False, "nonce": d0["nonce"], "ruleset": d0["rules"], "ranked": True,
               "realm": d0["realm"], "char": "Ana"}]}}).json()
check("server checked Ana's endorsement and the duel", res["social"]["checked"] >= 1 and res["social"]["rated"] == 1)
db.run("UPDATE duel_ratings SET season=?", (__import__("waymark_server.social", fromlist=["x"]).season_of(int(time.time()))[0],))
on._social = {}
check("People Book page shows the checked endorsement", "1 checked by Waymark online" in get("/people"))
check("Ranked duels page shows the ladder", "Ladders" in get("/duels") and "1512" in get("/duels"))
check("Crowd map page uses everyone's counts", "Includes everyone" in get("/crowd?zone=Westfall"))

on.stop()
server.should_exit = True
print("ALL CHECKS PASSED" if not fails else f"{len(fails)} CHECK(S) FAILED")
sys.exit(1 if fails else 0)
