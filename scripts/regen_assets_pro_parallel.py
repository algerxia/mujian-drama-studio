"""用 Seedream 5.0 pro 并行重生成所有素材（跳过已完成的周掌柜）。"""
import concurrent.futures
import time
from datetime import datetime
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
SKIP = {"周掌柜"}


def run_asset(a: dict) -> tuple[str, str, str]:
    name = a["name"]
    t0 = time.time()
    try:
        r = requests.post(f"{BASE}/assets/{a['id']}/generate?force=true", timeout=30)
        r.raise_for_status()
        jid = r.json()["id"]
        while time.time() - t0 < 3600:
            j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
            if j["status"] in ("succeeded", "failed"):
                print(f"[{datetime.now():%H:%M:%S}] {name} {j['status']} in {int(time.time()-t0)}s err={str(j.get('error') or '')[:160]}", flush=True)
                return name, j["status"], jid
            time.sleep(8)
        return name, "timeout", jid
    except Exception as exc:  # noqa: BLE001
        print(f"[{datetime.now():%H:%M:%S}] {name} EXC {exc}", flush=True)
        return name, "exc", str(exc)


def main() -> None:
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    todo = [a for a in d["items"] if a["name"] not in SKIP]
    print("todo", len(todo), flush=True)
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for res in pool.map(run_asset, todo):
            results.append(res)
    print("done", results, flush=True)
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    print("stats", d["stats"], flush=True)
    for a in d["items"]:
        print(a["type"], a["name"], a["status"], flush=True)


if __name__ == "__main__":
    main()
