import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
job_id = (ROOT / "data" / "last_assets_job.txt").read_text(encoding="utf-8-sig").strip() if (ROOT / "data" / "last_assets_job.txt").exists() else ""
if job_id:
    j = requests.get(f"http://127.0.0.1:8088/api/jobs/{job_id}", timeout=20).json()
    print("JOB", j["status"], j["progress"], j["message"], j.get("error", "")[:200])
d = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}/assets", timeout=30).json()
print("STATS", d["stats"])
for a in d["items"]:
    print(a["type"], a["name"], a["status"], a["image_url"].split("/")[-1] if a["image_url"] else "")
q = requests.get("http://127.0.0.1:8188/queue", timeout=10).json()
print("COMFY running", len(q.get("queue_running", [])), "pending", len(q.get("queue_pending", [])))
