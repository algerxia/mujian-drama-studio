"""测试 Seedream 5.5 的参考图输入（base64 data URL），确认图生图/多参考参数。"""
import base64
import io
import json
import os
import sys
import time
import requests
from PIL import Image

URL = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
MODEL = "doubao-seedream-5-5-261028"
KEY = os.environ.get("ARK_API_KEY", "").strip()
if not KEY:
    print("missing ARK_API_KEY")
    sys.exit(1)

ref = sys.argv[1]
out_name = sys.argv[2] if len(sys.argv) > 2 else "ark_ref_test.png"
img = Image.open(ref).convert("RGB")
img.thumbnail((1024, 1024))
buf = io.BytesIO()
img.save(buf, format="JPEG", quality=90)
data_url = "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()
print("ref", ref, "b64 KB", round(len(data_url) / 1024))

base_prompt = (
    "以参考图1中的人物为原型（保持同一张脸、同一年龄和发型），生成该人物的正面全身三视图设定表："
    "左为正面、中为四分之三侧面、右为背面，三视图并排，人物穿深蓝色厚棉长袍、棕色围裙、深色毡帽，"
    "浅灰色摄影棚背景，柔光，写实摄影，全身从头到脚可见，无文字无水印"
)
attempts = [
    ("image=list", {"image": [data_url]}),
    ("image=str", {"image": data_url}),
]
for label, extra in attempts:
    payload = {
        "model": MODEL,
        "prompt": base_prompt,
        "size": "1440x2560",
        "response_format": "url",
        "output_format": "png",
        "watermark": False,
        "stream": False,
        **extra,
    }
    t0 = time.time()
    r = requests.post(URL, headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"}, json=payload, timeout=300)
    print(label, "HTTP", r.status_code, "elapsed", round(time.time() - t0, 1), flush=True)
    try:
        data = r.json()
    except Exception:
        print(r.text[:500])
        continue
    if r.status_code != 200:
        print("ERR", json.dumps(data, ensure_ascii=False)[:800], flush=True)
        continue
    print("OK", json.dumps({k: v for k, v in data.items() if k != "data"}, ensure_ascii=False)[:600], flush=True)
    item = (data.get("data") or [{}])[0]
    print("size", item.get("size"), "url?", bool(item.get("url")))
    if item.get("url"):
        ir = requests.get(item["url"], timeout=120)
        from pathlib import Path
        p = Path(__file__).resolve().parents[1] / "data" / "review" / out_name
        p.write_bytes(ir.content)
        print("saved", p, len(ir.content))
    break
