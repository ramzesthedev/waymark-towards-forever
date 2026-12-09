#!/usr/bin/env python3
"""Smoke test for the PC app (no Blizzard keys or network needed).

    python tests/smoke_test.py [path\\to\\Waymark.exe]

Uses a throwaway home folder, so your real ~/.waymark is never touched.
Checks: the addon fixture parses; pages serve; phone mode switches on/off and
locks other devices out without the key; the .exe (if given) starts, serves,
and a second start doesn't fail.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
HOME = tempfile.mkdtemp(prefix="waymark-test-")
os.environ["USERPROFILE"] = os.environ["HOME"] = HOME
sys.path.insert(0, SRC)

import waymark_uploader as wu  # noqa: E402
import waymark_local as wl  # noqa: E402
import waymark_app as wa  # noqa: E402
import waymark_addon as wad  # noqa: E402

PORT = 8799
ok = True


def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok = ok and bool(cond)


def get(path, port=PORT, host="127.0.0.1", headers=None):
    try:
        req = urllib.request.Request(f"http://{host}:{port}{path}", headers=headers or {})
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")


def post(path, data, port=PORT):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data.encode(), method="POST",
                                 headers={"Sec-Fetch-Site": "same-origin"})
    with urllib.request.urlopen(req, timeout=5) as r:
        return r.status


fixture = os.path.join(SRC, "..", "tests", "WaymarkTowardsForever.lua")
if not os.path.exists(fixture):
    fixture = os.path.join(HERE, "WaymarkTowardsForever.lua")
with open(fixture, encoding="utf-8") as f:
    sv = wu.parse_saved_variables(f.read())
payload = wu.build_payload(sv, time.time())
check("addon fixture parses into a payload with characters", payload.get("characters"))

check("version is 0.8.0", wl.VERSION == "0.8.0")

# ---- game add-on install (fake game folder; the real one is only read) ----
FAKE = os.path.join(HOME, "Games", "World of Warcraft")
os.makedirs(os.path.join(FAKE, "_forever_", "Interface"))
check("bundled add-on found", wad.bundled_dir() and wad.read_version(wad.bundled_dir()))
check("normalize_root accepts _forever_ and AddOns paths",
      wad.normalize_root(os.path.join(FAKE, "_forever_", "Interface", "AddOns")) == FAKE)
check("status: missing", wad.status(FAKE)["state"] == "missing")
st = wad.install(FAKE)
target = os.path.join(FAKE, "_forever_", "Interface", "AddOns", "WaymarkTowardsForever")
check("install puts the toc directly in AddOns\\WaymarkTowardsForever",
      st["state"] == "current" and os.path.isfile(os.path.join(target, "WaymarkTowardsForever.toc")))
check("install doesn't nest", not os.path.exists(os.path.join(target, "WaymarkTowardsForever")))
toc = os.path.join(target, "WaymarkTowardsForever.toc")
with open(toc, encoding="utf-8") as fh:
    old_toc = fh.read()
with open(toc, "w", encoding="utf-8") as fh:
    fh.write(old_toc.replace("## Version: ", "## Version: 0.0.1 #"))
check("status: outdated when installed is older", wad.status(FAKE)["state"] == "outdated")
shutil.copytree(wad.bundled_dir(), os.path.join(target, "WaymarkTowardsForever"))
check("status: nested detected", wad.status(FAKE)["state"] == "nested")
other = os.path.join(FAKE, "_forever_", "Interface", "AddOns", "SomeOtherAddon")
os.makedirs(other)
stray = os.path.join(FAKE, "_forever_", "Interface", "AddOns", "waymark-addon-0.2.1")
shutil.copytree(wad.bundled_dir(), os.path.join(stray, "WaymarkTowardsForever"))
st = wad.install(FAKE)
check("update/repair: current, un-nested", st["state"] == "current" and not os.path.exists(os.path.join(target, "WaymarkTowardsForever")))
check("other add-ons untouched", os.path.isdir(other))
check("stray unzipped copy reported, not deleted", st["stray"] == [stray] and os.path.isdir(stray))
shutil.rmtree(target)
class _S(dict):
    def update(self, **kw):
        dict.update(self, kw)
store = _S(wow_path=FAKE)
check("auto_install installs into the saved folder", wad.auto_install(store, log=lambda *a: None)["state"] == "current")
shutil.rmtree(target)
runner = wa.Runner(PORT, False, None)
time.sleep(0.3)
s, body = get("/")
check("setup page serves", s == 200 and "Connect your Battle.net" in body)
s, body = get("/addon")
check("add-on page serves", s == 200 and "Waymark game add-on" in body)
post("/addon/folder", "path=" + urllib.parse.quote(os.path.join(FAKE, "_forever_")))
check("choosing a folder on the page saves it and installs", runner.app.wow_path == FAKE and wad.status(FAKE)["state"] == "current")
body = wl.render_home(runner.app, "http://localhost/callback")   # home page (setup page shows until keys exist)
check("main page shows add-on status", "Add-on installed" in body and "/addon" in body)
for path, want in (("/plan", "Plan for tonight"), ("/verses", "Verses of Azeroth"), ("/verses?tab=write", "Write a verse"),
                   ("/hotfixes", "Hotfixes"), ("/alerts", "Away alerts"), ("/ledger", "Trade record"),
                   ("/safety", "Safety Net"), ("/api/phone", '"alerts"'), ("/people?q=priest", "People Book"),
                   ("/chronicle", "Chronicle"), ("/crowd", "Crowd map"), ("/market", "Market"), ("/crew", "Leveling with friends"),
                   ("/duels", "Ranked duels")):
    s, body = get(path)
    check(f"0.6 page {path} works", s == 200 and want in body)
check("Inbox.lua written into the add-on folder", runner.app.sync_inbox() and
      os.path.isfile(os.path.join(target, "Inbox.lua")))
shutil.rmtree(target)
s, body = get("/phone")
check("phone page offers to turn phone mode on", s == 200 and "Turn on phone mode" in body)
check("not running on LAN when phone mode is off", runner.server.server_address[0] == "127.0.0.1")
post("/phone", "on=1")
time.sleep(1.0)
check("phone mode switched on", runner.phone and runner.server.server_address[0] == "0.0.0.0")
s, body = get("/phone")
check("phone page shows key address and QR", s == 200 and "?k=" in body and "<svg" in body)
lan = wl.lan_ip()
if lan != "127.0.0.1":
    s, _ = get("/", host=lan)
    check("LAN request without key is locked", s == 403)
    s, _ = get("/?k=" + wl.Handler.access_key, host=lan)
    check("LAN request with key works", s == 200)
    s, body = get("/?k=" + wl.Handler.access_key, host=lan, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 15)"})
    check("Android browser is offered the Waymark app", "intent://connect?u=" in body and "Open in the Waymark app" in body)
    s, body = get("/?k=" + wl.Handler.access_key, host=lan, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 15) WaymarkApp/0.1.0"})
    check("inside the Android app the page links back to Change PC", "appassets.androidplatform.net/start.html" in body and "intent://" not in body)
    s, body = get("/manifest.webmanifest?k=" + wl.Handler.access_key, host=lan)
    check("web manifest serves with the key as start page", s == 200 and wl.Handler.access_key in body)
    s, _ = get("/icon-192.png", host=lan)
    check("home-screen icon serves without key", s == 200)
key_before = wl.Handler.access_key
check("phone key is saved", runner.app.store.get("phone_key") == key_before)
check("already_running detects the app", wa.already_running(PORT))
runner.set_phone(False)
check("phone mode switched off", not runner.phone and runner.server.server_address[0] == "127.0.0.1")
runner.set_phone(True)
time.sleep(1.0)
check("phone address stays the same after phone mode restarts", wl.Handler.access_key == key_before)
post("/phone", "rekey=1")
check("Make a new private address changes the key", wl.Handler.access_key != key_before and runner.app.store.get("phone_key") == wl.Handler.access_key)
runner.set_phone(False)
runner.stop()

exe = sys.argv[1] if len(sys.argv) > 1 else None
if exe:
    env = dict(os.environ)
    p = subprocess.Popen([exe, "--port", str(PORT + 1), "--no-browser", "--wow-path", FAKE], env=env)
    up = False
    for _ in range(40):
        time.sleep(0.5)
        try:
            up = get("/", port=PORT + 1)[0] == 200
            if up:
                break
        except OSError:
            pass
    check("Waymark.exe starts and serves", up)
    s, body = get("/", port=PORT + 1)
    check("exe shows version 0.8.0", "0.8.0" in body)
    for _ in range(20):
        if wad.status(FAKE)["state"] == "current":
            break
        time.sleep(0.5)
    check("exe installs its bundled add-on at start", wad.status(FAKE)["state"] == "current")
    p2 = subprocess.run([exe, "--port", str(PORT + 1), "--no-browser"], env=env, timeout=30)
    check("second start exits cleanly (opens the running app)", p2.returncode == 0)
    check("--wow-path remembered", os.path.exists(os.path.join(HOME, ".waymark", "battlenet.json"))
          and FAKE.replace("\\", "\\\\") in open(os.path.join(HOME, ".waymark", "battlenet.json"), encoding="utf-8").read())
    check("log file written", os.path.exists(os.path.join(HOME, ".waymark", "waymark.log")))
    # a one-file exe runs as two processes; end the whole tree
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    p.wait()

shutil.rmtree(HOME, ignore_errors=True)
print("ALL PASSED" if ok else "SOME CHECKS FAILED")
sys.exit(0 if ok else 1)
