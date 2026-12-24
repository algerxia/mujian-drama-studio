"""合成第 1 集成片（使用现有分镜图/视频/配音）。"""
import json
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
r = requests.post(f"{BASE}/projects/{pid}/episodes/1/assemble", timeout=30)
print("start", r.status_code, r.text[:250], flush=True)
r.raise_for_status()
jid = r.json()["id"]
t = time.time()
while time.time() - t < 1200:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    print(j["status"], round(j.get("progress", 0), 2), j.get("message", "")[:100], flush=True)
    if j["status"] in ("succeeded", "failed"):
        print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:1000], "ERR", j.get("error"), flush=True)
        break
    time.sleep(5)
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
ep = p["episodes"][0]
print("final", ep.get("final_url"), "subtitle", ep.get("subtitle_url"), "meta", json.dumps(ep.get("final_meta") or {}, ensure_ascii=False)[:500], flush=True)
