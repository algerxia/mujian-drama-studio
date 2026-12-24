"""按已内化的《故事》技能重生成第 1 集剧本。"""
import json
import time

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
extra = (
    "本集严格按《故事》创作技能重写：前3秒必须发生强事件或异常，不能只是站着念店名；"
    "30秒内说清主角本集要什么、失败会失去什么；每场必须有明确的价值转折；"
    "后段高潮必须是主角在压力下做出选择，而不是由配角把信息说完；"
    "关键信息用冲突、动作或物件揭示，不要靠静态对白丢设定；"
    "全剧4场、约45秒，结尾留一个更大、更私人的新问题。"
)
r = requests.post(
    f"{BASE}/projects/{pid}/script",
    json={"episode_number": 1, "extra_prompt": extra},
    timeout=30,
)
print("start", r.status_code, r.text[:400], flush=True)
r.raise_for_status()
jid = r.json()["id"]
t0 = time.time()
while time.time() - t0 < 2400:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    print(j["status"], round(j.get("progress", 0), 2), str(j.get("message", ""))[:140], flush=True)
    if j["status"] in ("succeeded", "failed"):
        print("RESULT", json.dumps(j.get("result") or j.get("error"), ensure_ascii=False)[:2500], flush=True)
        break
    time.sleep(5)
