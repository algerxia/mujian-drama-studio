"""把素材库所有设定卡拼成分类联系表，便于审阅。"""
import requests
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "data" / "media"
OUT = ROOT / "data" / "review"
OUT.mkdir(parents=True, exist_ok=True)


def font(size=20):
    for f in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf"):
        if Path(f).exists():
            try:
                return ImageFont.truetype(f, size)
            except Exception:
                pass
    return ImageFont.load_default()


def make_sheet(items, out_name, cols, target_h=380):
    thumbs = []
    f = font(22)
    for a in items:
        if not a.get("image_url"):
            continue
        p = MEDIA / a["image_url"].split("/media/", 1)[1]
        if not p.exists():
            continue
        im = Image.open(p).convert("RGB")
        w = int(im.width * target_h / im.height)
        t = im.resize((w, target_h))
        d = ImageDraw.Draw(t)
        label = a["name"]
        tw = d.textlength(label, font=f)
        d.rectangle([0, 0, tw + 16, 32], fill=(0, 0, 0))
        d.text((6, 2), label, font=f, fill="white")
        thumbs.append(t)
    if not thumbs:
        print("skip", out_name)
        return
    cellw = max(t.width for t in thumbs)
    rows = (len(thumbs) + cols - 1) // cols
    sheet = Image.new("RGB", (cols * cellw, rows * (target_h + 8)), (12, 14, 15))
    for i, t in enumerate(thumbs):
        sheet.paste(t, ((i % cols) * cellw + (cellw - t.width) // 2, (i // cols) * (target_h + 8)))
    path = OUT / out_name
    sheet.save(path, quality=86)
    print(path, sheet.size)


def main():
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    g = d["grouped"]
    make_sheet(g.get("character", []), "assets_characters.jpg", 2, 360)
    make_sheet(g.get("location", []), "assets_locations.jpg", 3, 520)
    make_sheet(g.get("prop", []), "assets_props.jpg", 4, 460)


if __name__ == "__main__":
    main()
