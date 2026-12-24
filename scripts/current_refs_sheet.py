"""拼一张当前角色脸部参考图联系表（只含当前素材库引用的 ref）。"""
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
assets = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()["items"]
tiles = []
for a in assets:
    if a["type"] != "character":
        continue
    ref = (a.get("details") or {}).get("face_ref")
    if not ref:
        continue
    p = ROOT / "data" / "media" / ref.split("/media/", 1)[1]
    if not p.exists():
        continue
    im = Image.open(p).convert("RGB")
    im.thumbnail((360, 360))
    d = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 20)
    except Exception:
        font = ImageFont.load_default()
    d.rectangle([0, 0, 90, 28], fill=(0, 0, 0))
    d.text((4, 1), a["name"], fill="white", font=font)
    tiles.append(im)
if tiles:
    w = sum(t.width for t in tiles) + 6 * (len(tiles) - 1)
    h = max(t.height for t in tiles)
    sheet = Image.new("RGB", (w, h), (12, 14, 15))
    x = 0
    for t in tiles:
        sheet.paste(t, (x, 0))
        x += t.width + 6
    out = ROOT / "data" / "review" / "new_refs_current.jpg"
    sheet.save(out, quality=88)
    print(out, sheet.size)
