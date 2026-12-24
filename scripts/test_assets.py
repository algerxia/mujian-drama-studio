"""清理重复素材并生成测试素材：沈知微（角色）+ 铁盒子（道具）"""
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
        print(label, j["status"], round(j["progress"], 2), j["message"][:120], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print(label, "RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:600], "ERR", j.get("error"), flush=True)
            return j
        time.sleep(4)
    raise TimeoutError(label)


def main() -> None:
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for a in d["items"]:
        if a["name"] in ("临安城", "后巷的旧仓库"):
            r = requests.delete(f"{BASE}/assets/{a['id']}", timeout=30)
            print("deleted duplicate", a["name"], r.status_code)
    r = requests.post(f"{BASE}/projects/{pid}/assets/sync", timeout=60)
    print("sync", r.status_code)
    d = r.json()
    print("stats", d.get("stats"))
    print("chars", [x["name"] for x in d["grouped"].get("character", [])])
    print("locs", [x["name"] for x in d["grouped"].get("location", [])])
    print("props", [x["name"] for x in d["grouped"].get("prop", [])])

    names = [x for x in ("沈知微", "铁盒子") if True]
    for name in names:
        asset = next((a for a in d["items"] if a["name"] == name), None)
        if asset is None:
            print("asset missing", name)
            continue
        r = requests.post(f"{BASE}/assets/{asset['id']}/generate?force=true", timeout=30)
        print("generate", name, r.status_code, r.text[:200])
        r.raise_for_status()
        poll(r.json()["id"], name)
    d = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()
    for a in d["items"]:
        print("ASSET", a["type"], a["name"], a["status"], a.get("image_url"))


if __name__ == "__main__":
    main()
