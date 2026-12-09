#!/usr/bin/env python3
"""
Finds the World of Warcraft: Forever folder and installs or updates the
Waymark game addon in it (<WoW>\\_forever_\\Interface\\AddOns\\WaymarkTowardsForever).

The addon ships inside Waymark.exe (or in ../addon next to the source).
Only that one addon folder is ever written: never nested, nothing else touched.

    python waymark_addon.py             show what it finds
    python waymark_addon.py --install   install / update
"""

import glob
import os
import re
import shutil
import string
import subprocess
import sys
import time

ADDON = "WaymarkTowardsForever"
FLAVOR = "_forever_"
HERE = os.path.dirname(os.path.abspath(__file__))


# --------------------------------------------------------------------------
# The addon that ships with this app
# --------------------------------------------------------------------------
def bundled_dir():
    for base in (getattr(sys, "_MEIPASS", None), HERE, os.path.join(HERE, "..")):
        if base:
            for d in (os.path.join(base, "addon", ADDON), os.path.join(base, ADDON)):
                if os.path.isfile(os.path.join(d, ADDON + ".toc")):
                    return os.path.normpath(d)
    return None


def read_version(addon_dir):
    try:
        with open(os.path.join(addon_dir, ADDON + ".toc"), encoding="utf-8-sig", errors="replace") as f:
            for line in f:
                m = re.match(r"\s*##\s*Version\s*:\s*(\S+)", line)
                if m:
                    return m.group(1)
    except OSError:
        pass
    return None


def vkey(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or "0"))


# --------------------------------------------------------------------------
# Finding the game folder
# --------------------------------------------------------------------------
def normalize_root(path):
    """Accepts the WoW folder, its _forever_ folder, or anything inside _forever_; returns the WoW folder."""
    if not path:
        return None
    p = os.path.normpath(os.path.expandvars(os.path.expanduser(path.strip().strip('"'))))
    parts = p.split(os.sep)
    low = [x.lower() for x in parts]
    for flavor in (FLAVOR, "_retail_", "_classic_", "_classic_era_"):
        if flavor in low:
            return os.sep.join(parts[:low.index(flavor)]) or p
    if os.path.basename(p).lower() == "world of warcraft launcher.exe" or os.path.basename(p).lower() == "wow.exe":
        return os.path.dirname(p)
    return p


def has_forever(root):
    return bool(root) and os.path.isdir(os.path.join(root, FLAVOR))


