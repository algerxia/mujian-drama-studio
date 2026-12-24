"""根据技能审查意见，修正第 7 镜的照片特写，并强化第 1/6 镜的动作可拍性。"""
import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]}

updates = {
    1: {
        "image_prompt": (
            "1930s Republic-era China, snowy night, interior of a traditional medicine shop, "
            "a determined young woman in a thick dark padded long coat drives her boot hard into a heavy wooden back door, "
            "the door panel bursts inward, snow and splinters fly, an old leather suitcase crashes onto a wooden counter, "
            "brass lock springs open, oil lamp flame leaps, snowflakes swirl through doorway, "
            "photorealistic film still, 35mm grain, natural light, vertical 9:16, no readable text, no watermark"
        )
    },
    6: {
        "image_prompt": (
            "Photorealistic 1930s Republic-era China film still, vertical 9:16, 35mm film grain, "
            "inside a dark inn room at night, an old man in a thick padded winter gown has just blown out a small oil lamp on a wooden table, "
            "the lamp flame is out and a thin wisp of smoke rises, a young woman in a thick winter coat sits nearby in deep shadow, "
            "faint blue moonlight through snow-frosted paper window, dark room, door in background, no electric light, "
            "naturalistic cinematic night look, no readable text, no watermark"
        )
    },
    7: {
        "size": "特写",
        "angle": "俯拍",
        "movement": "缓推",
        "description": "泛黄照片特写：照片中沈父与一个穿长衫的年轻男人并肩而立，年轻男人的眉眼与顾砚舟相似；沈知微的指尖压在照片边缘。",
        "dialogue": "",
        "image_prompt": (
            "Extreme close-up of an old yellowed sepia photograph held at the edges by a woman's fingertips, "
            "the photograph shows two Chinese men standing side by side: an older man in a long gown and a younger man in a dark long gown, "
            "the younger man's face clearly visible and resembling Gu Yanzhou, faded photo edges, "
            "dim oil-lamp glow, snowy night bokeh in background, 1930s Republic-era China, photorealistic, vertical 9:16, "
            "no readable text, no watermark"
        ),
        "video_prompt": "镜头缓推，照片上年轻男人的脸逐渐清晰，指尖轻轻压住照片边缘",
        "sfx": "旧照片翻动声，炭火轻响，门外急促拍门声，风雪声",
    },
}
for no, body in updates.items():
    s = shots[no]
    r = requests.patch(f"{BASE}/shots/{s['id']}", json=body, timeout=30)
    print(no, r.status_code, r.text[:120])
