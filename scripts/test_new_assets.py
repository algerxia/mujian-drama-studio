"""试生成一个角色（底模+服装）和一个场景（结构+画面），验证新链路。"""
import json
import time
import requests
from pathlib import Path

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()


def poll(jid: str, label: str) -> dict:
    start = time.time()
    while time.time() - start < 2400:
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        if j["status"] in ("succeeded", "failed"):
            print(label, j["status"], "ERR", j.get("error"), "RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:600], flush=True)
            return j
        time.sleep(4)
    raise TimeoutError(label)


def main() -> None:
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for name in ("周掌柜", "同福客栈"):
        a = next(x for x in d["items"] if x["name"] == name)
        r = requests.post(f"{BASE}/assets/{a['id']}/generate?force=true", timeout=30)
        print("start", name, r.status_code, r.text[:160], flush=True)
        r.raise_for_status()
        poll(r.json()["id"], name)
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for name in ("周掌柜", "同福客栈"):
        a = next(x for x in d["items"] if x["name"] == name)
        print("===", name, a["status"])
        print(json.dumps(a.get("details") or {}, ensure_ascii=False)[:1200])


if __name__ == "__main__":
    main()
