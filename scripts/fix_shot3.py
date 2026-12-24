"""修正镜头 3 的车窗/女性参考误写，并重新出图。"""
import time

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
s = {sh["no"]: sh for sc in p["episodes"][0]["scenes"] for sh in sc["shots"]}[3]
new = s["image_prompt"].replace(
    "seated in car, looking toward the woman off-camera left,",
    "seated in car, looking out through the lowered window toward the street,",
)
print("changed", new != s["image_prompt"])
r = requests.patch(f"{BASE}/shots/{s['id']}", json={"image_prompt": new}, timeout=30)
print("patch", r.status_code)
r = requests.post(f"{BASE}/shots/{s['id']}/image", timeout=30)
jid = r.json()["id"]
t0 = time.time()
while time.time() - t0 < 900:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    if j["status"] in ("succeeded", "failed"):
        print(j["status"], j.get("error"))
        break
    time.sleep(5)
