"""单镜头配音测试：python test_shot_audio.py <镜头序号>"""
import json
import sys
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    no = int(sys.argv[1]) if len(sys.argv) > 1 else 1
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shot = next(s for sc in ep["scenes"] for s in sc["shots"] if s["no"] == no)
    print("shot", shot["no"], "dur", shot["duration"], "dialogue:", shot["dialogue"])
    r = requests.post(f"{BASE}/shots/{shot['id']}/audio", timeout=30)
    print(r.status_code, r.text[:300])
    r.raise_for_status()
    jid = r.json()["id"]
    for _ in range(240):
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        print(j["status"], round(j["progress"], 2), j["message"][:120], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:800], "ERR", j.get("error"), flush=True)
            break
        time.sleep(4)
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    shot = next(s for sc in p["episodes"][0]["scenes"] for s in sc["shots"] if s["no"] == no)
    print("AFTER dur", shot["duration"], "audio", shot["audio_url"])


if __name__ == "__main__":
    main()
