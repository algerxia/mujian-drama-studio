import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
d = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}/assets", timeout=30).json()
for a in d["items"]:
    if a["status"] == "ready" or a["name"] in ("铁盒子", "顾氏济生堂", "沈知微"):
        print("===", a["type"], a["name"], a["status"])
        print("desc:", a["description"])
        print("prompt:", a["prompt"])
        print("details:", {k: (v if k != "views" else len(v)) for k, v in (a["details"] or {}).items()})
