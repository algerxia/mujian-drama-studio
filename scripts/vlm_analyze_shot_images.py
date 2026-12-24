"""逐镜头用 VLM 检查分镜图本身与分镜描述的匹配度。"""
import base64
import concurrent.futures
import io
import json
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
env = dict(
    l.split("=", 1)
    for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    if "=" in l and not l.startswith("#")
)
KEY = env.get("ARK_API_KEY", "").strip()
VLM = "doubao-seed-2-0-lite-260428"
ep = json.loads((ROOT / "data/review/episode1_analysis.json").read_text(encoding="utf-8"))
OUT = ROOT / "data/review/image_analysis/vlm_shots.json"
OUT.parent.mkdir(parents=True, exist_ok=True)


def data_url(p: Path) -> str:
    img = Image.open(p).convert("RGB")
    img.thumbnail((720, 720))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def media_path(url: str) -> Path:
    return ROOT / "data" / "media" / url.split("/media/", 1)[1]


def analyze(shot: dict) -> dict:
    no = shot["no"]
    content = [{
        "type": "text",
        "text": (
            f"这是竖屏短剧第 {no} 号镜头生成的分镜图。分镜描述：{shot['description']}。"
            "请只看画面，用中文简洁分点回答：\n"
            "1) 画面是否表现出描述里的关键人物/动作/道具？缺失或错误的地方具体是什么？\n"
            "2) 有没有明显 AI 崩坏（手、五官、肢体、穿模、文字乱码、水印、多余/缺失人物）？\n"
            "3) 作为一张 9:16 分镜图，构图/清晰度/年代感如何？\n"
            "4) 给 1-10 分，并一句话说明这张图本身能不能作为该镜头的起点。"
        ),
    }]
    content.append({"type": "image_url", "image_url": {"url": data_url(media_path(shot["image_url"]))}})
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
                return {"no": no, "analysis": r.json()["choices"][0]["message"]["content"].strip()}
            text = f"HTTP {r.status_code}: {r.text[:400]}"
        except Exception as exc:  # noqa: BLE001
            text = f"EXC: {exc}"
    return {"no": no, "analysis": text}


def main() -> None:
    import sys

    nums = {int(x) for x in sys.argv[1:]}
    shots = [s for sc in ep["scenes"] for s in sc["shots"] if not nums or s["no"] in nums]
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(analyze, s) for s in shots]
        for f in futures:
            res = f.result()
            results.append(res)
            print(f"=== shot {res['no']} ===", flush=True)
            print(res["analysis"], flush=True)
    results.sort(key=lambda x: x["no"])
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
