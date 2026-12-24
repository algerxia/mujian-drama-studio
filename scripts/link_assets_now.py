"""把当前项目已生成的素材图挂靠到 PostgreSQL 实体记录和 Neo4j 图数据库。"""
import json
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
r = requests.post(f"{BASE}/projects/{pid}/assets/link", timeout=120)
print("HTTP", r.status_code)
d = r.json()
print("link", json.dumps(d.get("link") or {}, ensure_ascii=False))
print("stats", json.dumps(d.get("stats") or {}, ensure_ascii=False))
