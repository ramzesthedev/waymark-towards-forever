#!/usr/bin/env python3
"""Draws the Android launcher icons (same gold waymark pin as Waymark.exe).
Usage: python make_icons.py <android project folder>   (needs Pillow)"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "pc-app"))
from make_icon import draw  # noqa: E402

SIZES = {"mdpi": 48, "hdpi": 72, "xhdpi": 96, "xxhdpi": 144, "xxxhdpi": 192}


def main(root):
    for dpi, px in SIZES.items():
        d = os.path.join(root, "res", f"mipmap-{dpi}")
        os.makedirs(d, exist_ok=True)
        draw(256).resize((px, px), resample=1).save(os.path.join(d, "ic_launcher.png"))
    draw(512).save(os.path.join(root, "store", "icon-512.png")) if os.path.isdir(os.path.join(root, "store")) else None
    draw(256).resize((96, 96), resample=1).save(os.path.join(root, "assets", "icon.png"))
    print("icons written")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, ".."))
