"""完整版第 1 集：完整抽取世界观 → 重新生成 45 秒剧本分镜。"""
import json
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]


def poll(jid: str, label: str, timeout: int = 3600) -> dict:
    start = time.time()
    while time.time() - start < timeout:
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        print(label, j["status"], round(j["progress"], 2), j["message"][:120], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print(label, "RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:800], "ERR", j.get("error"), flush=True)
            return j
        time.sleep(5)
    raise TimeoutError(label)


def main() -> None:
    nid = (ROOT / "data" / "last_novel_id.txt").read_text(encoding="utf-8").strip()
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()

    # 视频档位：medium（576x1024），16GB 显存下比 full 明显提速
    r = requests.put(BASE + "/settings", json={"values": {"video_size": "medium", "video_steps": 20, "video_cfg": 5.0}}, timeout=30)
    r.raise_for_status()
    print("settings ok, video_size =", r.json()["runtime"].get("video_size"))

    j = requests.post(f"{BASE}/novels/{nid}/ingest", json={"quick": False}, timeout=30).json()
    poll(j["id"], "ingest")
    n = requests.get(f"{BASE}/novels/{nid}", timeout=20).json()
    print("NOVEL", n["status"], "chapters", n["chapter_count"], "entities", n["entity_count"], "events", n["event_count"])

    extra = (
        "本集为45秒第1集，共5场戏，每场约9秒，每场必须拆成2-3个镜头，全片共10-15个镜头。"
        "剧情：1) 民国雪夜，沈知微回到临安城，在顾氏济生堂旧址前与顾砚舟重逢，表明要重查父亲旧案；"
        "2) 同福客栈，周掌柜取出父亲留下的铁盒（残方、祈字铜印、老照片），沈知微发现祈安堂与顾言川；"
        "3) 沈知微到济生堂试探钱有德、逼问顾砚舟，顾砚舟给她旧仓库钥匙；"
        "4) 旧仓库找到蓝布账册，发现祈安堂铜印与顾砚舟留下的警告字条；"
        "5) 深夜祈安堂失火，沈知微被诬陷带到警局，顾砚舟带证据解围，结尾留下悬念。"
        "对白简短口语化，每句不超过25字；画面风格统一为电影感写实民国短剧；不要剧透第4章结局。"
    )
    j = requests.post(f"{BASE}/projects/{pid}/script", json={"episode_number": 1, "extra_prompt": extra}, timeout=30).json()
    poll(j["id"], "script")

    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shots = [s for sc in ep["scenes"] for s in sc["shots"]]
    print("EP", ep["number"], ep["title"], "scenes", len(ep["scenes"]), "shots", len(shots), "total_duration", round(sum(float(s["duration"] or 0) for s in shots), 1))
    for sc in ep["scenes"]:
        print(" SCENE", sc["no"], sc["title"], sc["location"], "shots", len(sc["shots"]), "dialogue", len(sc["dialogue"]))
        for s in sc["shots"]:
            print("   SHOT", s["no"], s["size"], s["movement"], s["duration"], s["description"][:60])


if __name__ == "__main__":
    main()
