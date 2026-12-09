#!/usr/bin/env python3
"""Draws waymark.ico (the app and tray icon): a gold waymark pin on a dark tile.
Needs Pillow. Run by build_exe.ps1; you only need it again if you change the design."""

import os
import sys

from PIL import Image, ImageDraw

BG = (11, 16, 32, 255)        # #0B1020 app background
RING = (36, 48, 79, 255)      # #24304F
GOLD = (242, 169, 59, 255)    # #F2A93B
TEAL = (92, 200, 184, 255)    # #5CC8B8


def draw(size=256):
    s = size / 256
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=int(56 * s), fill=BG, outline=RING, width=max(1, int(6 * s)))
    # pin: circle head + triangle point
    cx, cy, r = 128 * s, 104 * s, 62 * s
    d.polygon([(cx - r * 0.78, cy + r * 0.62), (cx + r * 0.78, cy + r * 0.62), (cx, 222 * s)], fill=GOLD)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=GOLD)
    # inner star-diamond (the "waymark")
    k = 30 * s
    d.polygon([(cx, cy - k), (cx + k * 0.6, cy), (cx, cy + k), (cx - k * 0.6, cy)], fill=BG)
    # small teal path dots
    for x, y in ((52, 214), (78, 226), (178, 226), (204, 214)):
        rr = 8 * s
        d.ellipse([x * s - rr, y * s - rr, x * s + rr, y * s + rr], fill=TEAL)
    return img


def main(out):
    big = draw(256)
    big.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    print("wrote", out)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "waymark.ico"))
