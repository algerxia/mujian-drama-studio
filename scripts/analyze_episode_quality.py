"""抽帧并统计第 1 集各镜头视频/图片的技术指标与动态量。"""
import json
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = r"C:\ProgramData\chocolatey\bin\ffmpeg.exe"
FFPROBE = r"C:\ProgramData\chocolatey\bin\ffprobe.exe"
ep = json.loads((ROOT / "data/review/episode1_analysis.json").read_text(encoding="utf-8"))
outdir = ROOT / "data/review/video_analysis"
outdir.mkdir(parents=True, exist_ok=True)
rows = []


def media_path(url: str) -> Path:
    return ROOT / "data" / "media" / url.split("/media/", 1)[1]


def probe(p: Path) -> dict:
    r = subprocess.run(
        [FFPROBE, "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,r_frame_rate,codec_name,bit_rate:format=duration,size", "-of", "json", str(p)],
        capture_output=True, text=True,
    )
    d = json.loads(r.stdout or "{}")
    s = (d.get("streams") or [{}])[0]
    f = d.get("format") or {}
    return {
        "width": s.get("width"), "height": s.get("height"), "fps": s.get("r_frame_rate"),
        "codec": s.get("codec_name"), "bit_rate": s.get("bit_rate"),
        "duration": float(f.get("duration") or 0), "size": int(f.get("size") or 0),
    }


for sc in ep["scenes"]:
    for s in sc["shots"]:
        no = s["no"]
        img = media_path(s["image_url"]) if s.get("image_url") else None
        vid = media_path(s["video_url"]) if s.get("video_url") else None
        row = {"no": no, "scene": sc["no"], "duration": s["duration"], "dialogue": s.get("dialogue") or ""}
        if img and img.exists():
            with Image.open(img) as im:
                row["image_size"] = list(im.size)
        if vid and vid.exists():
            row["video"] = probe(vid)
            d = row["video"]["duration"]
            d = d or s["duration"]
            fdir = outdir / f"shot_{no:02d}"
            fdir.mkdir(exist_ok=True)
            frames = []
            for i, pct in enumerate((0.12, 0.5, 0.88)):
                t = max(0.0, min(d - 0.05, d * pct))
                fp = fdir / f"f_{i}.jpg"
                subprocess.run(
                    [FFMPEG, "-y", "-loglevel", "error", "-ss", f"{t:.3f}", "-i", str(vid),
                     "-frames:v", "1", "-vf", "scale=480:-1", str(fp)],
                    capture_output=True, text=True,
                )
                if fp.exists():
                    frames.append(fp)
            if len(frames) >= 2:
                arrs = [np.asarray(Image.open(f).convert("L").resize((160, 160)), dtype=np.float32) for f in frames]
                diffs = [float(np.abs(arrs[i + 1] - arrs[i]).mean()) for i in range(len(arrs) - 1)]
                row["frame_motion_abs"] = round(sum(diffs) / len(diffs), 2)
                row["frame_motion_diffs"] = [round(x, 2) for x in diffs]
            # 帧间变化像素比例（>12 灰度）
            if len(frames) >= 2:
                arrs = [np.asarray(Image.open(f).convert("L").resize((160, 160)), dtype=np.float32) for f in frames]
                changed = [float((np.abs(arrs[i + 1] - arrs[i]) > 12).mean() * 100) for i in range(len(arrs) - 1)]
                row["changed_pixel_pct"] = [round(x, 1) for x in changed]
        rows.append(row)

out = outdir / "metrics.json"
out.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
for r in rows:
    v = r.get("video") or {}
    print(
        f"shot {r['no']:>2} | img {r.get('image_size')} | vid {v.get('width')}x{v.get('height')} "
        f"dur={v.get('duration')} kbps={round(int(v.get('bit_rate') or 0)/1000)} | "
        f"motion={r.get('frame_motion_abs')} changed%={r.get('changed_pixel_pct')} | dlg={bool(r['dialogue'])}"
    )
