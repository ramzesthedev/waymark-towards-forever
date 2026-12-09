#!/usr/bin/env python3
"""Makes splash.png: the loading screen Waymark.exe shows while it starts
(PyInstaller --splash). It is a picture of the same loading scene the app shows
in the browser (two Skyborne lending their power to the name), at its last frame.
splash.png is kept in the source, so you only run this to change it.

Usage: python make_splash.py            writes splash.html, then screenshots it with
                                        Edge or Chrome (headless) into splash.png
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import waymark_local as wl  # noqa: E402

W, H = 560, 320


def main():
    css = wl.CSS + ("#splash{animation:none!important;border:2px solid #24304F;box-sizing:border-box}"
                    "#splash *{animation-delay:-6s!important}.wm-scene{transform:translateY(-16px) scale(1.1)!important}")
    page = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{css}</style></head>'
            f'<body style="margin:0;font:15px/1.5 Inter,Segoe UI,system-ui,sans-serif">{wl.SPLASH}</body></html>')
    html_path = os.path.join(HERE, "splash.html")
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(page)
    browsers = [shutil.which(b) for b in ("msedge", "chrome", "google-chrome", "chromium")]
    browsers += [r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                 r"C:\Program Files\Google\Chrome\Application\chrome.exe"]
    exe = next((b for b in browsers if b and os.path.exists(b)), None)
    if not exe:
        print("No Edge/Chrome found: open splash.html and take a 560x320 screenshot yourself.")
        return 1
    out = os.path.join(HERE, "splash.png")
    subprocess.run([exe, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={W},{H}",
                    f"--screenshot={out}", "file:///" + html_path.replace("\\", "/")], check=False,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
