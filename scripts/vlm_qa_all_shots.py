"""批量用 VLM 检查所有分镜图的明显缺陷。"""
import base64
import io
import json
from pathlib import Path

import requests
from PIL import Image

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
env = dict(
    l.split("=", 1)
    for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    if "=" in l and not l.startswith("#")
)
KEY = env.get("ARK_API_KEY", "").strip()
VLM = "doubao-seed-2-0-lite-260428"


def data_url(p: Path) -> str:
    img = Image.open(p).convert("RGB")
    img.thumbnail((900, 900))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def ask(desc: str, p: Path) -> str:
    content = [
        {"type": "text", "text": (
            "这是竖屏短剧分镜。分镜描述：" + desc +
            "。请只回答四行：A 是否与描述的关键人物/动作/道具相符（不符处一两句）；"
            "B 有无手/肢体/五官畸形（有就指出）；C 有无文字水印；D 整体画面是否可用。简短。"
        )},
        {"type": "image_url", "image_url": {"url": data_url(p)}},
    ]
    r = requests.post(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
        json={"model": VLM, "messages": [{"role": "user", "content": content}], "max_tokens": 300},
        timeout=180,
    )
    if r.status_code != 200:
        return f"HTTP {r.status_code}: {r.text[:300]}"
    return r.json()["choices"][0]["message"]["content"].strip().replace("\n", " | ")


pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]}
import sys

nums = [int(x) for x in sys.argv[1:]] or [1, 2, 3, 5, 6, 8, 9, 10, 11, 13, 14]
for no in nums:
    s = shots[no]
    img = ROOT / "data" / "media" / s["image_url"].split("/media/", 1)[1]
    print(f"=== shot {no} ===", flush=True)
    print("desc:", s["description"], flush=True)
    print(ask(s["description"], img), flush=True)
