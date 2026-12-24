import sys
import time
import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
no = int(sys.argv[1])
p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
ep = p["episodes"][0]
s = next(x for sc in ep["scenes"] for x in sc["shots"] if x["no"] == no)
r = requests.post(f"http://127.0.0.1:8088/api/shots/{s['id']}/image", timeout=30)
print(r.status_code, r.text[:200], flush=True)
jid = r.json()["id"]
start = time.time()
while time.time() - start < 900:
    j = requests.get(f"http://127.0.0.1:8088/api/jobs/{jid}", timeout=20).json()
    if j["status"] in ("succeeded", "failed"):
        print(j["status"], j.get("error") or "", flush=True)
        break
    time.sleep(3)
