"""校验完整成片：所有镜头是否有视频/图片/配音，成片规格与时长。"""
import json
import subprocess
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shots = [s for sc in ep["scenes"] for s in sc["shots"]]
    print("EPISODE", ep["number"], ep["title"], "status", ep["status"], "scene", len(ep["scenes"]), "shots", len(shots))
    print("target_duration", ep.get("duration_sec"), "final", ep.get("final_url"))
    vids = sum(1 for s in shots if s.get("video_url"))
    imgs = sum(1 for s in shots if s.get("image_url"))
    auds = sum(1 for s in shots if s.get("audio_url"))
    print("media coverage: images", imgs, "videos", vids, "audios", auds)
    total = sum(float(s.get("duration") or 0) for s in shots)
    print("shots total duration", round(total, 2))
    for s in shots:
        print(" SHOT", s["no"], "dur", s["duration"], "status", s["status"], "img", bool(s["image_url"]), "vid", bool(s["video_url"]), "aud", bool(s["audio_url"]), "|", s["dialogue"][:30])
    if ep.get("final_url"):
        rel = ep["final_url"].split("/media/", 1)[1]
        f = ROOT / "data" / "media" / rel
        print("final file", f, "exists", f.exists(), "bytes", f.stat().st_size if f.exists() else 0)
        if f.exists():
            out = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration,size", "-show_entries",
                 "stream=codec_type,codec_name,width,height,r_frame_rate,channels,sample_rate", "-of", "json", str(f)],
                capture_output=True, text=True,
            )
            print(out.stdout)
    if ep.get("subtitle_url"):
        f = ROOT / "data" / "media" / ep["subtitle_url"].split("/media/", 1)[1]
        print("subtitle file", f, "exists", f.exists(), "chars", f.stat().st_size if f.exists() else 0)


if __name__ == "__main__":
    main()