def _registry_paths():
    if os.name != "nt":
        return []
    import winreg
    out = []
    keys = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Blizzard Entertainment\World of Warcraft", "InstallPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Blizzard Entertainment\World of Warcraft", "InstallPath"),
    ]
    for hive, key, name in keys:
        try:
            with winreg.OpenKey(hive, key) as k:
                out.append(winreg.QueryValueEx(k, name)[0])
        except OSError:
            pass
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for base in (r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
                     r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"):
            try:
                with winreg.OpenKey(hive, base) as k:
                    for i in range(winreg.QueryInfoKey(k)[0]):
                        try:
                            with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                                name = winreg.QueryValueEx(sub, "DisplayName")[0]
                                if "warcraft" in str(name).lower():
                                    out.append(winreg.QueryValueEx(sub, "InstallLocation")[0])
                        except OSError:
                            pass
            except OSError:
                pass
    return out


def _battlenet_paths():
    """Install folders the Battle.net app knows about (its product.db lists them)."""
    out = []
    db = os.path.join(os.environ.get("ProgramData", r"C:\ProgramData"), "Battle.net", "Agent", "product.db")
    try:
        with open(db, "rb") as f:
            data = f.read(4 * 1024 * 1024)
        for m in re.finditer(rb"[A-Za-z]:[\\/][^\x00-\x1f\"<>|?*]{1,240}", data):
            out.append(m.group(0).decode("utf-8", "ignore"))
    except OSError:
        pass
    return out


def _common_paths():
    if os.name != "nt":
        return ["/Applications/World of Warcraft", os.path.expanduser("~/Applications/World of Warcraft")]
    out = []
    for env in ("ProgramFiles(x86)", "ProgramFiles", "ProgramW6432"):
        if os.environ.get(env):
            out.append(os.path.join(os.environ[env], "World of Warcraft"))
    for letter in string.ascii_uppercase[2:]:
        drive = f"{letter}:\\"
        if not os.path.exists(drive):
            continue
        for sub in ("World of Warcraft", r"Games\World of Warcraft", r"Program Files (x86)\World of Warcraft",
                    r"Program Files\World of Warcraft", r"Blizzard\World of Warcraft", r"Battle.net\World of Warcraft",
                    r"Games\Blizzard\World of Warcraft", r"Games\Battle.net\World of Warcraft"):
            out.append(drive + sub)
    return out


def last_played(root):
    """When the game last saved settings in this folder (0 if never)."""
    times = [0]
    for p in glob.glob(os.path.join(root, FLAVOR, "WTF", "Account", "*", "SavedVariables")) + \
            [os.path.join(root, FLAVOR, "WTF", "Config.wtf")]:
        try:
            times.append(os.path.getmtime(p))
        except OSError:
            pass
    return max(times)


def find_roots(saved=None):
    """WoW folders that contain _forever_, best guess first: the one Battle.net
    (or Windows) knows about, then the most recently played."""
    known = set()
    for p in _registry_paths() + _battlenet_paths():
        r = normalize_root(p)
        if r:
            known.add(os.path.normcase(os.path.abspath(r)))
    seen, roots = set(), []
    for p in ([saved] if saved else []) + _registry_paths() + _battlenet_paths() + _common_paths():
        r = normalize_root(p)
        if not r:
            continue
        key = os.path.normcase(os.path.abspath(r))
        if key in seen:
            continue
        seen.add(key)
        if has_forever(r):
            roots.append(os.path.abspath(r))
    rank = lambda r: (os.path.normcase(r) in known, last_played(r))  # noqa: E731
    saved_root = roots[:1] if saved and roots and has_forever(normalize_root(saved)) else []
    rest = sorted(roots[len(saved_root):], key=rank, reverse=True)
    return saved_root + rest


def sure_root(roots):
    """The folder to use without asking, or None when it's a real toss-up."""
    if len(roots) == 1:
        return roots[0]
    if not roots:
        return None
    known = {os.path.normcase(os.path.abspath(normalize_root(p))) for p in _registry_paths() + _battlenet_paths() if p}
    k = [r for r in roots if os.path.normcase(r) in known]
    return k[0] if len(k) == 1 else None


# --------------------------------------------------------------------------
# Status and install
# --------------------------------------------------------------------------
def addons_dir(root):
    return os.path.join(root, FLAVOR, "Interface", "AddOns")


def status(root):
    """Everything the page and tray show about the addon for this WoW folder."""
    src = bundled_dir()
    st = {"root": root, "bundled": read_version(src) if src else None, "installed": None,
          "state": "no-game", "target": None, "stray": []}
    if not has_forever(root):
        return st
    target = os.path.join(addons_dir(root), ADDON)
    st["target"] = target
    st["installed"] = read_version(target)
    if st["installed"] is None:
        st["state"] = "missing"
    elif st["bundled"] and vkey(st["installed"]) < vkey(st["bundled"]):
        st["state"] = "outdated"
    else:
        st["state"] = "current"
    if os.path.isdir(os.path.join(target, ADDON)):
        st["state"] = "nested"   # addon folder inside itself: WoW won't load it
    # Copies unzipped in the wrong place (WoW ignores them; shown so the player can tidy up)
    for d in glob.glob(os.path.join(addons_dir(root), "*")):
        if (os.path.isdir(d) and os.path.basename(d) != ADDON
                and os.path.isfile(os.path.join(d, ADDON, ADDON + ".toc"))):
            st["stray"].append(d)
    return st


class InstallError(Exception):
    pass


def install(root):
    """Copies the bundled addon into AddOns\\WaymarkTowardsForever, replacing only that folder."""
    src = bundled_dir()
    if not src:
        raise InstallError("This copy of Waymark doesn't include the game addon.")
    if not has_forever(root):
        raise InstallError(f"No {FLAVOR} folder in {root}. Pick the World of Warcraft folder that contains it.")
    dest_parent = addons_dir(root)
    target = os.path.join(dest_parent, ADDON)
    tmp = os.path.join(dest_parent, f".{ADDON}.new")
    old = os.path.join(dest_parent, f".{ADDON}.old")
    inbox = None   # Inbox.lua holds the player's plan and verses: keep it across updates
    try:
        with open(os.path.join(target, "Inbox.lua"), encoding="utf-8") as f:
            inbox = f.read()
    except OSError:
        pass
    try:
        os.makedirs(dest_parent, exist_ok=True)
        for d in (tmp, old):
            shutil.rmtree(d, ignore_errors=True)
        shutil.copytree(src, tmp)
        if inbox and "WaymarkInbox = {" in inbox:
            with open(os.path.join(tmp, "Inbox.lua"), "w", encoding="utf-8", newline="\n") as f:
                f.write(inbox)
        if os.path.exists(target):
            os.replace(target, old)
        os.replace(tmp, target)
        shutil.rmtree(old, ignore_errors=True)
    except PermissionError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        if os.path.exists(old) and not os.path.exists(target):
            os.replace(old, target)
        raise InstallError(f"Windows didn't allow writing to {dest_parent} ({e.strerror}). "
                           "Close World of Warcraft and try again, or start Waymark once with "
                           "right-click > Run as administrator.")
    except OSError as e:
        shutil.rmtree(tmp, ignore_errors=True)
        if os.path.exists(old) and not os.path.exists(target):
            os.replace(old, target)
        raise InstallError(f"Couldn't copy the addon: {e}")
    return status(root)


def pick_folder_dialog(initial=None):
    """Windows folder picker (no extra libraries). Returns a path or None."""
    if os.name != "nt":
        return None
    script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true;ShowInTaskbar=$false};"
        "$d=New-Object System.Windows.Forms.FolderBrowserDialog;"
        "$d.Description='Choose your World of Warcraft folder (the one that contains _forever_)';"
        "$d.ShowNewFolderButton=$false;"
        + (f"$d.SelectedPath='{initial.replace(chr(39), chr(39) * 2)}';" if initial else "")
        + "if($d.ShowDialog($o) -eq 'OK'){[Console]::OutputEncoding=[Text.Encoding]::UTF8;$d.SelectedPath}"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script], capture_output=True,
                           timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = r.stdout.decode("utf-8", "replace").strip()
        return out or None
    except (OSError, subprocess.SubprocessError):
        return None


def auto_install(store, log=print):
    """At start: find the game, install the addon if missing, update it if older. Never asks."""
    roots = find_roots(store.get("wow_path"))
    if not roots:
        log("addon: no World of Warcraft Forever folder found")
        return None
    if not store.get("wow_path") or not has_forever(normalize_root(store.get("wow_path"))):
        pick = sure_root(roots)
        if not pick:
            log(f"addon: several game folders found, waiting for the player to choose: {roots}")
            return None
        store.update(wow_path=pick)
    root = normalize_root(store.get("wow_path"))
    st = status(root)
    if st["state"] in ("missing", "outdated", "nested"):
        try:
            st = install(root)
            store.update(addon_installed_at=time.time())
            log(f"addon: installed {st['installed']} in {st['target']}")
        except InstallError as e:
            st["error"] = str(e)
            log(f"addon: {e}")
    else:
        log(f"addon: {st['state']} ({st['installed']}) in {st['target']}")
    return st


if __name__ == "__main__":
    print("bundled addon:", bundled_dir(), read_version(bundled_dir()) if bundled_dir() else None)
    found = find_roots()
    print("game folders with _forever_:", found)
    for r in found:
        print(status(r))
    if "--install" in sys.argv and found:
        print(install(found[0]))
