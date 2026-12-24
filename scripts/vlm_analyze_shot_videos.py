"""逐镜头用 VLM 对比分镜图、视频三帧与分镜描述，评估视频质量。"""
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
OUT = ROOT / "data/review/video_analysis/vlm_shots.json"


def data_url(p: Path) -> str:
    img = Image.open(p).convert("RGB")
    img.thumbnail((720, 720))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def media_path(url: str) -> Path:
    return ROOT / "data" / "media" / url.split("/media/", 1)[1]


def analyze(shot: dict, scene_no: int) -> dict:
    no = shot["no"]
    contents = [{"type": "text", "text": (
        f"这是竖屏短剧第 {no} 号镜头（场景 {scene_no}）。分镜描述：{shot['description']}。"
        f"目标镜头时长 {shot['duration']} 秒。台词：{shot['dialogue'] or '无'}。\n"
        "图1是生成该视频用的分镜图；图2-4是该镜头视频开头/中段/结尾的 3 个抽帧。"
        "请只看画面，用中文简洁分点回答：\n"
        "1) 图2-4里的人物/服装/场景与图1是否一致？三帧之间有无变脸、换装、道具消失/变形？\n"
        "2) 是否表现出分镜描述的关键动作和道具？缺了什么、哪里错了？\n"
        "3) 明显 AI 崩坏：手、五官、肢体、穿模、文字水印？\n"
        "4) 动态质量：像正常镜头还是“图片在动”？是否僵硬、瞬移、慢动作或镜头乱晃？\n"
        "5) 1-10 分，并一句话说明能否用于成片。"
    )}]
    img = media_path(shot["image_url"])
    frames = sorted((ROOT / "data/review/video_analysis" / f"shot_{no:02d}").glob("f_*.jpg"))
    for p in [img, *frames[:3]]:
        if p.exists():
            contents.append({"type": "image_url", "image_url": {"url": data_url(p)}})
    payload = {"model": VLM, "messages": [{"role": "user", "content": contents}], "max_tokens": 650}
    for attempt in range(3):
        try:
            r = requests.post(
                "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
                json=payload,
                timeout=180,
            )
            if r.status_code != 200:
                text = f"HTTP {r.status_code}: {r.text[:400]}"
            else:
                text = r.json()["choices"][0]["message"]["content"].strip()
                return {"no": no, "analysis": text}
        except Exception as exc:  # noqa: BLE001
            text = f"EXC: {exc}"
    return {"no": no, "analysis": text}


def main() -> None:
    import sys

    nums = {int(x) for x in sys.argv[1:]}
    shots = []
    for sc in ep["scenes"]:
        for s in sc["shots"]:
            if not nums or s["no"] in nums:
                shots.append((s, sc["no"]))
    results = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(analyze, s, scno) for s, scno in shots]
        for f in futures:
            res = f.result()
            results.append(res)
            print(f"=== shot {res['no']} ===", flush=True)
            print(res["analysis"], flush=True)
    results.sort(key=lambda x: x["no"])
    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
