"""导出当前第 1 集剧本/分镜数据，供后续分析与 QA 脚本使用。"""
import json

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
ep = p["episodes"][0]
out = {
    "project": {k: p.get(k) for k in ("id", "title", "logline", "synopsis", "style", "format", "status", "episode_duration")},
    "episode": {k: ep.get(k) for k in ("id", "number", "title", "summary", "hook", "cliffhanger", "status", "duration_sec", "final_url")},
    "scenes": [],
}
for sc in ep["scenes"]:
    d = {k: sc.get(k) for k in ("id", "no", "title", "interior", "location", "time_of_day", "action", "notes")}
    d["dialogue"] = sc.get("dialogue")
    d["shots"] = []
    for s in sc["shots"]:
        d["shots"].append(
            {
                k: s.get(k)
                for k in (
                    "id", "no", "description", "image_prompt", "video_prompt", "duration", "dialogue",
                    "size", "angle", "movement", "sfx", "status", "audio_url", "video_url", "image_url",
                )
            }
        )
    out["scenes"].append(d)
open("data/review/episode1_analysis.json", "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, indent=2))
print("saved", len(out["scenes"]), "scenes", sum(len(sc["shots"]) for sc in out["scenes"]), "shots")
