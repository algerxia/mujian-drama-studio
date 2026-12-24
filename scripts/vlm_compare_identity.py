"""把主要角色在分镜图中的形象与角色参考图对比，检查跨镜头变脸/换装。"""
import base64
import io
import json
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8088/api"
env = dict(
    l.split("=", 1)
    for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines()
    if "=" in l and not l.startswith("#")
)
KEY = env.get("ARK_API_KEY", "").strip()
VLM = "doubao-seed-2-0-lite-260428"
pid = (ROOT / "data/last_project_id.txt").read_text(encoding="utf-8").strip()
ep = json.loads((ROOT / "data/review/episode1_analysis.json").read_text(encoding="utf-8"))
assets = {a["name"]: a for a in requests.get(f"{BASE}/projects/{pid}/assets", timeout=30).json()["items"]}
shots = {s["no"]: s for sc in ep["scenes"] for s in sc["shots"]}


def media_path(url: str) -> Path:
    return ROOT / "data" / "media" / url.split("/media/", 1)[1]


def data_url(p: Path) -> str:
    img = Image.open(p).convert("RGB")
    img.thumbnail((640, 640))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=86)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def ask(character: str, nos: list[int]) -> str:
    a = assets[character]
    details = a.get("details") or {}
    face = details.get("face_ref")
    outfit = (details.get("outfit") or {}).get("ref")
    labels = []
    paths = []
    if face:
        paths.append(media_path(face))
        labels.append(f"图{len(labels)+1}=角色「{character}」脸部参考")
    if outfit:
        paths.append(media_path(outfit))
        labels.append(f"图{len(labels)+1}=角色「{character}」唯一冬季常服参考")
    for no in nos:
        paths.append(media_path(shots[no]["image_url"]))
        labels.append(f"图{len(labels)+1}=镜头{no}")
    content = [{
        "type": "text",
        "text": (
            f"请只评价角色「{character}」。{'；'.join(labels)}。\n"
            "请逐个镜头判断画面里该角色的人脸、发型、服装是否与角色参考一致（忽略年龄/角度造成的微小差异）：\n"
            "A) 哪些镜头看起来是同一个人、同一套衣服？\n"
            "B) 哪些镜头明显变脸或换装？请分别指出是脸、发型、外套长度/颜色、围巾/鞋等哪一项不一致。\n"
            "C) 最后给出结论：11张分镜里有几张能确认是同一个角色。用中文简洁分点。"
            .replace("11张", f"{len(nos)}张")
        ),
    }]
    for p in paths:
        content.append({"type": "image_url", "image_url": {"url": data_url(p)}})
    payload = {"model": VLM, "messages": [{"role": "user", "content": content}], "max_tokens": 700}
    for _ in range(3):
        try:
            r = requests.post(
                "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
                headers={"Content-Type": "application/json", "Authorization": f"Bearer {KEY}"},
                json=payload,
                timeout=180,
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"].strip()
            text = f"HTTP {r.status_code}: {r.text[:400]}"
        except Exception as exc:  # noqa: BLE001
            text = f"EXC: {exc}"
    return text


def main() -> None:
    results = {}
    for character, batches in [
        ("沈知微", [[1, 2, 3, 6, 7, 8], [9, 11, 12, 13, 14]]),
        ("顾砚舟", [[6, 7, 8, 12, 13, 14]]),
        ("周掌柜", [[4]]),
    ]:
        for i, nos in enumerate(batches):
            key = f"{character}#{i+1}"
            print("===", key, nos, flush=True)
            text = ask(character, nos)
            results[key] = {"character": character, "shots": nos, "analysis": text}
            print(text, flush=True)
    out = ROOT / "data/review/image_analysis/vlm_identity.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
