"""并行重生成全部 14 个分镜图（Seedream 5.0 pro）。"""
import concurrent.futures
import time
from datetime import datetime
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()


def run_shot(item: dict) -> tuple[int, str, str]:
    no = item["no"]
    t0 = time.time()
    try:
        r = requests.post(f"{BASE}/shots/{item['id']}/image", timeout=30)
        r.raise_for_status()
        jid = r.json()["id"]
        while time.time() - t0 < 1800:
            j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
            if j["status"] in ("succeeded", "failed"):
                print(f"[{datetime.now():%H:%M:%S}] shot {no} {j['status']} in {int(time.time()-t0)}s err={str(j.get('error') or '')[:160]}", flush=True)
                return no, j["status"], jid
            time.sleep(6)
        return no, "timeout", jid
    except Exception as exc:  # noqa: BLE001
        print(f"[{datetime.now():%H:%M:%S}] shot {no} EXC {exc}", flush=True)
        return no, "exc", str(exc)


def main() -> None:
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    shots = [s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]]
    print("shots", len(shots), flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(run_shot, shots))
    print("done", results, flush=True)


if __name__ == "__main__":
    main()
