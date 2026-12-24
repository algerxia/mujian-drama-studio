"""端到端冒烟测试：上传示例小说 → 等待世界观抽取 → 生成剧本。"""
import json
import sys
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"


def main() -> None:
    quick = "--full" not in sys.argv
    sample = Path(__file__).resolve().parents[1] / "samples" / "长夜有灯.txt"
    with open(sample, "rb") as f:
        r = requests.post(
            BASE + "/novels/upload",
            files={"file": (sample.name, f, "text/plain")},
            data={"title": "长夜有灯", "author": "原创示例", "quick": "false" if not quick else "true"},
            timeout=60,
        )
    print("upload", r.status_code, r.text[:300])
    r.raise_for_status()
    d = r.json()
    nid = d["novel"]["id"]
    jid = d["job"]["id"]
    Path(__file__).resolve().parents[1].joinpath("data", "last_novel_id.txt").write_text(nid, encoding="utf-8")
    print("novel", nid, "job", jid)
    for _ in range(300):
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        print(j["status"], round(j["progress"], 2), j["message"][:100], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:800], "ERR", j.get("error"))
            break
        time.sleep(4)
    n = requests.get(f"{BASE}/novels/{nid}", timeout=20).json()
    print("NOVEL", n["status"], "entities", n["entity_count"], "events", n["event_count"], "chunks", n["chunk_count"], "err", n.get("error"))
    w = requests.get(f"{BASE}/novels/{nid}/world", timeout=20).json()
    print("GROUPED", {k: len(v) for k, v in w.get("grouped", {}).items()})
    print("CHARS", [(e["name"], e["description"][:40]) for e in w.get("grouped", {}).get("character", [])])
    print("EVENTS", [(e["title"], e["chapter_index"]) for e in w.get("events", [])][:10])
    g = requests.get(f"{BASE}/novels/{nid}/graph", timeout=20).json()
    print("GRAPH nodes", len(g.get("nodes", [])), "edges", len(g.get("edges", [])))
    s = requests.get(f"{BASE}/novels/{nid}/search", params={"q": "沈知微为什么回到临安城"}, timeout=60).json()
    print("SEARCH", len(s.get("results", [])), s.get("warning", ""), (s.get("results") or [{}])[0].get("chapter_title"))


if __name__ == "__main__":
    main()
