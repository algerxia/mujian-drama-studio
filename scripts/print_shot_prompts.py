import sys
import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
ep = p["episodes"][0]
want = {int(x) for x in sys.argv[1:]}
for sc in ep["scenes"]:
    for s in sc["shots"]:
        if s["no"] in want:
            print("=== shot", s["no"])
            print("image_prompt:", s["image_prompt"])
            print("video_prompt:", s["video_prompt"])
