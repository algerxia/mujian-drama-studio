"""修补个别镜头描述/视频提示，并只重做镜头 3 的图像，供单镜头返修使用。"""
import time

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]}

# 镜头 3：描述里不再出现车外的沈知微，避免把她的参考图送进“车内顾砚舟”镜头
s3 = shots[3]
desc3 = s3["description"].replace("似笑非笑看向车外的沈知微", "似笑非笑看向车外")
vp3 = "固定镜头，车窗缓缓摇下，顾砚舟冷眼看向车外，保持克制"
r = requests.patch(f"{BASE}/shots/{s3['id']}", json={"description": desc3, "video_prompt": vp3}, timeout=30)
print("shot3 patch", r.status_code)

# 镜头 2：要求汽车停稳
s2 = shots[2]
vp2 = "镜头缓拉，黑色汽车在街对面停稳不动，车灯照亮飘雪，人物侧影保持不动"
r = requests.patch(f"{BASE}/shots/{s2['id']}", json={"video_prompt": vp2}, timeout=30)
print("shot2 patch", r.status_code)

# 镜头 8：明确收拢手指攥紧铜印、眼神变冷，周掌柜低声说话
s8 = shots[8]
vp8 = "沈知微收拢手指攥紧铜印，眼神骤冷，周掌柜在身后低声开口，镜头固定"
r = requests.patch(f"{BASE}/shots/{s8['id']}", json={"video_prompt": vp8}, timeout=30)
print("shot8 patch", r.status_code)

# 只重做镜头 3 的图（其他图保持）
r = requests.post(f"{BASE}/shots/{s3['id']}/image", timeout=30)
jid = r.json()["id"]
t0 = time.time()
while time.time() - t0 < 900:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    if j["status"] in ("succeeded", "failed"):
        print("shot3 image", j["status"], j.get("error"))
        break
    time.sleep(5)
