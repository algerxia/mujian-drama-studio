"""测试 Seedream 多参考图：图1周掌柜、图2沈知微。"""
import base64
import io
import json
import os
import sys
import time
import requests
from pathlib import Path
from PIL import Image

URL = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
MODEL = "doubao-seedream-5-5-261028"
KEY = os.environ.get("ARK_API_KEY", "").strip()
ROOT = Path(__file__).resolve().parents[1]
REFS = ROOT / "data" / "media" / "refs" / "nov9d773cbf3ab84057a71cc455541744ed"


def b64(path: Path) -> str:
    img = Image.open(path).convert("RGB")
    img.thumbnail((1024, 1024))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


refs = [b64(REFS / "ref_6483ced84f17.png"), b64(REFS / "ref_c83a0ceabc3b.png")]
prompt = (
    "参考图1中的中年男性是客栈掌柜周掌柜，参考图2中的年轻女性是医生沈知微。"
    "生成一张1930年代民国时期写实电影剧照：冬夜的同福客栈木质大堂内，周掌柜（圆脸微胖、花白短发、深蓝厚棉长袍配棕色围裙）"
    "双手端着一碗热汤，站在木柜台旁递给沈知微；沈知微（鹅蛋脸、黑发低髻、灰色厚冬大衣配深色长裙和灰围巾）站在柜台前接过汤碗。"
    "两人同框，都要保持参考图中的长相和年龄，穿冬季厚衣服，暖黄烛光，竖屏9:16构图，真实摄影，35mm胶片质感，无文字无水印"
)
payload = {
    "model": MODEL,
    "prompt": prompt,
    "image": refs,
    "size": "1440x2560",
    "response_format": "url",
    "output_format": "png",
    "watermark": False,
    "stream": False,
}
t0 = time.time()
r = requests.post(URL, headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"}, json=payload, timeout=300)
print("HTTP", r.status_code, "elapsed", round(time.time() - t0, 1), flush=True)
data = r.json()
if r.status_code != 200:
    print(json.dumps(data, ensure_ascii=False)[:1000])
    sys.exit(1)
print("usage", data.get("usage"))
item = (data.get("data") or [{}])[0]
print("size", item.get("size"))
if item.get("url"):
    ir = requests.get(item["url"], timeout=120)
    out = ROOT / "data" / "review" / "ark_multi_test.png"
    out.write_bytes(ir.content)
    print("saved", out, len(ir.content))
