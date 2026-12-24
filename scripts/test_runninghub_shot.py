"""用当前镜头 7 测一次 RunningHub HappyWan 单镜头（音频开启）。"""
import json
import time

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]}
s = shots[7]
r = requests.post(f"{BASE}/shots/{s['id']}/video", timeout=30)
print("start", r.status_code, r.text[:200], flush=True)
r.raise_for_status()
jid = r.json()["id"]
t0 = time.time()
while time.time() - t0 < 2400:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    print(j["status"], round(j.get("progress", 0), 2), str(j.get("message", ""))[:120], flush=True)
    if j["status"] in ("succeeded", "failed"):
        print("RESULT", json.dumps(j, ensure_ascii=False)[:1500], flush=True)
        break
    time.sleep(8)
