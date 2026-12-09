#!/usr/bin/env python3
"""
Waymark towards Forever: Windows app (Waymark.exe)

The same local app as waymark_local.py, without a black console window:
  - starts the local server on http://localhost:8765 and opens the browser
  - shows a Waymark icon in the system tray (next to the clock):
        Open Waymark / Game add-on / Plan / Poetry book / Safety Net / Phone mode / Show phone address / Quit
  - installs the Waymark game add-on into World of Warcraft: Forever, and
    updates it when this app carries a newer one (see waymark_addon.py)
  - double-clicking Waymark.exe again just opens the browser on the running app

Options (also work on the .exe, e.g. from a shortcut's Target field):
  --wow-path "D:\\Games\\World of Warcraft"   WoW folder if not in the usual place
  --phone                                    start with phone mode on
  --port 8766                                another port
  --no-browser                               don't open the browser at start
  --console                                  no tray icon, run like waymark_local.py
  --no-addon-install                         don't install/update the game add-on at start

Settings and keys stay in %USERPROFILE%\\.waymark (kept across updates).
A log for troubleshooting is written to %USERPROFILE%\\.waymark\\waymark.log

Build the .exe with build_exe.ps1 (PyInstaller). Free and open source (MIT).
Unofficial. Not affiliated with Blizzard Entertainment.
"""

import argparse
import os
import sys
import threading
import time
import urllib.request
import webbrowser

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import waymark_local as wl  # noqa: E402
import waymark_addon as wad  # noqa: E402

APP_NAME = "Waymark towards Forever"
DATA_DIR = os.path.join(os.path.expanduser("~"), ".waymark")
LOG_PATH = os.path.join(DATA_DIR, "waymark.log")


def resource(name):
    """A file bundled next to this script, or inside the .exe."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def close_splash():
    """Waymark.exe shows splash.png ("yours Forever.") while it unpacks and starts
    (PyInstaller --splash). Close it once the app is ready. No-op elsewhere."""
    try:
        import pyi_splash  # only exists inside a --splash build
        pyi_splash.close()
    except Exception:
        pass


def setup_log():
    """A windowed .exe has no console: send print() output to a small log file."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    os.makedirs(DATA_DIR, exist_ok=True)
    try:
        if os.path.getsize(LOG_PATH) > 512 * 1024:
            os.replace(LOG_PATH, LOG_PATH + ".old")
    except OSError:
        pass
    f = open(LOG_PATH, "a", encoding="utf-8", buffering=1)
    f.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} {APP_NAME} {wl.VERSION} ---\n")
    sys.stdout = sys.stderr = f


def message_box(text, title=APP_NAME, error=False):
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x10 if error else 0x40)
    else:
        print(text)


