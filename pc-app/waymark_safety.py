#!/usr/bin/env python3
"""
Waymark towards Forever: Safety Net.

  - Backs up the game's settings and ALL add-on data (the _forever_\\WTF folder:
    every add-on's SavedVariables, your key bindings, macros, chat and UI layout)
    after every play session, into %USERPROFILE%\\.waymark\\backups
  - Restores one in one click (the game must be closed; the current WTF folder is
    kept as WTF-before-restore-<date>, so a restore can be undone too)
  - Moves everything to a new PC: one zip with WTF, your add-ons (Interface\\AddOns)
    and Waymark's own plan and verses. On the new PC: Safety Net > Bring settings
    from another PC.

It only reads and writes inside the World of Warcraft folder you chose and
~/.waymark. It never touches the running game. Standard library only.
"""
import datetime
import glob
import json
import os
import shutil
import subprocess
import threading
import time
import zipfile

FLAVOR = "_forever_"
HOME = os.path.join(os.path.expanduser("~"), ".waymark")
BACKUP_DIR = os.path.join(HOME, "backups")
KEEP_AUTO = 30                   # automatic backups kept (oldest removed first)
QUIET_SECONDS = 45               # wait this long after the game last wrote, then back up
WAYMARK_FILES = ("plan.json", "verses.json")   # never battlenet.json (keys, sign-in)


class SafetyError(Exception):
    pass


def wtf_dir(root):
    return os.path.join(root, FLAVOR, "WTF")


def addons_dir(root):
    return os.path.join(root, FLAVOR, "Interface", "AddOns")


def last_game_write(root):
    """Newest change time of any SavedVariables or settings file (0 if none)."""
    newest = 0
    pats = [os.path.join(wtf_dir(root), "Account", "*", "SavedVariables", "*.lua"),
            os.path.join(wtf_dir(root), "Account", "*", "*", "*", "SavedVariables", "*.lua"),
            os.path.join(wtf_dir(root), "Config.wtf")]
    for pat in pats:
        for p in glob.glob(pat):
            try:
                newest = max(newest, os.path.getmtime(p))
            except OSError:
                pass
    return newest


def game_running():
    """True when a World of Warcraft process runs (Windows). Unknown elsewhere -> False."""
    if os.name != "nt":
        return False
    try:
        r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, timeout=15,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = r.stdout.decode("utf-8", "replace").lower()
    except (OSError, subprocess.SubprocessError):
        return False
    return any(name in out for name in ('"wow.exe"', '"wowclassic.exe"', '"wowforever.exe"', '"wow-64.exe"'))


def _stamp(t=None):
    return datetime.datetime.fromtimestamp(t or time.time()).strftime("%Y-%m-%d_%H-%M-%S")


def _zip_dir(z, folder, arc_prefix, skip=()):
    n = 0
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not any(d.startswith(s) for s in skip)]
        for f in files:
            if f.endswith((".tmp", ".bak")) and arc_prefix == "WTF":
                continue
            full = os.path.join(base, f)
            rel = os.path.relpath(full, folder).replace(os.sep, "/")
            try:
                z.write(full, f"{arc_prefix}/{rel}")
                n += 1
            except (OSError, ValueError):
                pass   # a file the game is writing right now; the next backup gets it
    return n


def list_backups():
    out = []
    for p in glob.glob(os.path.join(BACKUP_DIR, "*.zip")):
        name = os.path.basename(p)
        try:
            st = os.stat(p)
        except OSError:
            continue
        info = {"name": name, "path": p, "size": st.st_size, "at": st.st_mtime,
                "kind": "manual" if "-manual" in name else ("before restore" if "-before-restore" in name else "after playing")}
        out.append(info)
    out.sort(key=lambda b: b["at"], reverse=True)
    return out


