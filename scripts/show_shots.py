import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
ep = p["episodes"][0]
for sc in ep["scenes"]:
    print("=== SCENE", sc["no"], sc["location"])
    for s in sc["shots"]:
        print(f"--- shot {s['no']} | {s['description']}")
        print("dialogue:", (s["dialogue"] or "").replace("\n", " / "))
        print("image_prompt:", (s["image_prompt"] or "")[:220])
    print()
