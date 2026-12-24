import json
import time

import requests

BASE = "http://127.0.0.1:8088/api"
# 使用当前书库唯一的来源小说做一次小规模端到端验证；默认值在 UI/API 中是 100000。
ns = requests.get(f"{BASE}/novels", timeout=30).json()
source = ns[0]["id"]
payload = {
    "source_novel_ids": [source],
    "target_chars": 10000,
    "chapter_count": 3,
    "title": "",
    "author": "幕间原创",
    "genre": "民国悬疑、家族旧案",
    "premise": "年轻女医师回城追查父辈旧案，与旧日对手在雪夜结盟；用新案件揭开旧案，但真相会动摇她对父亲的记忆。",
    "extra_prompt": "保留悬疑推进和人物对峙，不要狗血感情线；每章末留下钩子。",
    "auto_analyze": False,
}
r = requests.post(f"{BASE}/novels/generate", json=payload, timeout=60)
print("START", r.status_code, r.text[:1000], flush=True)
r.raise_for_status()
job = r.json()
jid = job["id"]
t0 = time.time()
last = ""
while time.time() - t0 < 3600:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=30).json()
    line = f"{j['status']} {j['progress']:.2f} {j['message']}"
    if line != last:
        print(line, flush=True)
        last = line
    if j["status"] in ("succeeded", "failed"):
        print("FINAL", json.dumps(j.get("result") or {"error": j.get("error")}, ensure_ascii=False)[:3000], flush=True)
        break
    time.sleep(4)
