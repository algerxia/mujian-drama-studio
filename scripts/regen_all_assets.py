"""全量重生成角色（底模+服装）与场景（结构+画面）素材。"""
import json
import time
import requests
from pathlib import Path

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()


def poll(jid: str, label: str) -> dict:
    start = time.time()
    last = ""
    while time.time() - start < 3600:
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        msg = f"{j['status']} {round(j.get('progress', 0), 2)} {j.get('message', '')[:100]}"
        if msg != last:
            print(label, msg, flush=True)
            last = msg
        if j["status"] in ("succeeded", "failed"):
            print(label, "RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:800], "ERR", j.get("error"), flush=True)
            return j
        time.sleep(5)
    raise TimeoutError(label)


def main() -> None:
    r = requests.post(
        f"{BASE}/projects/{pid}/assets/generate",
        json={"force": True, "types": ["character", "location"]},
        timeout=30,
    )
    print("start", r.status_code, r.text[:200], flush=True)
    r.raise_for_status()
    poll(r.json()["id"], "assets")


if __name__ == "__main__":
    main()
