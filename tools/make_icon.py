"""Generate assets/icon.ico and assets/icon.png (requires Pillow).

The logo: three lines that narrow and fall into a drop, a long video distilled into what matters.
Drawn 4x larger and scaled down, for smooth edges. Each small size (taskbar, title bar, Start menu)
is drawn on its own with the lines snapped to whole pixels, so it stays sharp instead of blurry.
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


def render(n, ss=8):
    """The logo at n x n pixels; below 128 px the bars snap to whole pixels."""
    f = n / 512
    snap = (lambda v: round(v)) if n < 128 else (lambda v: v)
    S2 = n * ss
    img = Image.new("RGBA", (S2, S2), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    m = snap(16 * f)
    d.rounded_rectangle((m * ss, m * ss, S2 - m * ss, S2 - m * ss), radius=110 * f * ss, fill=ORANGE)
    t = max(1, snap(34 * f))
    for i, w in enumerate((320, 236, 152)):
        half = snap(w * f) / 2 if n >= 128 else (round(w * f / 2 - (n % 2) / 2) + (n % 2) / 2)
        y = snap((120 + i * 64) * f)
        d.rounded_rectangle(((n / 2 - half) * ss, y * ss, (n / 2 + half) * ss, (y + t) * ss), radius=t * ss / 2, fill=WHITE)
    d.polygon(drop(n / 2 * ss, 378 * f * ss, 38 * f * ss, 70 * f * ss), fill=WHITE)
    return img.resize((n, n), Image.LANCZOS if n >= 128 else Image.BOX)


SIZES = (16, 20, 24, 32, 36, 40, 48, 64, 96, 128, 256)
render(512, K).save(out / "icon.png")
frames = [render(n) for n in SIZES]
frames[-1].save(out / "icon.ico", sizes=[(n, n) for n in SIZES], append_images=frames[:-1])
