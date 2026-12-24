"""生成镜头图片联系表 + 角色参考图联系表，便于人工审片。"""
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


def sheet(paths, labels, cols, out, th=420):
    thumbs = []
    f = font(22)
    for p, label in zip(paths, labels):
        im = Image.open(p).convert("RGB")
        w = int(im.width * th / im.height)
        t = im.resize((w, th))
        d = ImageDraw.Draw(t)
        d.rectangle([0, 0, 80, 30], fill=(0, 0, 0))
        d.text((6, 2), label, font=f, fill="white")
        thumbs.append(t)
    cellw = max(t.width for t in thumbs)
    rows = (len(thumbs) + cols - 1) // cols
    img = Image.new("RGB", (cols * cellw, rows * (th + 6)), (10, 12, 13))
    for i, t in enumerate(thumbs):
        x = (i % cols) * cellw + (cellw - t.width) // 2
        y = (i // cols) * (th + 6)
        img.paste(t, (x, y))
    img.save(out, quality=86)
    print(out, img.size)


def main():
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shots = [s for sc in ep["scenes"] for s in sc["shots"]]
    paths, labels = [], []
    for s in shots:
        if s.get("image_url"):
            paths.append(mpath(s["image_url"]))
            labels.append(f"#{s['no']}")
    sheet(paths, labels, 5, OUT / "new_images_sheet.jpg", 420)

    refs = []
    refdir = MEDIA / "refs"
    if refdir.exists():
        for f in sorted(refdir.rglob("*.png")):
            refs.append(f)
    if refs:
        sheet(refs, [f.stem[-6:] for f in refs], 4, OUT / "new_refs_sheet.jpg", 420)


if __name__ == "__main__":
    main()