def already_running(port):
    """True if a Waymark app already answers on this port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/phone", timeout=2) as r:
            return b"Waymark" in r.read(4096)
    except Exception:
        return False


class Runner:
    """Owns the local web server and restarts it when phone mode changes."""

    def __init__(self, port, phone, wow_path):
        self.port = port
        self.lock = threading.Lock()
        self.server, self.app = wl.make_server(port, phone, wow_path)
        if wow_path:
            self.app.store.update(wow_path=wow_path)
        self.phone = phone
        self.addon = None      # last add-on status (waymark_addon.status)
        self.thread = None
        self.on_change = None
        wl.Handler.phone_toggle = self.set_phone
        self._start()
        self.app.start_background()   # hotfixes, Safety Net backups, Inbox.lua for the game

    def _start(self):
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self):
        return f"http://localhost:{self.port}/"

    def set_phone(self, on):
        with self.lock:
            if on == self.phone:
                return
            self.server.shutdown()
            self.server.server_close()
            try:
                self.server, _ = wl.make_server(self.port, on, app=self.app)
                self.phone = on
            except OSError as e:
                print(f"phone mode switch failed: {e}")
                self.server, _ = wl.make_server(self.port, self.phone, app=self.app)
            self._start()
            print(f"phone mode {'on' if self.phone else 'off'}")
        if self.on_change:
            self.on_change()

    def install_addon(self):
        """Background job at start: find the game, install or update the add-on."""
        try:
            self.addon = wad.auto_install(self.app.store)
            if self.addon and self.addon.get("error"):
                self.app.addon_note = self.addon["error"]
        except Exception as e:   # never let this stop the app
            print(f"addon: unexpected error {e!r}")
        try:
            self.app.sync_inbox()     # plan, hotfixes and verses into the (new) add-on folder
        except Exception as e:
            print(f"inbox: {e!r}")
        if self.on_change:
            self.on_change()

    def addon_label(self):
        root = self.app.wow_path
        st = wad.status(root) if root else None
        if not st:
            return "Game add-on: choose game folder"
        return {"current": f"Game add-on {st['installed']}: up to date",
                "outdated": "Game add-on: update needed", "missing": "Game add-on: not installed",
                "nested": "Game add-on: needs repair", "no-game": "Game add-on: choose game folder"}.get(st["state"], "Game add-on")

    def stop(self):
        with self.lock:
            self.server.shutdown()
            self.server.server_close()


def run_tray(runner):
    import pystray
    from PIL import Image

    try:
        image = Image.open(resource("waymark.ico"))
    except OSError:
        image = Image.new("RGB", (64, 64), (242, 169, 59))

    def open_app(icon=None, item=None):
        webbrowser.open(runner.url)

    def toggle_phone(icon, item):
        runner.set_phone(not runner.phone)
        if runner.phone:
            webbrowser.open(runner.url + "phone")

    def open_addon(icon, item):
        webbrowser.open(runner.url + "addon")

    def open_online(icon, item):
        webbrowser.open(runner.url + "online")

    def online_label(item):
        try:
            st = runner.app.online.status()
            return "Waymark online: linked…" if st["linked"] else "Link to Waymark online…"
        except Exception:
            return "Link to Waymark online…"

    def open_page(path):
        return lambda icon, item: webbrowser.open(runner.url + path)

    def show_phone(icon, item):
        webbrowser.open(runner.url + "phone")

    def open_folder(icon, item):
        os.makedirs(DATA_DIR, exist_ok=True)
        os.startfile(DATA_DIR) if os.name == "nt" else webbrowser.open("file://" + DATA_DIR)

    def quit_app(icon, item):
        icon.visible = False
        runner.stop()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("Open Waymark", open_app, default=True),
        pystray.MenuItem(lambda item: runner.addon_label() + "…", open_addon),
        pystray.MenuItem("Plan for tonight…", open_page("plan")),
        pystray.MenuItem("Poetry book…", open_page("verses")),
        pystray.MenuItem("Safety Net (backups)…", open_page("safety")),
        pystray.MenuItem(online_label, open_online),
        pystray.MenuItem("Phone mode", toggle_phone, checked=lambda item: runner.phone),
        pystray.MenuItem("Show phone address", show_phone, visible=lambda item: runner.phone),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Open settings folder", open_folder),
        pystray.MenuItem(f"Version {wl.VERSION}", None, enabled=False),
        pystray.MenuItem("Quit Waymark", quit_app),
    )
    icon = pystray.Icon("Waymark", image, f"{APP_NAME} {wl.VERSION}", menu)
    runner.on_change = icon.update_menu

    shown = set()

    def refresh():   # keep the add-on line current; show away alerts as Windows notifications
        while True:
            time.sleep(20)
            try:
                icon.update_menu()
            except Exception:
                pass
            try:
                now = time.time()
                for a in runner.app.alerts(now=now - 60, horizon_days=1):
                    if a["at"] <= now and a["id"] not in shown:
                        shown.add(a["id"])
                        icon.notify(a["text"], a["title"])
            except Exception:
                pass
    threading.Thread(target=refresh, daemon=True).start()
    icon.run()


def main(argv=None):
    ap = argparse.ArgumentParser(description=f"{APP_NAME} Windows app")
    ap.add_argument("--port", type=int, default=wl.DEFAULT_PORT)
    ap.add_argument("--phone", action="store_true", help="start with phone mode on")
    ap.add_argument("--wow-path", help="World of Warcraft folder (the one that contains _forever_)")
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser at start")
    ap.add_argument("--console", action="store_true", help="no tray icon; run like waymark_local.py")
    ap.add_argument("--no-addon-install", action="store_true", help="don't install/update the game add-on at start")
    args, _ = ap.parse_known_args(argv)   # ignore unknown flags rather than failing without a console

    if args.console:
        return wl.main([a for a in (argv if argv is not None else sys.argv[1:]) if a not in ("--console", "--no-addon-install")])

    setup_log()
    url = f"http://localhost:{args.port}/"
    try:
        runner = Runner(args.port, args.phone, args.wow_path)
    except OSError as e:
        close_splash()
        if already_running(args.port):
            webbrowser.open(url)   # second double-click: just show the running app
            return 0
        message_box(f"Waymark couldn't start on port {args.port}.\n\n{e}\n\n"
                    "Another program may be using it. Close it, or start Waymark with --port 8766 "
                    "(and use that port in your Blizzard redirect URL).", error=True)
        return 1
    close_splash()
    print(f"serving {url} (phone mode {'on' if args.phone else 'off'})")
    if not args.no_addon_install:
        threading.Thread(target=runner.install_addon, daemon=True).start()
    if not args.no_browser:
        threading.Timer(0.5, lambda: webbrowser.open(url + ("phone" if args.phone else ""))).start()

    try:
        run_tray(runner)
    except Exception as e:   # no tray available: keep serving until the process is ended
        print(f"tray icon unavailable: {e!r}; serving without it")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
        runner.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
