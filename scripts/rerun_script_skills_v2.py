"""按技能审查意见再重写第 1 集：补因果、目标、对抗与结尾主动选择。"""
import json
import time

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
extra = (
    "本集严格按《故事》技能与上一轮技能审查意见重写："
    "1）前3秒发生强事件（踹门等），30秒内说清沈知微本集的具体目标（查清万堂旧案/父亲之死，并找回账本）、失败代价和对手；"
    "2）第1场顾砚舟必须给出沈知微去同福客栈找周掌柜的线索或原因，让第2场由第1场直接触发，不能凭空转场；"
    "3）第4场顾砚舟不能毫无铺垫地等在客栈门外：要么前两场铺垫他在暗中盯着周掌柜，要么第4场安排他看见铜印后才追来；"
    "4）周掌柜交出铁盒前必须有疑虑、试探或风险，不能无条件交付；"
    "5）结尾高潮必须是沈知微在压力下做主动选择（拿钥匙/保铜印/继续追查），顾砚舟不能只是递钥匙和说明；"
    "6）每场1-2句对白，全剧6-8句；关键信息用冲突、动作、物件揭示；集尾留一个更大、更私人的新问题。"
)
r = requests.post(
    f"{BASE}/projects/{pid}/script",
    json={"episode_number": 1, "extra_prompt": extra},
    timeout=30,
)
print("start", r.status_code, r.text[:300], flush=True)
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
