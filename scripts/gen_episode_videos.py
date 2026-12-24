"""触发整集多镜头视频生成（HappyWan 一次任务生成全部连续分镜）并等待。"""
import json
import time

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
r = requests.post(
    f"{BASE}/projects/{pid}/episodes/1/videos",
    json={"force": True},
    timeout=30,
)
print("start", r.status_code, r.text[:300], flush=True)
r.raise_for_status()
jid = r.json()["id"]
t0 = time.time()
while time.time() - t0 < 3000:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    print(j["status"], round(j.get("progress", 0), 2), str(j.get("message", ""))[:140], flush=True)
    if j["status"] in ("succeeded", "failed"):
        print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:2500], "ERR", j.get("error"), flush=True)
        break
    time.sleep(10)
