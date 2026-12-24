import requests

pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
s = [x for sc in p["episodes"][0]["scenes"] for x in sc["shots"] if x["no"] == 2][0]
print("shot2", s["id"], s["status"], s["duration"], s["video_url"])
r = requests.get("http://127.0.0.1:8088" + s["video_url"], timeout=30)
print("video http", r.status_code, len(r.content))
rt = requests.get("http://127.0.0.1:8088/api/settings", timeout=20).json()["runtime"]
print("runtime", rt.get("video_provider"), rt.get("seedance_model"), rt.get("seedance_resolution"))
