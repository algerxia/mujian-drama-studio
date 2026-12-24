"""指南：用 Seedream 5.5 试生成一个角色素材 + 一个场景素材。"""
import json
import time
import requests
from pathlib import Path

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()


def poll(jid: str, label: str) -> dict:
    start = time.time()
    while time.time() - start < 1800:
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        if j["status"] in ("succeeded", "failed"):
            print(label, j["status"], "ERR", j.get("error"), flush=True)
            return j
        time.sleep(4)
    raise TimeoutError(label)


def main() -> None:
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for name in ("周掌柜", "同福客栈"):
        a = next(x for x in d["items"] if x["name"] == name)
        r = requests.post(f"{BASE}/assets/{a['id']}/generate?force=true", timeout=30)
        print("start", name, r.status_code, flush=True)
        r.raise_for_status()
        poll(r.json()["id"], name)
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for name in ("周掌柜", "同福客栈"):
        a = next(x for x in d["items"] if x["name"] == name)
        det = a.get("details") or {}
        print("===", name, a["status"])
        print(" sheet", a["image_url"])
        if a["type"] == "character":
            print(" outfit", (det.get("outfit") or {}).get("sheet"), "| ref", (det.get("outfit") or {}).get("ref"))
            print(" face_ref", det.get("face_ref"))
        else:
            st = det.get("structure") or {}
            print(" structure top", st.get("top"), "| three", st.get("three_view"), "| panel", st.get("panel"))
            print(" scene", json.dumps(det.get("scene") or {}, ensure_ascii=False)[:500])


if __name__ == "__main__":
    main()
