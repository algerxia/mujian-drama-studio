"""用 Seedream 5.0 flash + 场景/道具提示词强约束，重生成素材库中需要修复的素材。"""
import concurrent.futures
import time
from datetime import datetime
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
# 保留已经很好的角色卡和已经重做过的顾氏济生堂、同福客栈；重做其余场景、全部道具和待生成角色
KEEP_LOCATIONS = {"顾氏济生堂", "同福客栈"}
TARGET_CHARACTERS = {"顾言川"}


def run_asset(a: dict) -> tuple[str, str, str]:
    t0 = time.time()
    try:
        r = requests.post(f"{BASE}/assets/{a['id']}/generate?force=true", timeout=30)
        r.raise_for_status()
        jid = r.json()["id"]
        while time.time() - t0 < 3600:
            j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
            if j["status"] in ("succeeded", "failed"):
                print(
                    f"[{datetime.now():%H:%M:%S}] {a['type']} {a['name']} {j['status']} in {int(time.time()-t0)}s "
                    f"err={str(j.get('error') or '')[:160]}",
                    flush=True,
                )
                return a["name"], j["status"], jid
            time.sleep(8)
        return a["name"], "timeout", jid
    except Exception as exc:  # noqa: BLE001
        print(f"[{datetime.now():%H:%M:%S}] {a['name']} EXC {exc}", flush=True)
        return a["name"], "exc", str(exc)


def main() -> None:
    assets = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()["items"]
    todo = []
    for a in assets:
        if a["type"] == "location" and a["name"] not in KEEP_LOCATIONS:
            todo.append(a)
        elif a["type"] == "prop":
            todo.append(a)
        elif a["type"] == "character" and a["name"] in TARGET_CHARACTERS:
            todo.append(a)
    print("todo", len(todo), [(a["type"], a["name"]) for a in todo], flush=True)
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for res in pool.map(run_asset, todo):
            results.append(res)
    print("done", results, flush=True)
    assets = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()["items"]
    print("stats", requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()["stats"], flush=True)
    for a in assets:
        if a["status"] != "ready":
            print("NOT READY", a["type"], a["name"], a["status"], flush=True)


if __name__ == "__main__":
    main()
