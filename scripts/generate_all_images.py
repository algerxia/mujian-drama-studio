"""批量生成全部 14 个镜头分镜图（RealVisXL + 英文提示词 + IP-Adapter 角色参考）。"""
import json
import sys
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    force = "--force" in sys.argv
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shots = [s for sc in ep["scenes"] for s in sc["shots"]]
    for s in shots:
        if s.get("image_url") and not force:
            print("skip shot", s["no"], "existing", s["image_url"], flush=True)
            continue
        r = requests.post(f"{BASE}/shots/{s['id']}/image", timeout=30)
        if r.status_code != 200:
            print("shot", s["no"], "start failed", r.status_code, r.text[:200], flush=True)
            continue
        jid = r.json()["id"]
        print("shot", s["no"], "job", jid, flush=True)
        for _ in range(240):
            j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
            if j["status"] in ("succeeded", "failed"):
                print("  ", j["status"], j.get("error") or j.get("result", {}).get("image_url", ""), flush=True)
                break
            time.sleep(4)
        else:
            print("  timeout waiting", jid, flush=True)
    # 重新拉取项目并输出每张图
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    for sc in ep["scenes"]:
        for s in sc["shots"]:
            print("FINAL shot", s["no"], s["status"], s["image_url"])


if __name__ == "__main__":
    main()
