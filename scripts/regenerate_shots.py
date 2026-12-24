"""按素材库与连续性规则重新生成全部镜头分镜图。"""
import time
import requests
from pathlib import Path

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def poll(jid: str, label: str) -> None:
    start = time.time()
    while time.time() - start < 1200:
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        if j["status"] in ("succeeded", "failed"):
            print(label, j["status"], j.get("error") or "", flush=True)
            return
        time.sleep(4)
    print(label, "timeout", flush=True)


def main() -> None:
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shots = [s for sc in ep["scenes"] for s in sc["shots"]]
    for s in shots:
        r = requests.post(f"{BASE}/shots/{s['id']}/image", timeout=30)
        if r.status_code != 200:
            print("shot", s["no"], "start failed", r.status_code, flush=True)
            continue
        print("generating shot", s["no"], flush=True)
        poll(r.json()["id"], f"shot {s['no']}")


if __name__ == "__main__":
    main()
