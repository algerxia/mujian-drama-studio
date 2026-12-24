"""用新的导演/编剧提示词与方舟强文本模型重生成第 1 集。"""
import json
import time

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
extra = (
    "请严格按 4 场戏执行；每场 1-2 句对白，全剧 6-8 句；不要旁白、内心独白和画外音；"
    "不要用角色向观众解释前情；多用动作、物件、眼神和潜台词；结尾必须留一个具体悬念。"
)
r = requests.post(f"{BASE}/projects/{pid}/script", json={"episode_number": 1, "extra_prompt": extra}, timeout=30)
print("start", r.status_code, r.text[:300], flush=True)
r.raise_for_status()
jid = r.json()["id"]
t0 = time.time()
while time.time() - t0 < 1800:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    print(j["status"], round(j.get("progress", 0), 2), str(j.get("message", ""))[:120], flush=True)
    if j["status"] in ("succeeded", "failed"):
        print("RESULT", json.dumps(j.get("result") or j.get("error"), ensure_ascii=False)[:2000], flush=True)
        break
    time.sleep(5)
