#!/usr/bin/env python3
"""
QR pairing for the Waymark PC app (reference client, MIT, Python 3.8+ standard library).

Lets a player link their PC by scanning a QR code with the phone app instead of typing
/waymark link CODE in game. After pairing, the normal uploader (waymark_uploader.py 0.2.x)
works unchanged: this writes the device token into ~/.waymark/config.json, exactly where
the uploader keeps the token it gets from /v1/link.

    python pc_pairing.py --api https://api.example --name "Victor's PC"

Flow: POST /v1/pair/start -> show QR (qrSvg address or draw `url` yourself) and confirmCode
-> poll /v1/pair/{id}/poll every 2 s -> when "approved", ask the player
"Link this PC to <BattleTag>?" -> POST /v1/pair/{id}/confirm -> {"token"}.
"""
import argparse
import json
import os
import platform
import sys
import time
import urllib.error
import urllib.request

CONFIG_PATH = os.path.join(os.path.expanduser("~"), ".waymark", "config.json")
VERSION = "0.3.0"


def post_json(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST")
    req.add_header("Content-Type", "application/json")
    req.add_header("User-Agent", f"WaymarkUploader/{VERSION}")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode() or "{}")


def current_addon_code(saved_variables_path):
    """The link code the addon holds now (or None), so the uploader does not try to re-link with it."""
    if not saved_variables_path or not os.path.exists(saved_variables_path):
        return None
    try:
        here = os.path.dirname(os.path.abspath(__file__))
        for d in (here, os.path.join(here, "..", "..", "pc-app")):
            if os.path.exists(os.path.join(d, "waymark_uploader.py")) and d not in sys.path:
                sys.path.append(d)
        import waymark_uploader as wu  # same folder in the PC app
        with open(saved_variables_path, encoding="utf-8", errors="replace") as f:
            db = wu.parse_saved_variables(f.read()).get("WaymarkDB") or {}
        return (db.get("link") or {}).get("code")
    except Exception:
        return None


def pair_with_phone(api, device_name, show, ask_confirm, config_path=CONFIG_PATH,
                    saved_variables_path=None, sleep=time.sleep, timeout_s=600):
    """show(url, qr_svg_url, confirm_code) draws the QR; ask_confirm(battletag) -> bool.
    Returns the device id, or None if the player said no, the phone denied it, or it expired."""
    api = api.rstrip("/")
    start = post_json(f"{api}/v1/pair/start", {"deviceName": device_name, "uploaderVersion": VERSION})
    show(start["url"], start["qrSvg"], start["confirmCode"])
    secret = {"pollSecret": start["pollSecret"]}
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        st = post_json(f"{api}/v1/pair/{start['pairId']}/poll", secret)
        if st["status"] == "approved":
            if not ask_confirm(st.get("battletag")):
                return None
            got = post_json(f"{api}/v1/pair/{start['pairId']}/confirm", secret)
            cfg = {}
            if os.path.exists(config_path):
                with open(config_path, encoding="utf-8") as f:
                    cfg = json.load(f)
            cfg.update(token=got["token"], linkCode=current_addon_code(saved_variables_path), api=api)
            os.makedirs(os.path.dirname(config_path), exist_ok=True)
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, indent=2)
            return got["deviceId"]
        if st["status"] in ("denied", "expired", "done"):
            return None
        sleep(start.get("pollEverySeconds", 2))
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="Link this PC to the Waymark phone app with a QR code.")
    ap.add_argument("--api", required=True)
    ap.add_argument("--name", default=platform.node() or "PC")
    ap.add_argument("--file", help="WaymarkTowardsForever.lua, if you already linked in game before")
    args = ap.parse_args(argv)

    def show(url, qr, code):
        print(f"Open the Waymark app > Get the add-ons > Link my PC and scan the QR code at:\n  {qr}\n"
              f"(or open {url} on the phone). Your phone will show the code {code}.")

    def ask(tag):
        return input(f"Link this PC to {tag}? [y/N] ").strip().lower().startswith("y")

    try:
        dev = pair_with_phone(args.api, args.name, show, ask, saved_variables_path=args.file)
    except urllib.error.URLError as e:
        print(f"Could not reach the server: {e}", file=sys.stderr)
        return 1
    print("Linked. The uploader will now send updates." if dev else "Not linked.")
    return 0 if dev else 1


if __name__ == "__main__":
    sys.exit(main())
