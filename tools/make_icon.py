"""Generate assets/icon.ico and assets/icon.png (requires Pillow)."""
from pathlib import Path

from PIL import Image, ImageDraw

S = 512
out = Path(__file__).resolve().parent.parent / "assets"
out.mkdir(exist_ok=True)

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((16, 16, S - 16, S - 16), radius=110, fill="#d97757")
# Play triangle (the video) next to short lines, then text lines (the summary).
d.polygon([(120, 150), (120, 290), (235, 220)], fill="white")
d.rounded_rectangle((280, 190, 392, 216), radius=13, fill="white")
d.rounded_rectangle((280, 236, 360, 262), radius=13, fill="white")
for i, w in enumerate((272, 210, 240)):
    y = 330 + i * 52
    d.rounded_rectangle((120, y, 120 + w, y + 26), radius=13, fill="white")

img.save(out / "icon.png")
img.save(out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
