import requests
from pathlib import Path
from datetime import datetime

ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
ep = p["episodes"][0]
for sc in ep["scenes"]:
    for s in sc["shots"]:
        if s["no"] in (4, 5, 6):
            u = s.get("image_url") or ""
            f = ROOT / "data" / "media" / u.split("/media/", 1)[1] if u else None
            print(s["no"], s["id"], u, f.stat().st_mtime if f and f.exists() else "missing", datetime.now())
