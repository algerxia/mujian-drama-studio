"""审核场景/道具素材库图片是否准确（场景是否像对应地点、道具是否对）。"""
import base64
import concurrent.futures
import io
import json
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8088/api"
env = dict(
    l.split("=", 1)
    for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    if "=" in l and not l.startswith("#")
)
KEY = env.get("ARK_API_KEY", "").strip()
VLM = "doubao-seed-2-0-lite-260428"
pid = (ROOT / "data/last_project_id.txt").read_text(encoding="utf-8").strip()
assets = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()["items"]


def data_url(p: Path) -> str:
    img = Image.open(p).convert("RGB")
    img.thumbnail((720, 720))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def analyze(a: dict) -> dict:
    kind = "场景" if a["type"] == "location" else "道具"
    content = [{
        "type": "text",
        "text": (
            f"这是短剧素材库中的{kind}设定图，名称「{a['name']}」，素材描述：{a.get('description','')}。"
            "请只看画面，用中文简洁回答：\n"
            "1) 这张图看起来是否就是这个名字所指的地点/物品？哪里不像或明显错了？\n"
            "2) 对场景：画面像室内还是室外？是否有时代感（1930年代民国）？四个视角是否像同一个空间？\n"
            "3) 对道具：道具的主要特征（形状/材质/书本/印章/照片等）是否符合名字？有无畸形或乱码文字？\n"
            "4) 给 1-10 分，并一句话说明能否作为该素材的参考图。"
        ),
    }]
    content.append({"type": "image_url", "image_url": {"url": data_url(ROOT / "data" / "media" / a["image_url"].split("/media/", 1)[1])}})
    payload = {"model": VLM, "messages": [{"role": "user", "content": content}], "max_tokens": 600}
    text = ""
    for _ in range(3):
        try:
            r = requests.post(
                "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
                json=payload,
                timeout=180,
            )
            if r.status_code == 200:
                return {"type": a["type"], "name": a["name"], "analysis": r.json()["choices"][0]["message"]["content"].strip()}
            text = f"HTTP {r.status_code}: {r.text[:400]}"
        except Exception as exc:  # noqa: BLE001
            text = f"EXC: {exc}"
    return {"type": a["type"], "name": a["name"], "analysis": text}


def main() -> None:
    import sys

    names = set(sys.argv[1:])
    todo = [a for a in assets if a["type"] in ("location", "prop") and (not names or a["name"] in names)]
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for res in pool.map(analyze, todo):
            results.append(res)
            print(f"=== {res['type']} {res['name']} ===", flush=True)
            print(res["analysis"], flush=True)
    out = ROOT / "data/review/image_analysis/vlm_assets.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
