"""强制用当前图片模型生成单个素材并等待。"""
import sys
import time

import requests

BASE = "http://127.0.0.1:8088/api"
aid = sys.argv[1]
r = requests.post(f"{BASE}/assets/{aid}/generate?force=true", timeout=30)
print("start", r.status_code, r.text[:300], flush=True)
r.raise_for_status()
jid = r.json()["id"]
t0 = time.time()
while time.time() - t0 < 1800:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    print(j["status"], round(j.get("progress", 0), 2), str(j.get("message", ""))[:120], flush=True)
    if j["status"] in ("succeeded", "failed"):
        print("RESULT", str(j.get("result") or j.get("error"))[:1000], flush=True)
        break
    time.sleep(5)
