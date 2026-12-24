"""从小说原文回填人物样貌字段，然后同步素材库。"""
import json
import time
import requests
from pathlib import Path

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def poll(jid: str) -> None:
    start = time.time()
    while time.time() - start < 1800:
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        print(j["status"], round(j.get("progress", 0), 2), j.get("message", "")[:100], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:1500], "ERR", j.get("error"), flush=True)
            return
        time.sleep(4)


def main() -> None:
    nid = (ROOT / "data" / "last_novel_id.txt").read_text(encoding="utf-8").strip()
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    r = requests.post(f"{BASE}/novels/{nid}/appearance/backfill", timeout=30)
    print("start", r.status_code, r.text[:200], flush=True)
    r.raise_for_status()
    poll(r.json()["id"])
    r = requests.post(f"{BASE}/projects/{pid}/assets/sync", timeout=60)
    print("sync", r.status_code)
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for a in d["items"]:
        if a["type"] == "character":
            app = a.get("appearance") or {}
            novel = app.get("novel") or {}
            inf = app.get("inferred") or {}
            print("===", a["name"], "source", app.get("source"))
            print(" novel:", novel.get("summary"), "| evidence:", novel.get("evidence"))
            print(" inferred:", inf.get("summary", "")[:240])


if __name__ == "__main__":
    main()
