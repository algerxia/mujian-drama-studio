import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
ep = p["episodes"][0]
shots = [s for sc in ep["scenes"] for s in sc["shots"]]
print("total before", sum(s["duration"] for s in shots), [(s["no"], s["duration"]) for s in shots])
if sum(s["duration"] for s in shots) != 45:
    s4 = next(s for s in shots if s["no"] == 4)
    r = requests.patch(f"{BASE}/shots/{s4['id']}", json={"duration": 5}, timeout=30)
    print("patch shot4", r.status_code)
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
ep = p["episodes"][0]
shots = [s for sc in ep["scenes"] for s in sc["shots"]]
print("total after", sum(s["duration"] for s in shots), [(s["no"], s["duration"]) for s in shots])
print("scene 4 interior", [sc["interior"] for sc in ep["scenes"] if sc["no"] == 4])