def backup(root, kind="auto"):
    """Zips _forever_\\WTF into ~/.waymark/backups. Returns the backup's info."""
    src = wtf_dir(root)
    if not os.path.isdir(src):
        raise SafetyError(f"No WTF folder in {os.path.join(root, FLAVOR)} yet: play once with this game folder first.")
    os.makedirs(BACKUP_DIR, exist_ok=True)
    suffix = {"auto": "", "manual": "-manual", "before-restore": "-before-restore"}.get(kind, "")
    path = os.path.join(BACKUP_DIR, f"WTF_{_stamp()}{suffix}.zip")
    tmp = path + ".part"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("waymark-backup.json", json.dumps({"kind": "wtf", "made": time.time(), "root": root}))
        n = _zip_dir(z, src, "WTF", skip=("WTF-before-restore",))
    os.replace(tmp, path)
    if kind == "auto":
        autos = [b for b in list_backups() if b["kind"] == "after playing"]
        for b in autos[KEEP_AUTO:]:
            try:
                os.remove(b["path"])
            except OSError:
                pass
    return {"path": path, "name": os.path.basename(path), "files": n, "at": time.time()}


def _safe_members(z, prefix):
    for info in z.infolist():
        name = info.filename.replace("\\", "/")
        if not name.startswith(prefix + "/") or name.endswith("/"):
            continue
        rel = name[len(prefix) + 1:]
        parts = rel.split("/")
        if any(p in ("", "..") or ":" in p for p in parts) or rel.startswith("/"):
            raise SafetyError(f"Refused: the backup contains an unsafe path ({name}).")
        yield info, parts


def restore(root, backup_path):
    """Puts a backup's WTF folder back. The game must be closed. The current WTF
    folder is renamed to WTF-before-restore-<date> first (nothing is deleted)."""
    if game_running():
        raise SafetyError("World of Warcraft is running. Close the game completely, then restore.")
    if not os.path.isfile(backup_path):
        raise SafetyError("That backup file is gone.")
    target = wtf_dir(root)
    with zipfile.ZipFile(backup_path) as z:
        members = list(_safe_members(z, "WTF"))
        if not members:
            raise SafetyError("That file has no WTF folder in it.")
        kept = None
        if os.path.isdir(target):
            kept = os.path.join(root, FLAVOR, f"WTF-before-restore-{_stamp()}")
            os.replace(target, kept)
        try:
            for info, parts in members:
                dest = os.path.join(target, *parts)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with z.open(info) as src, open(dest, "wb") as out:
                    shutil.copyfileobj(src, out)
        except Exception:
            shutil.rmtree(target, ignore_errors=True)
            if kept:
                os.replace(kept, target)
            raise
    return {"restored": len(members), "kept": kept}


def export_for_new_pc(root, out_dir=None, include_addons=True):
    """One zip with WTF, Interface\\AddOns and Waymark's plan and verses."""
    out_dir = out_dir or os.path.join(os.path.expanduser("~"), "Documents")
    if not os.path.isdir(out_dir):
        out_dir = os.path.expanduser("~")
    path = os.path.join(out_dir, f"Waymark-move-to-new-PC_{_stamp()}.zip")
    tmp = path + ".part"
    counts = {"WTF": 0, "AddOns": 0, "waymark": 0}
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("waymark-backup.json", json.dumps({"kind": "move", "made": time.time()}))
        if os.path.isdir(wtf_dir(root)):
            counts["WTF"] = _zip_dir(z, wtf_dir(root), "WTF", skip=("WTF-before-restore",))
        if include_addons and os.path.isdir(addons_dir(root)):
            counts["AddOns"] = _zip_dir(z, addons_dir(root), "AddOns", skip=(".",))
        for f in WAYMARK_FILES:
            p = os.path.join(HOME, f)
            if os.path.isfile(p):
                z.write(p, f"waymark/{f}")
                counts["waymark"] += 1
        z.writestr("READ ME.txt", "Made by Waymark towards Forever (Safety Net).\r\n"
                   "On the new PC: install World of Warcraft: Forever and Waymark, start Waymark,\r\n"
                   "close the game, then Safety Net > Bring settings from another PC, and pick this file.\r\n"
                   "Your Battle.net keys and sign-in are NOT in here: sign in again on the new PC.\r\n")
    os.replace(tmp, path)
    return {"path": path, "counts": counts}


