"""生成新的素材审阅图：角色（底模+统一服装）与场景（俯视图+三视图+场景画面）。"""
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


def mpath(url: str) -> Path:
    return MEDIA / url.split("/media/", 1)[1]


def label(im, text, f):
    d = ImageDraw.Draw(im)
    tw = d.textlength(text, font=f)
    d.rectangle([0, 0, tw + 16, 32], fill=(0, 0, 0))
    d.text((6, 2), text, font=f, fill="white")
    return im


def fit(im, h):
    w = int(im.width * h / im.height)
    return im.resize((w, h))


def main():
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    chars = [a for a in d["items"] if a["type"] == "character" and a.get("image_url")]
    locs = [a for a in d["items"] if a["type"] == "location" and a.get("image_url")]
    f = font(22)

    # 角色：底模卡 + 统一服装单人参考
    rows = []
    for a in chars:
        det = a.get("details") or {}
        imgs = [mpath(a["image_url"])]
        out = det.get("outfit") or {}
        ref = out.get("ref")
        if ref:
            p = mpath(ref)
            if p.exists():
                imgs.append(p)
        tile_h = 360
        tiles = []
        for i, p in enumerate(imgs):
            im = Image.open(p).convert("RGB")
            t = fit(im, tile_h)
            if i == 0:
                t = label(t.copy(), a["name"] + " · 底模（无外衣）", f)
            else:
                t = label(t.copy(), a["name"] + " · 统一服装", f)
            tiles.append(t)
        rows.append(tiles)
    if rows:
        total_w = sum(t.width for t in rows[0]) + 8
        total_h = len(rows) * (360 + 8)
        sheet = Image.new("RGB", (total_w, total_h), (12, 14, 15))
        for r, tiles in enumerate(rows):
            x = 0
            for t in tiles:
                sheet.paste(t, (x, r * 368))
                x += t.width + 8
        sheet.save(OUT / "new_character_base_outfit.jpg", quality=86)
        print("characters", sheet.size)

    # 场景：俯视 + 三视 + 场景画面
    for a in locs:
        det = a.get("details") or {}
        st = det.get("structure") or {}
        if not st.get("top"):
            continue
        tiles = []
        for url, name in ((st.get("top"), "结构俯视图"), (st.get("three_view"), "结构三视图"), (a["image_url"], "场景画面 2x2")):
            p = mpath(url)
            if p.exists():
                t = fit(Image.open(p).convert("RGB"), 480)
                tiles.append(label(t, f"{a['name']} · {name}", f))
        if not tiles:
            continue
        w = sum(t.width for t in tiles) + 8 * (len(tiles) - 1)
        sheet = Image.new("RGB", (w, 480), (12, 14, 15))
        x = 0
        for t in tiles:
            sheet.paste(t, (x, 0))
            x += t.width + 8
        safe = a["name"].replace("/", "_")
        sheet.save(OUT / f"loc_{safe}.jpg", quality=84)
        print("loc", a["name"], sheet.size)


if __name__ == "__main__":
    main()
