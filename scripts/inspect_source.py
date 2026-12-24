import requests

pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
print("project", p["title"], "novel", p["novel_id"], "episode_duration", p["episode_duration"], "episodes_planned", p["episodes_planned"])
n = requests.get(f"http://127.0.0.1:8088/api/novels/{p['novel_id']}", timeout=30).json()
print("novel", n.get("title"), "author", n.get("author"), "char_count", n.get("char_count"), "chapter_count", n.get("chapter_count"), "status", n.get("status"))
for c in n.get("chapters", [])[:20]:
    print(" CHAPTER", c.get("index"), c.get("title"), c.get("char_count"))
for ep in p["episodes"]:
    sc = ep["scenes"]
    shots = [s for x in sc for s in x["shots"]]
    print("episode", ep["number"], ep["title"], "scenes", len(sc), "shots", len(shots), "duration", sum(s["duration"] for s in shots), "dialogue", sum(len(x["dialogue"]) for x in sc))
