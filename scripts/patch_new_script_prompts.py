"""修补新剧本中与素材库服装/道具冲突的少量镜头提示词。"""
import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]}

updates = {}
s1 = shots[1]
updates[1] = {"image_prompt": s1["image_prompt"].replace("in one gloved hand", "in one hand")}

s3 = shots[3]
desc3 = s3["description"].replace("厚黑大衣", "深色厚棉长袍")
ip3 = s3["image_prompt"].replace("thick black overcoat", "dark thick padded cotton long gown")
updates[3] = {"description": desc3, "image_prompt": ip3}

s6 = shots[6]
desc6 = s6["description"].replace("握紧帕子回应", "手指微微收紧")
ip6 = s6["image_prompt"].replace("gripping a white handkerchief tightly", "fingers tense near the bowl")
updates[6] = {"description": desc6, "image_prompt": ip6}

s7 = shots[7]
ip7 = s7["image_prompt"].replace("on her lap", "on the wooden table").replace("elderly innkeeper Zhou", "innkeeper Zhou")
updates[7] = {"image_prompt": ip7}

for no, body in updates.items():
    r = requests.patch(f"{BASE}/shots/{shots[no]['id']}", json=body, timeout=30)
    print(no, r.status_code, r.text[:120])
