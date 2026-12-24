"""为 5.0 pro 第二轮重绘调整若干镜头的 image_prompt（更明确的构图/手部/内外景）。"""
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]}

STYLE = "cinematic film still, 1930s Republic-era China, 35mm film grain, realistic photography, no readable text, no watermark"

prompts = {
    1: (
        "cinematic film still, 1930s Republic-era China, single frozen moment, a young Chinese woman in a plain grey winter cotton coat "
        "carrying a worn leather suitcase, walking on snowy cobbled streets at night, distant traditional Chinese medicine shop building "
        "with warm window light, falling snow, natural hands, fingers anatomically correct, one hand holding the suitcase handle, "
        "soft natural light, 35mm film grain, realistic photography, vertical 9:16, no text, no watermark"
    ),
    2: (
        "cinematic film still, 1930s Republic-era China, side profile close-up of a young Chinese woman's calm face, dark hair in a low bun, "
        "wearing a grey winter coat, her hand lightly touching the zipper of a leather suitcase, a chestnut vendor stall softly blurred "
        "in the background, snowy street at night, soft natural light, 35mm film grain, realistic photography, no text, no watermark"
    ),
    6: (
        "cinematic film still, 1930s Republic-era China, morning exterior view of an old Chinese medicine shop, a young Chinese woman in a "
        "grey winter coat pushing open the wooden door and entering, a nervous shopkeeper in a dark robe bowing in welcome at the doorway, "
        "a calm Chinese man in a dark 1930s long gown stepping out from the back room holding a teacup, snow melting on the cobblestone "
        "street, wooden signboard over the door, natural hands, morning light, 35mm film grain, realistic photography, "
        "no readable text, no watermark"
    ),
    7: (
        "cinematic film still, 1930s Republic-era China, medium shot inside an old Chinese medicine shop, a calm Chinese man in a dark 1930s "
        "long gown handing a small brass key to a young Chinese woman in a grey winter coat, a nervous shopkeeper in a dark robe watching "
        "from the side, both hands clearly visible, natural hands, five fingers, morning light through wooden doors, shelves of herbs, "
        "35mm film grain, realistic photography, no readable text, no watermark"
    ),
    8: (
        "cinematic film still, 1930s Republic-era China, medium shot inside an old Chinese medicine shop, a young Chinese woman in a grey "
        "winter coat turning away with a decisive expression after receiving a key, a nervous shopkeeper in a dark robe watching from the "
        "side, a calm Chinese man in a dark 1930s long gown holding a teacup in the background, natural hands, morning light, "
        "35mm film grain, realistic photography, no readable text, no watermark"
    ),
    9: (
        "cinematic film still, 1930s Republic-era China, medium shot inside a dusty old warehouse, a young Chinese woman in a grey winter "
        "jacket reaching up with one hand toward the top of a tall wooden bookshelf, an old blue cloth-bound ledger sliding from the shelf, "
        "natural hands, morning light through a broken window, shelves and dust, 35mm film grain, realistic photography, "
        "no readable text, no watermark"
    ),
    10: (
        "cinematic film still, 1930s Republic-era China, extreme close-up of an open old ledger with a blue cloth cover on a wooden table, "
        "a small bronze seal stamp beside the page, faint pencil marks and a red seal imprint on aged paper, warm morning light through a "
        "broken window, shallow depth of field, macro detail, no people, no hands, no readable text, no watermark, 35mm film grain, "
        "realistic photography"
    ),
    11: (
        "cinematic film still, 1930s Republic-era China, medium shot inside a dusty old warehouse, a young Chinese woman in a grey winter "
        "jacket holding a blue cloth-bound ledger close to her chest with both hands, looking back toward a broken wooden door, "
        "morning light and thin mist, natural hands, 35mm film grain, realistic photography, no readable text, no watermark"
    ),
    13: (
        "cinematic film still, 1930s Republic-era China, night exterior at the doorway of a police station, snow falling, a police captain "
        "in a dark navy winter uniform handing a folded document to a young Chinese woman in a grey winter coat, a calm Chinese man in a "
        "dark long gown watching from the side, warm firelight glow in the distance, wet stone street, natural hands, 35mm film grain, "
        "realistic photography, no readable text, no watermark"
    ),
    14: (
        "cinematic film still, 1930s Republic-era China, night exterior outside a police station, snow falling, a young Chinese woman in a "
        "grey winter coat looking toward a distant orange fire glow, a calm Chinese man in a dark long gown holding a soot-stained cloth "
        "bundle, wet street reflections, natural hands, 35mm film grain, realistic photography, no readable text, no watermark"
    ),
}

for no, prompt in prompts.items():
    s = shots[no]
    r = requests.patch(f"{BASE}/shots/{s['id']}", json={"image_prompt": prompt}, timeout=30)
    print(no, r.status_code, r.text[:120])
