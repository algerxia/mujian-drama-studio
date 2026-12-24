"""对技能重写后的第 1 集执行技能审查，保存报告。"""
import json

import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
r = requests.post(f"{BASE}/projects/{pid}/episodes/1/review", timeout=300)
print("status", r.status_code)
if r.ok:
    data = r.json()
    open("data/review/skills_review_v2.json", "w", encoding="utf-8").write(json.dumps(data, ensure_ascii=False, indent=2))
    rev = data.get("review", {})
    print("score", rev.get("overall_score"), "pass", rev.get("pass"))
    print("priority", rev.get("priority_fix"))
    print("issues", len(rev.get("issues") or []))
    for it in (rev.get("issues") or [])[:8]:
        print("-", it.get("severity"), it.get("skill"), "|", it.get("problem"), "||", it.get("fix"))
else:
    print(r.text[:2000])
