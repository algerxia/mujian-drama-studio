"""探测火山方舟 Seedance 视频生成接口：提交一个 3 秒测试任务并轮询。"""
import base64
import io
import json
import os
import sys
import time
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://ark.cn-beijing.volces.com/api/v3"
env = dict(
    l.split("=", 1)
    for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    if "=" in l and not l.startswith("#")
)
KEY = env.get("ARK_API_KEY", "").strip()

model = sys.argv[1] if len(sys.argv) > 1 else "doubao-seedance-2-0-mini-260615"
image_file = sys.argv[2] if len(sys.argv) > 2 else None
duration = sys.argv[3] if len(sys.argv) > 3 else "3"
resolution = sys.argv[4] if len(sys.argv) > 4 else "480p"
top_level = (sys.argv[5].lower() == "top") if len(sys.argv) > 5 else False

if image_file in (None, "", "-"):
    # 用当前项目的第 2 个镜头分镜图
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    p = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}", timeout=30).json()
    shot = [s for sc in p["episodes"][0]["scenes"] for s in sc["shots"] if s["no"] == 2][0]
    image_file = str(ROOT / "data" / "media" / shot["image_url"].split("/media/", 1)[1])

img = Image.open(image_file).convert("RGB")
img.thumbnail((960, 960))
buf = io.BytesIO()
img.save(buf, format="JPEG", quality=88)
data_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
print("image", image_file, img.size, "b64KB", round(len(data_url) / 1024))

prompt = "冬夜，年轻女子站在客栈门前，轻轻转头望向远处，镜头缓慢推进，电影感写实摄影，无字幕无水印。"
if top_level:
    payload = {
        "model": model,
        "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": data_url}},
        ],
        "duration": int(duration),
        "resolution": resolution,
        "watermark": False,
    }
else:
    text = f"{prompt} --resolution {resolution} --duration {duration} --watermark false"
    payload = {
        "model": model,
        "content": [
            {"type": "text", "text": text},
            {"type": "image_url", "image_url": {"url": data_url}},
        ],
    }

print("POST tasks", model, payload.get("duration"), payload.get("resolution"), flush=True)
r = requests.post(
    f"{BASE}/contents/generations/tasks",
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
    json=payload,
    timeout=120,
)
print("HTTP", r.status_code)
try:
    data = r.json()
except Exception:
    print(r.text[:1000])
    sys.exit(1)
print(json.dumps(data, ensure_ascii=False)[:1500])
if r.status_code != 200:
    sys.exit(1)
tid = data.get("id")
if not tid:
    sys.exit(1)
print("task", tid, flush=True)

start = time.time()
while time.time() - start < 1800:
    time.sleep(6)
    g = requests.get(f"{BASE}/contents/generations/tasks/{tid}", headers={"Authorization": f"Bearer {KEY}"}, timeout=60)
    try:
        gd = g.json()
    except Exception:
        print("poll non-json", g.status_code, g.text[:300], flush=True)
        continue
    status = gd.get("status")
    print("poll", g.status_code, status, round(time.time() - start), "s", json.dumps({k: v for k, v in gd.items() if k not in ("content",)}, ensure_ascii=False)[:500], flush=True)
    if status in ("succeeded", "failed", "cancelled", "expired"):
        content = gd.get("content") or {}
        url = content.get("video_url") or (content.get("video_urls") or [None])[0]
        if status == "succeeded" and url:
            vr = requests.get(url, timeout=300)
            out = ROOT / "data" / "review" / "ark_video_test.mp4"
            out.write_bytes(vr.content)
            print("saved", out, len(vr.content), flush=True)
            print("meta", json.dumps(gd, ensure_ascii=False)[:1200])
        else:
            print("NOT OK", json.dumps(gd, ensure_ascii=False)[:1500])
        break
