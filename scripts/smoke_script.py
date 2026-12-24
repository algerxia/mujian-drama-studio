"""端到端冒烟测试：为最近一本小说创建项目并生成第 1 集剧本。"""
import json
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    nid = (ROOT / "data" / "last_novel_id.txt").read_text(encoding="utf-8").strip()
    r = requests.post(
        BASE + "/projects",
        json={"novel_id": nid, "title": "长夜有灯·竖屏短剧", "format": "竖屏", "episodes_planned": 2, "episode_duration": 45},
        timeout=30,
    )
    r.raise_for_status()
    proj = r.json()
    pid = proj["id"]
    (ROOT / "data" / "last_project_id.txt").write_text(pid, encoding="utf-8")
    print("project", pid, proj["title"])
    j = requests.post(BASE + f"/projects/{pid}/script", json={"episode_number": 1, "extra_prompt": ""}, timeout=30).json()
    jid = j["id"]
    print("job", jid)
    for _ in range(400):
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        print(j["status"], round(j["progress"], 2), j["message"][:100], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:1000], "ERR", j.get("error"))
            break
        time.sleep(4)
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    eps = p.get("episodes", [])
    if not eps:
        print("NO EPISODE")
        return
    ep = eps[0]
    print("EPISODE", ep["number"], ep["title"], "scenes", len(ep["scenes"]), "shots", ep["shots_count"])
    print("SUMMARY", ep["summary"])
    for sc in ep["scenes"]:
        print(" SCENE", sc["no"], sc["title"], sc["location"], "dialogue", len(sc["dialogue"]), "shots", len(sc["shots"]))
        for sh in sc["shots"]:
            print("   SHOT", sh["no"], sh["size"], sh["duration"], sh["description"][:50], "| img:", bool(sh["image_prompt"]))
    if ep["scenes"] and ep["scenes"][0]["shots"]:
        (ROOT / "data" / "last_shot_id.txt").write_text(ep["scenes"][0]["shots"][0]["id"], encoding="utf-8")


if __name__ == "__main__":
    main()
