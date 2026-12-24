"""用方舟视觉模型抽查 Seedream 5.0 pro 重生成的素材和分镜。"""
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


def ask(text: str, paths: list[Path]) -> str:
    content = [{"type": "text", "text": text}]
    for p in paths:
        content.append({"type": "image_url", "image_url": {"url": data_url(p)}})
    payload = {"model": VLM, "messages": [{"role": "user", "content": content}], "max_tokens": 700}
    r = requests.post(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
        json=payload,
        timeout=180,
    )
    if r.status_code != 200:
        return f"HTTP {r.status_code}: {r.text[:500]}"
    return r.json()["choices"][0]["message"]["content"].strip()


pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
assets = requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()["items"]


def asset(name: str) -> dict:
    return next(a for a in assets if a["name"] == name)


def mpath(url: str) -> Path:
    return ROOT / "data" / "media" / url.split("/media/", 1)[1]


print("=== 角色设定卡 沈知微（底层/服装） ===", flush=True)
a = asset("沈知微")
paths = [mpath(a["image_url"])]
outfit = (a.get("details") or {}).get("outfit") or {}
if outfit.get("sheet"):
    paths.append(mpath(outfit["sheet"]))
print(ask(
    "图1是角色底模设定卡（左侧脸部特写+右侧三视图），图2是同一角色的统一服装设定卡。"
    "请用中文检查：1) 三视图是否同一个人；2) 图1是否无外衣（白色贴身底衫/底裤）；3) 图2服装是否统一且是冬季厚衣服；"
    "4) 有无明显崩坏（多手、缺头、文字水印）；5) 画面质量如何。简洁分点。",
    paths,
), flush=True)

print("=== 场景 同福客栈（结构三视图+场景画面） ===", flush=True)
a = asset("同福客栈")
st = (a.get("details") or {}).get("structure") or {}
paths = [mpath(a["image_url"])]
if st.get("three_view"):
    paths.append(mpath(st["three_view"]))
print(ask(
    "图1是同福客栈场景画面2x2，图2是场景结构三视图。请用中文检查：1) 是否像1930年代中国客栈内景（木质、暖光）；"
    "2) 图2与图1是不是同一个空间的布局；3) 有无明显崩坏/文字水印；4) 画面是否适合作为短剧场景。简洁分点。",
    paths,
), flush=True)

# 分镜检查
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]}
for no in (4, 7, 12):
    s = shots[no]
    img = mpath(s["image_url"])
    desc = s["description"]
    print(f"=== 分镜 {no} ===", flush=True)
    print("描述:", desc, flush=True)
    print(ask(
        f"这是一个竖屏短剧分镜。请严格按分镜描述检查画面：{desc}。"
        "用中文回答：1) 人物/道具/动作是否与描述一致，缺了什么；2) 人物服装是否合理冬季穿着；"
        "3) 有无明显崩坏；4) 给画面质量一句话评价。简洁分点。",
        [img],
    ), flush=True)
