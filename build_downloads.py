"""Rebuilds the downloads in ../downloads from this source folder.

Usage: python build_downloads.py
  WaymarkTowardsForever-addon-<addon version>.zip
      only the WaymarkTowardsForever folder, so it unpacks straight into
      Interface\\AddOns without an extra folder level.
  Waymark-PC-<pc version>-source.zip
      pc-app + addon + the Android APK, laid out so pc-app\\build_exe.ps1 makes
      Waymark.exe on Windows (Waymark-PC-<version>.zip itself is built there).
  Waymark-Android-<version>.apk is copied from android/ (build it with android/build_apk.sh).
"""
import pathlib, re, shutil, zipfile

SRC = pathlib.Path(__file__).resolve().parent
OUT = SRC.parent / "downloads"
SKIP = {"__pycache__", "tests", "build", "dist", ".build-venv"}


def version(path, pattern):
    return re.search(pattern, path.read_text(encoding="utf-8"), re.M).group(1)


def build(zip_name, entries):
    OUT.mkdir(exist_ok=True)
    path = OUT / zip_name
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for src, arc in entries:
            z.write(src, arc)
    print("wrote", path)


def tree(folder, top):
    for p in sorted(folder.rglob("*")):
        if p.is_file() and not SKIP.intersection(p.relative_to(folder).parts) and p.suffix != ".pyc":
            yield p, f"{top}/{p.relative_to(folder).as_posix()}"


addon = SRC / "addon" / "WaymarkTowardsForever"
addon_v = version(addon / "WaymarkTowardsForever.toc", r"^## Version:\s*(\S+)")
pc_v = version(SRC / "pc-app" / "waymark_local.py", r'^VERSION = "([^"]+)"')
apk_v = version(SRC / "android" / "AndroidManifest.xml", r'android:versionName="([^"]+)"')
apk = SRC / "android" / f"Waymark-Android-{apk_v}.apk"

build(f"WaymarkTowardsForever-addon-{addon_v}.zip", tree(addon, "WaymarkTowardsForever"))
top = f"Waymark-PC-{pc_v}-source"
pc = list(tree(SRC / "pc-app", f"{top}/pc-app")) + list(tree(addon, f"{top}/addon/WaymarkTowardsForever"))
if apk.exists():
    pc.append((apk, f"{top}/pc-app/{apk.name}"))
    shutil.copy2(apk, OUT / apk.name)
    print("copied", OUT / apk.name)
else:
    print("NOTE: no", apk.name, "- run android/build_apk.sh first")
build(f"{top}.zip", pc)
