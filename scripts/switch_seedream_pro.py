"""切到 Seedream 5.0 pro 并先生成一个角色做验证。"""
import json
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
MODEL = "doubao-seedream-5-0-pro-260628"

r = requests.put(f"{BASE}/settings", json={"values": {"seedream_model": MODEL, "image_provider": "ark"}}, timeout=30)
print("set model", r.status_code, r.json()["runtime"].get("seedream_model"), flush=True)
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
a = next(x for x in d["items"] if x["name"] == "周掌柜")
r = requests.post(f"{BASE}/assets/{a['id']}/generate?force=true", timeout=30)
print("start", r.status_code, r.text[:200], flush=True)
r.raise_for_status()
jid = r.json()["id"]
t = time.time()
while time.time() - t < 1800:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    print(j["status"], round(j.get("progress", 0), 2), j.get("message", "")[:100], flush=True)
    if j["status"] in ("succeeded", "failed"):
        print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:500], "ERR", j.get("error"), flush=True)
        break
    time.sleep(6)
d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
a2 = next(x for x in d["items"] if x["name"] == "周掌柜")
print("asset", a2["status"], a2["image_url"], a2.get("details", {}).get("face_ref"), flush=True)
