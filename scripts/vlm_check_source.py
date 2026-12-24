"""把分镜原图和视频三帧一起给 VLM，检查人物/服装/场景是否与首帧一致。"""
import base64
import io
import json
import sys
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
frames_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "review" / "seedance25_3s_frames"


def data_url(p: Path) -> str:
    img = Image.open(p).convert("RGB")
    img.thumbnail((620, 620))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
shot = [s for sc in p["episodes"][0]["scenes"] for s in sc["shots"] if s["no"] == 2][0]
first = ROOT / "data" / "media" / shot["image_url"].split("/media/", 1)[1]
content = [
    {
        "type": "text",
        "text": "图1是分镜原图（视频首帧的来源），图2/3/4是生成视频的第1/2/3帧。请用中文检查："
        "1) 视频里的人是否和图1是同一个人（脸、发型、年龄）；2) 服装是否和原图一致（颜色、款式、配饰）；"
        "3) 场景和光线是否一致；4) 动作是否自然、有无崩坏；5) 分镜原图要求的是「侧脸、手轻抚皮箱拉链」，视频是否还原了这个内容？简洁分点回答。",
    },
    {"type": "image_url", "image_url": {"url": data_url(first)}},
]
for f in sorted(frames_dir.glob("f_*.jpg")):
    content.append({"type": "image_url", "image_url": {"url": data_url(f)}})
payload = {"model": "doubao-seed-2-0-lite-260428", "messages": [{"role": "user", "content": content}], "max_tokens": 600}
r = requests.post(
    "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
    json=payload,
    timeout=180,
)
print("HTTP", r.status_code)
data = r.json()
if r.status_code != 200:
    print(json.dumps(data, ensure_ascii=False)[:800])
else:
    print(data["choices"][0]["message"]["content"])
