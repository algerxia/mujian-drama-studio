"""审核角色素材卡（底模+服装）质量。"""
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
assets = [a for a in requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()["items"] if a["type"] == "character"]


def data_url(p: Path) -> str:
    img = Image.open(p).convert("RGB")
    img.thumbnail((720, 720))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def analyze(a: dict) -> dict:
    details = a.get("details") or {}
    outfit = details.get("outfit") or {}
    paths = [ROOT / "data" / "media" / a["image_url"].split("/media/", 1)[1]]
    if outfit.get("sheet"):
        paths.append(ROOT / "data" / "media" / outfit["sheet"].split("/media/", 1)[1])
    content = [{
        "type": "text",
        "text": (
            f"这是短剧角色「{a['name']}」的设定卡。图1是角色底模卡（左侧脸部特写+右侧三视图），图2是统一服装卡。"
            "请中文简洁回答：1) 三视图/两卡是否为同一人；2) 是否冬季服装；3) 有无手、五官、肢体崩坏或文字乱码/水印；"
            "4) 1-10分，能否作为该角色全剧参考。"
        ),
    }]
    for p in paths:
        if p.exists():
            content.append({"type": "image_url", "image_url": {"url": data_url(p)}})
    payload = {"model": VLM, "messages": [{"role": "user", "content": content}], "max_tokens": 500}
    for _ in range(3):
        try:
            r = requests.post(
                "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
                json=payload,
                timeout=180,
            )
            if r.status_code == 200:
                return {"name": a["name"], "analysis": r.json()["choices"][0]["message"]["content"].strip()}
            text = f"HTTP {r.status_code}: {r.text[:400]}"
        except Exception as exc:  # noqa: BLE001
            text = f"EXC: {exc}"
    return {"name": a["name"], "analysis": text}


def main() -> None:
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        for res in pool.map(analyze, assets):
            results.append(res)
            print(f"=== {res['name']} ===", flush=True)
            print(res["analysis"], flush=True)
    out = ROOT / "data/review/image_analysis/vlm_characters.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
