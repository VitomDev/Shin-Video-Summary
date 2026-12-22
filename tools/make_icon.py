"""Generate assets/icon.ico and assets/icon.png (requires Pillow).

The logo: three lines that narrow and fall into a drop, a long video distilled into what matters.
Drawn 4x larger and scaled down, for smooth edges.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw

K = 4  # supersampling
S = 512 * K
ORANGE, WHITE = "#d97757", "#ffffff"
out = Path(__file__).resolve().parent.parent / "assets"
out.mkdir(exist_ok=True)


def drop(cx, cy, r, k):
    """Drop shape: a circle of radius r at (cx, cy) with its tip k above the centre."""
    phi = math.acos(r / k)
    pts = [(cx, cy - k)]
    for i in range(121):
        th = phi + (2 * math.pi - 2 * phi) * i / 120
        pts.append((cx + r * math.sin(th), cy - r * math.cos(th)))
    return pts


img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((16 * K, 16 * K, S - 16 * K, S - 16 * K), radius=110 * K, fill=ORANGE)
for i, w in enumerate((320, 236, 152)):
    y = (120 + i * 64) * K
    d.rounded_rectangle((256 * K - w * K // 2, y, 256 * K + w * K // 2, y + 34 * K), radius=17 * K, fill=WHITE)
d.polygon(drop(256 * K, 378 * K, 38 * K, 70 * K), fill=WHITE)

icon = img.resize((512, 512), Image.LANCZOS)
icon.save(out / "icon.png")
icon.save(out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
