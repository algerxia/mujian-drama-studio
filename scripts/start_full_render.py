"""触发完整版第 1 集渲染：全部 10 个镜头生成 Wan 视频 + 配音 + 合成。"""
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
    number = ep["number"]
    r = requests.post(
        f"{BASE}/projects/{pid}/episodes/{number}/render",
        json={"with_videos": True, "with_tts": True, "force": False, "video_limit": None},
        timeout=30,
    )
    print(r.status_code, r.text[:500], flush=True)
    r.raise_for_status()
    jid = r.json()["id"]
    (ROOT / "data" / "last_render_job.txt").write_text(jid, encoding="utf-8")
    print("job", jid, flush=True)
    for _ in range(3000):
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        print(j["status"], round(j["progress"], 3), j["message"][:140], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:1500], "ERR", j.get("error"), flush=True)
            break
        time.sleep(10)
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shots = [s for sc in ep["scenes"] for s in sc["shots"]]
    print("EP", ep["number"], ep["status"], "final", ep.get("final_url"))
    for s in shots:
        print("SHOT", s["no"], s["status"], "img", bool(s["image_url"]), "vid", bool(s["video_url"]), "aud", bool(s["audio_url"]), "dur", s["duration"])


if __name__ == "__main__":
    main()
