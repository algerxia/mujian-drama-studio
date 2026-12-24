"""触发当前项目的导演级镜头提示词生成并等待完成。"""
import json
import time

import requests

BASE = "http://127.0.0.1:8088/api"
pid = "prj40b69c2b681c436397c1128007b8c1dc"
r = requests.post(f"{BASE}/projects/{pid}/episodes/1/cinematic-prompts", timeout=60)
print("START", r.status_code, r.text[:200], flush=True)
r.raise_for_status()
jid = r.json()["id"]
t = time.time()
while time.time() - t < 3600:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=30).json()
    print(f"{j['status']} {j['progress']:.2f} {j['message'][:100]}", flush=True)
    if j["status"] in ("succeeded", "failed"):
        print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:800], "ERR", j.get("error"), flush=True)
        break
    time.sleep(12)
