"""重新生成全部角色素材设定卡（修复性别/服装后）。"""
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
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for a in d["items"]:
        if a["type"] != "character":
            continue
        r = requests.post(f"{BASE}/assets/{a['id']}/generate?force=true", timeout=30)
        r.raise_for_status()
        print("regenerating character", a["name"], flush=True)
        poll(r.json()["id"], a["name"])


if __name__ == "__main__":
    main()
