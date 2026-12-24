"""端到端冒烟测试：整集制作（出图 → 可选图生视频 → 配音 → 合成）。"""
import json
import sys
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    with_videos = "--videos" in sys.argv
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    number = ep["number"]
    body = {"with_videos": with_videos, "with_tts": True, "force": "--force" in sys.argv, "video_limit": 1 if "--one-video" in sys.argv else None}
    r = requests.post(f"{BASE}/projects/{pid}/episodes/{number}/render", json=body, timeout=30)
    print("render", r.status_code, r.text[:300])
    r.raise_for_status()
    jid = r.json()["id"]
    print("job", jid, "with_videos", with_videos)
    for _ in range(1200):
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        print(j["status"], round(j["progress"], 2), j["message"][:120], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:1200], "ERR", j.get("error"), flush=True)
            break
        time.sleep(5)
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    print("EP", ep["number"], ep["title"], "status", ep["status"], "final", ep.get("final_url"))
    for sc in ep["scenes"]:
        for sh in sc["shots"]:
            print("SHOT", sh["no"], sh["status"], "img", bool(sh["image_url"]), "vid", bool(sh["video_url"]), "aud", bool(sh["audio_url"]))


if __name__ == "__main__":
    main()
