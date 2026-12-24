"""测试火山方舟 Seedream 图片接口（密钥从环境变量读取，不落盘）。"""
import os
import sys
import time
import json
import requests
from pathlib import Path

URL = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
ROOT = Path(__file__).resolve().parents[1]
KEY = os.environ.get("ARK_API_KEY", "").strip()
if not KEY:
    print("missing ARK_API_KEY")
    sys.exit(1)

model = sys.argv[1] if len(sys.argv) > 1 else "doubao-seedream-5-5-261028"
prompt = sys.argv[2] if len(sys.argv) > 2 else (
    "1930年代民国时期写实电影感人物定妆照，一位五十多岁的中国客栈掌柜，圆脸微胖，花白短发偏分，"
    "浅八字胡，身穿深蓝色厚棉长袍、棕色围裙、深色毡帽，正面站立，浅灰色摄影棚背景，柔和自然光，"
    "35mm 胶片质感，写实摄影，无文字无水印"
)
size = sys.argv[3] if len(sys.argv) > 3 else "2K"

payload = {
    "model": model,
    "prompt": prompt,
    "size": size,
    "response_format": "url",
    "output_format": "png",
    "stream": False,
    "watermark": False,
}
print("POST", URL, "model", model, "size", size, flush=True)
t0 = time.time()
r = requests.post(
    URL,
    headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
    json=payload,
    timeout=180,
)
print("HTTP", r.status_code, "elapsed", round(time.time() - t0, 1), flush=True)
try:
    data = r.json()
except Exception:
    print(r.text[:1000])
    sys.exit(1)
if "error" in data and data.get("error"):
    print("ERROR", json.dumps(data, ensure_ascii=False)[:1200])
    sys.exit(1)
print("RESPONSE", json.dumps(data, ensure_ascii=False)[:1200])
urls = []
for item in data.get("data") or []:
    if isinstance(item, dict) and item.get("url"):
        urls.append(item["url"])
    elif isinstance(item, dict) and item.get("b64_json"):
        import base64
        out = ROOT / "data" / "review" / "ark_test.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(base64.b64decode(item["b64_json"]))
        print("saved", out)
if urls:
    u = urls[0]
    img = requests.get(u, timeout=120)
    out = ROOT / "data" / "review" / "ark_test.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(img.content)
    print("downloaded", out, len(img.content), "bytes")
