"""全面审计短剧流水线产物：数据、剧本、分镜、图片、视频、配音、字幕、成片。"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFont

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
MEDIA = ROOT / "data" / "media"
REVIEW = ROOT / "data" / "review"
REVIEW.mkdir(parents=True, exist_ok=True)
(REVIEW / "frames").mkdir(exist_ok=True)
FFMPEG = "ffmpeg"
FFPROBE = "ffprobe"


def run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="ignore")


def probe(path: Path) -> dict:
    p = run([FFPROBE, "-v", "error", "-show_entries",
             "format=duration,size", "-show_entries",
             "stream=codec_type,codec_name,width,height,r_frame_rate,nb_frames,sample_rate,channels,duration",
             "-of", "json", str(path)])
    try:
        return json.loads(p.stdout or "{}")
    except Exception:
        return {}


def media_path(url: str) -> Path:
    rel = url.split("/media/", 1)[1] if "/media/" in url else url
    return MEDIA / rel


def font(size: int):
    for f in ("C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/arial.ttf"):
        if Path(f).exists():
            try:
                return ImageFont.truetype(f, size)
            except Exception:
                pass
    return ImageFont.load_default()


def label_draw(draw: ImageDraw.ImageDraw, xy, text, fnt, fill="white"):
    x, y = xy
    draw.rectangle([x, y, x + draw.textlength(text, font=fnt) + 8, y + 20], fill=(0, 0, 0))
    draw.text((x + 4, y + 2), text, font=fnt, fill=fill)


def frame_diff(a: Path, b: Path) -> float:
    try:
        ia = Image.open(a).convert("RGB").resize((96, 96))
        ib = Image.open(b).convert("RGB").resize((96, 96))
        pa, pb = list(ia.getdata()), list(ib.getdata())
        total = 0
        for (r1, g1, b1), (r2, g2, b2) in zip(pa, pb):
            total += abs(r1 - r2) + abs(g1 - g2) + abs(b1 - b2)
        return round(total / (len(pa) * 3), 2)
    except Exception:
        return -1


def main() -> None:
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    proj = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    (REVIEW / "project.json").write_text(json.dumps(proj, ensure_ascii=False, indent=2), encoding="utf-8")
    novel_id = proj["novel_id"]
    world = requests.get(f"{BASE}/novels/{novel_id}/world", timeout=30).json()
    (REVIEW / "world.json").write_text(json.dumps(world, ensure_ascii=False, indent=2), encoding="utf-8")
    jobs = requests.get(f"{BASE}/jobs", params={"limit": 50}, timeout=30).json()
    (REVIEW / "jobs.json").write_text(json.dumps(jobs, ensure_ascii=False, indent=2), encoding="utf-8")

    ep = proj["episodes"][0]
    shots = [s for sc in ep["scenes"] for s in sc["shots"]]
    print("=== 项目 ===")
    print("project:", proj["title"], "format:", proj["format"], proj["aspect_ratio"], "style:", proj["style"])
    print("novel:", proj["novel_title"], "episode:", ep["number"], ep["title"], "status:", ep["status"], "plan duration:", ep["duration_sec"])
    print("\n=== 世界观抽取 ===")
    print("entities:", len(world["entities"]), "events:", len(world["events"]), "facts:", len(world["facts"]))
    for t, items in world["grouped"].items():
        print(f"  {t}: {len(items)} ->", "、".join(x["name"] for x in items[:15]))
    print("\n=== 剧本场次 ===")
    for sc in ep["scenes"]:
        print(f"  第{sc['no']}场 {sc['title']} | {sc['interior']}景 {sc['location']} {sc['time_of_day']} | 动作: {sc['action'][:70]}")
        for d in sc["dialogue"]:
            print(f"      {d['character']}（{d.get('parenthetical','')}）: {d['text']}")

    rows = []
    for i, s in enumerate(shots, start=1):
        img = media_path(s["image_url"]) if s.get("image_url") else None
        vid = media_path(s["video_url"]) if s.get("video_url") else None
        aud = media_path(s["audio_url"]) if s.get("audio_url") else None
        row = {"no": i, "shot_id": s["id"], "duration": s["duration"], "status": s["status"],
               "description": s["description"], "dialogue": s["dialogue"], "size": s["size"],
               "angle": s["angle"], "movement": s["movement"],
               "image_prompt": s["image_prompt"], "video_prompt": s["video_prompt"],
               "img": str(img) if img else "", "vid": str(vid) if vid else "", "aud": str(aud) if aud else ""}
        if img and img.exists():
            with Image.open(img) as im:
                row["img_size"] = list(im.size)
        if vid and vid.exists():
            p = probe(vid)
            row["vid_probe"] = p
            vdur = float(p.get("format", {}).get("duration") or 0)
            row["vid_duration"] = vdur
            vstream = [st for st in p.get("streams", []) if st.get("codec_type") == "video"]
            row["vid_frames"] = vstream[0].get("nb_frames") if vstream else ""
            row["vid_size"] = vstream[0].get("width"), vstream[0].get("height") if vstream else ("", "")
            fdir = REVIEW / "frames"
            times = [max(0.0, vdur * 0.08), vdur * 0.5, max(0.0, vdur * 0.92)]
            frames = []
            for k, t in enumerate(times):
                fp = fdir / f"shot{i:02d}_{k}.jpg"
                out = run([FFMPEG, "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(vid), "-frames:v", "1", "-q:v", "3", str(fp)])
                frames.append(fp if fp.exists() else None)
            row["frames"] = [str(x) if x else "" for x in frames]
            if all(frames):
                row["motion_diff_08_50"] = frame_diff(frames[0], frames[1])
                row["motion_diff_50_92"] = frame_diff(frames[1], frames[2])
        if aud and aud.exists():
            p = probe(aud)
            row["aud_probe"] = p
            row["aud_duration"] = float(p.get("format", {}).get("duration") or 0)
        rows.append(row)
        print(f"\n=== 镜头 {i} (dur {s['duration']}s) ===")
        print("  size/angle/move:", s["size"], s["angle"], s["movement"])
        print("  description:", s["description"])
        print("  dialogue:", s["dialogue"] or "(空)")
        print("  image_prompt:", s["image_prompt"][:160])
        print("  video_prompt:", s["video_prompt"][:160])
        print("  vid:", row.get("vid_duration"), "frames:", row.get("vid_frames"), "size:", row.get("vid_size"),
              "motion:", row.get("motion_diff_08_50"), row.get("motion_diff_50_92"),
              "aud_dur:", row.get("aud_duration"), "aud_truncated:", bool(row.get("aud_duration") and row["aud_duration"] > s["duration"] + 0.15))
    (REVIEW / "shots_audit.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- 成片审计 ----
    final = media_path(ep["final_url"])
    fp_info = probe(final)
    print("\n=== 成片 ===")
    print("final:", final, "probe:", json.dumps(fp_info, ensure_ascii=False)[:500])
    dur = float(fp_info.get("format", {}).get("duration") or 0)
    final_frames = []
    for k in range(12):
        t = dur * (k + 0.5) / 12
        f = REVIEW / "frames" / f"final_{k:02d}.jpg"
        run([FFMPEG, "-y", "-v", "error", "-ss", f"{t:.3f}", "-i", str(final), "-frames:v", "1", "-q:v", "3", str(f)])
        if f.exists():
            final_frames.append(f)
    # 静音检测
    sd = run([FFMPEG, "-hide_banner", "-i", str(final), "-af", "silencedetect=noise=-45dB:d=0.4", "-f", "null", "-"])
    sil = [ln.strip() for ln in sd.stderr.splitlines() if "silence_" in ln]
    print("silence segments:", sil[:20])
    (REVIEW / "final_audit.json").write_text(json.dumps({"probe": fp_info, "silence": sil}, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---- 字幕 ----
    srt_path = media_path(ep["subtitle_url"]) if ep.get("subtitle_url") else None
    if srt_path and srt_path.exists():
        srt = srt_path.read_text(encoding="utf-8")
        (REVIEW / "episode.srt").write_text(srt, encoding="utf-8")
        print("\n=== 字幕 SRT ===")
        print(srt)

    # ---- 联系表：SDXL 图片 ----
    imgs = [Path(r["img"]) for r in rows if r.get("img") and Path(r["img"]).exists()]
    if imgs:
        th = 420
        thumbs = []
        for i, p in enumerate(imgs, start=1):
            im = Image.open(p).convert("RGB")
            w = int(im.width * th / im.height)
            thumb = im.resize((w, th))
            d = ImageDraw.Draw(thumb)
            label_draw(d, (4, 4), f"#{i}", font(20))
            thumbs.append(thumb)
        cols = 5
        cellw = max(t.width for t in thumbs)
        sheet = Image.new("RGB", (cols * cellw, 2 * (th + 8)), (12, 14, 15))
        for idx, t in enumerate(thumbs):
            x = (idx % cols) * cellw + (cellw - t.width) // 2
            y = (idx // cols) * (th + 8)
            sheet.paste(t, (x, y))
        sheet.save(REVIEW / "sheet_images.jpg", quality=85)
        print("\nsheet_images:", REVIEW / "sheet_images.jpg")

    # ---- 联系表：Wan 视频三帧 ----
    for half, chunk in (("a", rows[:5]), ("b", rows[5:])):
        tiles = []
        fnt = font(16)
        for r in chunk:
            frames = [Path(x) for x in r.get("frames", []) if x and Path(x).exists()]
            if not frames:
                continue
            th = 300
            tils = []
            for k, f in enumerate(frames):
                im = Image.open(f).convert("RGB")
                w = int(im.width * th / im.height)
                im = im.resize((w, th))
                d = ImageDraw.Draw(im)
                label_draw(d, (3, 3), f"#{r['no']} t{k}", fnt)
                tils.append(im)
            tiles.append((r["no"], tils))
        if tiles:
            cellw = max(t.width for _n, ts in tiles for t in ts)
            sheet = Image.new("RGB", (3 * cellw, len(tiles) * (th + 6)), (12, 14, 15))
            for row_i, (no, ts) in enumerate(tiles):
                for col_i, t in enumerate(ts):
                    sheet.paste(t, (col_i * cellw + (cellw - t.width) // 2, row_i * (th + 6)))
            sheet.save(REVIEW / f"sheet_video_{half}.jpg", quality=85)
            print(f"sheet_video_{half}:", REVIEW / f"sheet_video_{half}.jpg")

    # ---- 联系表：成片 12 帧 ----
    if final_frames:
        th = 300
        tils = []
        for k, f in enumerate(final_frames):
            im = Image.open(f).convert("RGB")
            w = int(im.width * th / im.height)
            im = im.resize((w, th))
            label_draw(ImageDraw.Draw(im), (3, 3), f"t={dur * (k + 0.5) / 12:.0f}s", font(16))
            tils.append(im)
        cols = 6
        cellw = max(t.width for t in tils)
        sheet = Image.new("RGB", (cols * cellw, 2 * (th + 6)), (12, 14, 15))
        for idx, t in enumerate(tils[:12]):
            sheet.paste(t, ((idx % cols) * cellw + (cellw - t.width) // 2, (idx // cols) * (th + 6)))
        sheet.save(REVIEW / "sheet_final.jpg", quality=85)
        print("sheet_final:", REVIEW / "sheet_final.jpg")


if __name__ == "__main__":
    main()
