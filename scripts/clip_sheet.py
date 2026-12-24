"""把视频抽帧拼成一张联系表，便于人工/看图模型检查。"""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

frames_dir = Path(sys.argv[1])
out = Path(sys.argv[2])
labels = sys.argv[3:] or ["0s", "2s", "4s"]
files = sorted(frames_dir.glob("f_*.jpg"))
tiles = []
for p in files:
    im = Image.open(p).convert("RGB")
    tiles.append(im)
for p, label in zip(files, labels):
    im = Image.open(p).convert("RGB")
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 20)
    except Exception:
        font = ImageFont.load_default()
    d.rectangle([0, 0, 80, 30], fill=(0, 0, 0))
    d.text((6, 2), label, fill="white", font=font)
gap = 6
w = sum(t.width for t in tiles) + gap * (len(tiles) - 1)
h = max(t.height for t in tiles)
sheet = Image.new("RGB", (w, h), (12, 14, 15))
x = 0
for t in tiles:
    sheet.paste(t, (x, 0))
    x += t.width + gap
out.parent.mkdir(parents=True, exist_ok=True)
sheet.save(out, quality=88)
print(out, sheet.size)
