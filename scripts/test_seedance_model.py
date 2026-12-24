"""用指定 Seedance 模型/分辨率生成镜头 2 的视频（对比质量）。"""
import asyncio
import json
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from app import seedance  # noqa: E402

model = sys.argv[1] if len(sys.argv) > 1 else "doubao-seedance-2-5-flash-261115"
res = sys.argv[2] if len(sys.argv) > 2 else "720p"
dur = int(sys.argv[3]) if len(sys.argv) > 3 else 4
tag = sys.argv[4] if len(sys.argv) > 4 else "2_5_flash_720p"

pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
shot = [s for sc in p["episodes"][0]["scenes"] for s in sc["shots"] if s["no"] == 2][0]
img_path = ROOT / "data" / "media" / shot["image_url"].split("/media/", 1)[1]
prompt = (
    "沈知微侧脸凝视皮箱拉链。保持首帧中的人物长相、服装、场景和光线一致；人物动作自然，镜头稳定；写实电影画面，无字幕、无水印。"
    "风格：民国时期电影感写实短剧，真实电影摄影，自然光，35mm胶片质感，禁止插画与动漫风格。"
)


async def main() -> None:
    rt = {"seedance_model": model, "seedance_resolution": res}
    try:
        data, meta = await seedance.generate_video(
            rt, image_path=img_path, prompt=prompt, duration=dur, generate_audio=False
        )
        out = ROOT / "data" / "review" / f"seedance_{tag}.mp4"
        out.write_bytes(data)
        print("OK", model, res, out, len(data), json.dumps(meta, ensure_ascii=False))
    except Exception as exc:  # noqa: BLE001
        print("FAIL", model, res, str(exc))


asyncio.run(main())
