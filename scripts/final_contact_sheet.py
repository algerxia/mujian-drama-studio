"""从新成片按镜头中点抽帧，生成最终成片联系表。"""
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = r"C:\ProgramData\chocolatey\bin\ffmpeg.exe"
ep = json.loads((ROOT / "data/review/episode1_analysis.json").read_text(encoding="utf-8"))
epdata = ep["episode"]
pid = ep["project"]["id"]
final_url = epdata.get("final_url") or ""
final = ROOT / "data" / "media" / final_url.split("/media/", 1)[1]
outdir = ROOT / "data/review/final_frames"
outdir.mkdir(parents=True, exist_ok=True)
for old in outdir.glob("*.jpg"):
    old.unlink()
shots = [s for sc in ep["scenes"] for s in sc["shots"]]
t = 0.0
paths = []
for s in shots:
    mid = t + s["duration"] / 2
    out = outdir / f"final_shot_{s['no']:02d}.jpg"
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{mid:.2f}", "-i", str(final),
         "-frames:v", "1", "-vf", "scale=360:-1", str(out)],
        capture_output=True, text=True,
    )
    if out.exists():
        paths.append((s["no"], out))
    t += s["duration"]

try:
    font = ImageFont.truetype("C:/Windows/Fonts/msyh.ttc", 22)
except Exception:
    font = ImageFont.load_default()
thumbs = []
for no, p in paths:
    im = Image.open(p).convert("RGB")
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, 70, 30], fill=(0, 0, 0))
    d.text((6, 2), f"#{no}", fill="white", font=font)
    thumbs.append(im)
cols = 4
cellw = max(im.width for im in thumbs)
cellh = max(im.height for im in thumbs)
rows = (len(thumbs) + cols - 1) // cols
sheet = Image.new("RGB", (cols * cellw, rows * cellh), (10, 12, 13))
for i, im in enumerate(thumbs):
    sheet.paste(im, ((i % cols) * cellw, (i // cols) * cellh))
out = ROOT / "data/review/final_sheet.jpg"
sheet.save(out, quality=88)
print(out, sheet.size)
