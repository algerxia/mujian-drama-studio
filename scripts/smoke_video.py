"""单镜头 Wan2.2 图生视频冒烟测试。"""
import json
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shot = ep["scenes"][0]["shots"][0]
    print("shot", shot["id"], "duration", shot["duration"], "has_image", bool(shot["image_url"]))
    r = requests.post(f"{BASE}/shots/{shot['id']}/video", timeout=30)
    print("video", r.status_code, r.text[:300])
    r.raise_for_status()
    jid = r.json()["id"]
    for _ in range(600):
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        print(j["status"], round(j["progress"], 2), j["message"][:140], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:1200], "ERR", j.get("error"), flush=True)
            break
        time.sleep(5)
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shot = ep["scenes"][0]["shots"][0]
    print("AFTER shot status", shot["status"], "video", shot["video_url"])


if __name__ == "__main__":
    main()
