"""用方舟音频理解模型转写分镜视频自带音轨，确认视频生成是否包含对白。"""
import base64
import subprocess
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = r"C:\ProgramData\chocolatey\bin\ffmpeg.exe"
key = [l.split("=", 1)[1].strip() for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines() if l.startswith("ARK_API_KEY=")][0]
ep_dir = ROOT / "data/media" / Path((ROOT / "data/last_project_id.txt").read_text(encoding="utf-8").strip()).parent.name if False else None
pid = (ROOT / "data/last_project_id.txt").read_text(encoding="utf-8").strip()
project = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in project["episodes"][0]["scenes"] for s in sc["shots"]}

for no in [int(x) for x in sys.argv[1:]]:
    s = shots[no]
    if not s.get("video_url"):
        print("shot", no, "no video")
        continue
    video = ROOT / "data/media" / s["video_url"].split("/media/", 1)[1]
    audio = ROOT / "data" / "review" / f"stt_shot_{no:02d}.mp3"
    audio.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(video), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "64k", str(audio)],
        capture_output=True, text=True,
    )
    b64 = base64.b64encode(audio.read_bytes()).decode()
    r = requests.post(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        json={
            "model": "doubao-seed-2-0-lite-260428",
            "messages": [{
                "role": "user",
                "content": [
                    {"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}},
                    {"type": "text", "text": "请逐字转写这段音频里的中文对白；同时说明有哪些环境声/动作声。如果只有环境声、没有人声对白，请直接说‘无人声对白’。不要推测。"},
                ],
            }],
            "max_tokens": 500,
        },
        timeout=180,
    )
    print("=== shot", no, "===", r.status_code)
    print(r.text[:1500])
