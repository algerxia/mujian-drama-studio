"""验证新链路：角色底模（无外衣）+ 单独服装；场景结构（俯视图+三视图）+ 场景画面。"""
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
            print(label, j["status"], "ERR", j.get("error"), flush=True)
            return j
        time.sleep(4)
    raise TimeoutError(label)


def main() -> None:
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    for sc in ep["scenes"]:
        print("SCENE", sc["no"], sc["location"], "interior=", sc.get("interior"))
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
        print("===", name, a["status"])
        det = a.get("details") or {}
        if name == "周掌柜":
            print(" base:", (det.get("base") or {}).get("sheet"))
            print(" outfit ref:", (det.get("outfit") or {}).get("ref"))
            print(" outfit sheet:", (det.get("outfit") or {}).get("sheet"))
            print(" base prompt:", (det.get("base") or {}).get("prompt", "")[:400])
        else:
            st = det.get("structure") or {}
            print(" structure top:", st.get("top"), "interior=", st.get("interior"))
            print(" structure three:", st.get("three_view"))
            print(" scene views:", (det.get("scene") or {}).get("views"))


if __name__ == "__main__":
    main()
