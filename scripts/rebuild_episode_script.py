"""修复版第 1 集：更新设置/风格 → 重新生成 45 秒、5 场戏、10-15 镜头剧本。"""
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
        print(label, j["status"], round(j["progress"], 2), j["message"][:140], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print(label, "RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:800], "ERR", j.get("error"), flush=True)
            return j
        time.sleep(5)
    raise TimeoutError(label)


def main() -> None:
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    style = "民国时期电影感写实短剧，真实电影摄影，自然光，35mm胶片质感，禁止插画与动漫风格"
    r = requests.put(
        BASE + "/settings",
        json={"values": {"image_ckpt": "RealVisXL_V4.0.safetensors", "llm_model": "qwen3:4b", "default_style": style, "video_size": "medium", "video_steps": 20, "video_cfg": 5.0}},
        timeout=30,
    )
    print("settings", r.status_code, {k: r.json().get("runtime", {}).get(k) for k in ("image_ckpt", "llm_model", "video_size")})
    r = requests.patch(BASE + f"/projects/{pid}", json={"style": style}, timeout=30)
    print("project patch", r.status_code)

    extra = (
        "本集严格为45秒、正好5场戏，每场拆成2-3个镜头，全片共10-15个镜头。"
        "剧情严格遵循原著：1) 民国二十三年雪夜，沈知微回到临安，在顾氏济生堂旧址前与顾砚舟重逢；"
        "原文对话是沈知微说『顾少爷，我回来不是叙旧的』和『万堂药铺的案子，我要重新查』，两句都必须属于沈知微，绝不能写给顾砚舟；"
        "2) 同福客栈，周掌柜取出沈万堂留下的铁盒（残方、祈字铜印、老照片），沈知微发现祈安堂与顾言川；"
        "3) 济生堂，沈知微试探钱有德，顾砚舟给她旧仓库钥匙；"
        "4) 旧仓库，沈知微找到蓝布账册和顾砚舟留下的警告字条；"
        "5) 深夜祈安堂失火，沈知微被诬陷带到警局，顾砚舟带证据来解围，结尾留悬念。"
        "对白每句不超过25字、口语化；说话人必须严格对应原著；不要剧透第4章最终结局。"
    )
    j = requests.post(
        f"{BASE}/projects/{pid}/script",
        json={"episode_number": 1, "extra_prompt": extra},
        timeout=30,
    ).json()
    poll(j["id"], "script")

    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    scenes = ep["scenes"]
    shots = [s for sc in scenes for s in sc["shots"]]
    print("EP", ep["number"], ep["title"], "scenes", len(scenes), "shots", len(shots), "total", round(sum(float(s["duration"]) for s in shots), 1))
    for sc in scenes:
        print(" SCENE", sc["no"], sc["title"], "|", sc["location"], "| action:", sc["action"][:60])
        for d in sc["dialogue"]:
            print("   DIALOGUE", d["character"], ":", d["text"])
        for s in sc["shots"]:
            print("   SHOT", s["no"], s["size"], s["duration"], "|", s["description"][:60], "| dialogue:", s["dialogue"][:60], "| img_en:", s["image_prompt"][:80].replace("\n", " "))


if __name__ == "__main__":
    main()