def import_from_old_pc(root, zip_path):
    """Brings a 'move to new PC' zip (or a plain WTF backup) onto this PC."""
    if game_running():
        raise SafetyError("World of Warcraft is running. Close the game completely, then try again.")
    if not os.path.isdir(os.path.join(root, FLAVOR)):
        raise SafetyError(f"No {FLAVOR} folder in {root}. Install the game (or choose its folder) first.")
    result = {"WTF": 0, "AddOns": 0, "waymark": 0, "kept": None}
    with zipfile.ZipFile(zip_path) as z:
        names = [i.filename.replace("\\", "/") for i in z.infolist()]
        if any(n.startswith("WTF/") for n in names):
            r = restore(root, zip_path)
            result["WTF"], result["kept"] = r["restored"], r["kept"]
        for info, parts in _safe_members(z, "AddOns"):
            dest = os.path.join(addons_dir(root), *parts)
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(info) as src, open(dest, "wb") as out:
                shutil.copyfileobj(src, out)
            result["AddOns"] += 1
        for info, parts in _safe_members(z, "waymark"):
            if len(parts) == 1 and parts[0] in WAYMARK_FILES:
                os.makedirs(HOME, exist_ok=True)
                with z.open(info) as src, open(os.path.join(HOME, parts[0]), "wb") as out:
                    shutil.copyfileobj(src, out)
                result["waymark"] += 1
    if not (result["WTF"] or result["AddOns"] or result["waymark"]):
        raise SafetyError("That zip has nothing Waymark can bring over (no WTF, AddOns or waymark folder).")
    return result


def pick_file_dialog(title="Choose the Waymark zip from your old PC"):
    """Windows file picker (no extra libraries). Returns a path or None."""
    if os.name != "nt":
        return None
    script = (
        "Add-Type -AssemblyName System.Windows.Forms;"
        "$o=New-Object System.Windows.Forms.Form -Property @{TopMost=$true;ShowInTaskbar=$false};"
        "$d=New-Object System.Windows.Forms.OpenFileDialog;"
        f"$d.Title='{title}';$d.Filter='Zip files (*.zip)|*.zip';"
        "if($d.ShowDialog($o) -eq 'OK'){[Console]::OutputEncoding=[Text.Encoding]::UTF8;$d.FileName}"
    )
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-STA", "-Command", script], capture_output=True,
                           timeout=600, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.stdout.decode("utf-8", "replace").strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def open_folder(path):
    if os.name == "nt":
        try:
            os.startfile(path)   # noqa: S606 (opens Explorer on our own folder)
        except OSError:
            pass


class Watcher:
    """Backs up after every play session: when the game has written its files and
    then stayed quiet for QUIET_SECONDS. Runs in the background inside Waymark."""

    def __init__(self, get_root, on_backup=None, log=print):
        self.get_root = get_root
        self.on_backup = on_backup
        self.log = log
        self.last_done = None
        self.last_error = None
        self._stop = threading.Event()
        self._thread = None

    def start(self):
        if self._thread:
            return
        self._thread = threading.Thread(target=self._run, name="waymark-safety", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()

    def check_once(self, now=None):
        root = self.get_root()
        if not root or not os.path.isdir(wtf_dir(root)):
            return None
        now = now or time.time()
        newest = last_game_write(root)
        if self.last_done is None:
            backs = [b for b in list_backups()]
            self.last_done = backs[0]["at"] if backs else 0
        if newest and newest > self.last_done and now - newest >= QUIET_SECONDS:
            try:
                info = backup(root, "auto")
                self.last_done = now
                self.last_error = None
                self.log(f"safety net: backed up {info['files']} files to {info['name']}")
                if self.on_backup:
                    self.on_backup(info)
                return info
            except (SafetyError, OSError) as e:
                self.last_error = str(e)
                self.last_done = now   # don't retry in a loop; next game save tries again
                self.log(f"safety net: {e}")
        return None

    def _run(self):
        while not self._stop.wait(20):
            try:
                self.check_once()
            except Exception as e:  # never let the thread die
                self.log(f"safety net error: {e}")
