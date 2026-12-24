import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
ep = p["episodes"][0]
print("EPISODE", ep["title"], "hook=", ep["hook"], "cliff=", ep["cliffhanger"], "duration", ep["duration_sec"])
for sc in ep["scenes"]:
    print(f"\n=== SCENE {sc['no']} {sc['title']} | {sc['interior']} {sc['location']} {sc['time_of_day']}")
    print("ACTION:", sc["action"])
    print("DIALOGUE:", [(d["character"], d["text"]) for d in sc["dialogue"]])
    for s in sc["shots"]:
        print(f"  SHOT {s['no']} {s['duration']}s {s['size']}/{s['angle']}/{s['movement']} | {s['description']} | DLG {s['dialogue']} | SFX {s['sfx']}")
