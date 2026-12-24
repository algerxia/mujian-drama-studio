"""定位 Seedance 真人审核触发原因：用不同提示词/不同图片编码测试提交。"""
import asyncio
import io
import json
import sys
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from app import seedance  # noqa: E402

pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
shot = [s for sc in p["episodes"][0]["scenes"] for s in sc["shots"] if s["no"] == 2][0]
img_path = ROOT / "data" / "media" / shot["image_url"].split("/media/", 1)[1]

mode = sys.argv[1] if len(sys.argv) > 1 else "prodimg_probe"
probe_prompt = "冬夜，年轻女子站在客栈门前，轻轻转头望向远处，镜头缓慢推进，电影感写实摄影，无字幕无水印。"
prod_prompt = (
    "沈知微侧脸凝视皮箱拉链。保持首帧中的人物长相、服装、场景和光线一致；人物动作自然，镜头稳定；写实电影画面，无字幕、无水印。"
    "风格：民国时期电影感写实短剧，真实电影摄影，自然光，35mm胶片质感，禁止插画与动漫风格。"
)

if mode == "probeimg_probe":
    img = Image.open(img_path).convert("RGB")
    img.thumbnail((960, 960))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    tmp = ROOT / "data" / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    image_path = tmp / "seedance_probe_input.jpg"
    image_path.write_bytes(buf.getvalue())
    prompt = probe_prompt
elif mode == "prodimg_probe":
    image_path = img_path
    prompt = probe_prompt
elif mode == "prodimg_prod":
    image_path = img_path
    prompt = prod_prompt
elif mode == "probeimg_prod":
    img = Image.open(img_path).convert("RGB")
    img.thumbnail((960, 960))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    tmp = ROOT / "data" / "tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    image_path = tmp / "seedance_probe_input.jpg"
    image_path.write_bytes(buf.getvalue())
    prompt = prod_prompt
else:
    raise SystemExit("unknown mode")


async def main() -> None:
    try:
        data, meta = await seedance.generate_video(
            {"seedance_resolution": "480p"},
            image_path=image_path,
            prompt=prompt,
            duration=4,
            generate_audio=False,
        )
        out = ROOT / "data" / "review" / f"seedance_{mode}.mp4"
        out.write_bytes(data)
        print("OK", mode, out, len(data), json.dumps(meta, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print("FAIL", mode, str(exc))


asyncio.run(main())
