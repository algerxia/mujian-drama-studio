"""重测角色/道具/场景设定卡生成（改进：角色侧背不用脸参考、道具场景多视角用首图参考）。"""
import json
import time
import requests
from pathlib import Path

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def poll(jid: str, label: str, timeout: int = 1800) -> dict:
    start = time.time()
    while time.time() - start < timeout:
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        if j["status"] in ("succeeded", "failed"):
            print(label, j["status"], json.dumps(j.get("result") or {}, ensure_ascii=False)[:500], "ERR", j.get("error"), flush=True)
            return j
        time.sleep(4)
    raise TimeoutError(label)


def main() -> None:
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for name in ("沈知微", "铁盒子", "顾氏济生堂"):
        asset = next((a for a in d["items"] if a["name"] == name), None)
        if asset is None:
            print("missing", name)
            continue
        r = requests.post(f"{BASE}/assets/{asset['id']}/generate?force=true", timeout=30)
        r.raise_for_status()
        print("generating", name, asset["type"], flush=True)
        poll(r.json()["id"], name)
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for a in d["items"]:
        if a["name"] in ("沈知微", "铁盒子", "顾氏济生堂"):
            print("RESULT", a["type"], a["name"], a["status"], a["image_url"])


if __name__ == "__main__":
    main()
