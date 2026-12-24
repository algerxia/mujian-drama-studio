"""生成诊断用对照图：每个镜头一行（分镜图 + 视频三帧）。"""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ep = json.loads((ROOT / "data/review/episode1_analysis.json").read_text(encoding="utf-8"))
shots = [s for sc in ep["scenes"] for s in sc["shots"]]
outdir = ROOT / "data/review/video_analysis"
try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 18)
except Exception:
    font = ImageFont.load_default()
TILE_H = 240
GAP = 6


def tile(p: Path) -> Image.Image:
    im = Image.open(p).convert("RGB")
    w = int(im.width * TILE_H / im.height)
    return im.resize((w, TILE_H))


for start in range(1, 15, 7):
    rows = shots[start - 1:start + 6]
    rendered = []
    for s in rows:
        no = s["no"]
        paths = [ROOT / "data" / "media" / s["image_url"].split("/media/", 1)[1]]
        paths += sorted((outdir / f"shot_{no:02d}").glob("f_*.jpg"))[:3]
        rendered.append((no, [tile(p) for p in paths if p.exists()]))
    row_h = TILE_H + 26
    w = max(sum(im.width for im in ims) + GAP * (len(ims) - 1) for _, ims in rendered)
    sheet = Image.new("RGB", (w, row_h * len(rendered)), (15, 17, 19))
    d = ImageDraw.Draw(sheet)
    for ri, (no, ims) in enumerate(rendered):
        y = ri * row_h
        d.text((6, y + 2), f"镜头 {no}（分镜图 / 视频 3 帧）", fill=(255, 255, 255), font=font)
        x = 0
        for im in ims:
            sheet.paste(im, (x, y + 24))
            x += im.width + GAP
    out = outdir / f"diagnosis_shots_{start}-{start + len(rows) - 1}.jpg"
    sheet.save(out, quality=88)
    print(out, sheet.size)
