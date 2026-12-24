"""用方舟视觉理解模型检查生成的视频帧：人物是否一致、动作是否自然、有无明显崩坏。"""
import base64
import io
import json
import requests
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
env = dict(
    l.split("=", 1)
    for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    if "=" in l and not l.startswith("#")
)
KEY = env.get("ARK_API_KEY", "").strip()
import sys

frames_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else (ROOT / "data" / "review" / "video_frames")
frames = sorted(frames_dir.glob("f_*.jpg"))
content = [{
    "type": "text",
    "text": "这是一段 4 秒竖屏短剧视频的第1帧、第2帧（约2秒）、第3帧（约4秒）。"
            "请用中文检查：1) 三帧里是不是同一个人（脸、发型、服装）；2) 动作和场景是否连贯自然；"
            "3) 有没有明显崩坏（多手、变形、穿模、文字水印、人物变样）；4) 画面质量如何。"
            "简洁分点回答，不要客套。",
}]
for f in frames:
    img = Image.open(f).convert("RGB")
    img.thumbnail((520, 520))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    b64 = base64.b64encode(buf.getvalue()).decode()
    content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}})

payload = {
    "model": "doubao-seed-2-0-lite-260428",
    "messages": [{"role": "user", "content": content}],
    "max_tokens": 600,
}
r = requests.post(
    "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
    json=payload,
    timeout=180,
)
print("HTTP", r.status_code)
data = r.json()
if r.status_code != 200:
    print(json.dumps(data, ensure_ascii=False)[:1000])
else:
    print(data["choices"][0]["message"]["content"])
