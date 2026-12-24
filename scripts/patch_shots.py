"""修正新剧本中个别镜头提示词（去除错误时代服装、可读文字、空台词等）。"""
import requests

BASE = "http://127.0.0.1:8088/api"

PATCHES = {
    1: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, single frozen moment, a young Chinese woman in a plain grey winter cotton coat "
            "carrying a worn leather suitcase, walking on snowy cobbled streets at night, distant traditional Chinese medicine shop building "
            "with warm window light, falling snow, soft natural light, 35mm film grain, realistic photography, vertical 9:16, no text, no watermark"
        )
    },
    2: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, close-up of a young Chinese woman's calm face with her hand lightly touching "
            "her leather suitcase handle, snowy street at night, soft natural light, 35mm film grain, realistic photography, no text, no watermark"
        )
    },
    3: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, wide shot of a snowy cobbled street at night, a young Chinese woman in a grey "
            "winter coat walking away into the distance carrying a suitcase, distant traditional Chinese shop buildings with warm window light, "
            "falling snow, 35mm film grain, realistic photography, no text, no watermark"
        )
    },
    4: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, medium shot inside a modest inn, a middle-aged Chinese shopkeeper in a dark cotton robe "
            "holding a bowl of hot soup, candlelight, a rusted iron box with faded papers and a small bronze seal on a wooden table, warm candlelight, "
            "shallow depth of field, 35mm film grain, realistic photography, no text, no watermark"
        )
    },
    5: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, close-up of an open rusted iron box on a wooden table, faded paper scraps, a small worn "
            "bronze seal and a yellowed old photograph, warm candlelight, shallow depth of field, 35mm film grain, realistic photography, "
            "no text, no legible writing, no watermark"
        )
    },
    6: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, medium shot inside an old Chinese medicine shop, a young Chinese woman in a grey cotton jacket "
            "entering, a nervous shopkeeper in a dark robe bowing, a calm Chinese man in a dark 1930s long gown stepping out from the back room with a teacup, "
            "morning light through wooden doors, shelves of herbs, 35mm film grain, realistic photography, no text, no watermark"
        )
    },
    7: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, close-up of a calm Chinese man in a dark 1930s long gown handing a small key to a young Chinese "
            "woman in a grey cotton jacket, a nervous shopkeeper in the background, morning light, 35mm film grain, realistic photography, no text, no watermark"
        )
    },
    8: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, medium shot, a young Chinese woman in a grey cotton jacket turning away with a decisive expression, "
            "a shopkeeper watching nervously, a calm Chinese man holding a teacup in the background, morning light, 35mm film grain, realistic photography, "
            "no text, no watermark"
        )
    },
    9: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, medium shot, a young Chinese woman in a plain 1930s winter cotton jacket and long skirt standing "
            "in a dusty old warehouse, holding an old blue cloth-bound ledger book, morning light through a broken window, shelves and dust, 35mm film grain, "
            "realistic photography, no text, no watermark"
        )
    },
    10: {
        "dialogue": "",
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, close-up of a young woman's hand holding an old blue cloth-bound ledger with a small bronze seal, "
            "softly blurred paper pages with illegible marks, warm morning light through a broken window, shallow depth of field, 35mm film grain, "
            "realistic photography, no text, no watermark"
        ),
    },
    11: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, medium shot, a young Chinese woman in a plain 1930s winter jacket holding a blue cloth-bound ledger "
            "close to her chest, looking toward a dusty warehouse door, morning light and thin fog, 35mm film grain, realistic photography, no text, no watermark"
        )
    },
    12: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, medium shot inside a dim police station at night, a young Chinese woman in a grey jacket sitting at a "
            "stone table, a police captain in a dark uniform standing over a file, a calm Chinese man in a dark long gown entering with a soot-stained cloth bundle, "
            "warm firelight from outside, 35mm film grain, realistic photography, no text, no watermark"
        )
    },
    13: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, close-up at a police station doorway at night, a young Chinese woman in a grey jacket taking a document "
            "from a police captain in dark uniform, a calm Chinese man in a dark long gown watching in the background, warm firelight glow, 35mm film grain, "
            "realistic photography, no text, no watermark"
        )
    },
    14: {
        "image_prompt": (
            "cinematic film still, 1930s Republic-era China, medium shot outside a police station at night, a young Chinese woman in a grey jacket looking toward "
            "a distant orange fire glow, a calm Chinese man in a dark long gown holding a soot-stained cloth bundle, wet street reflections, 35mm film grain, "
            "realistic photography, no text, no watermark"
        )
    },
}


def main() -> None:
    pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shots = [s for sc in ep["scenes"] for s in sc["shots"]]
    for s in shots:
        n = s["no"]
        if n in PATCHES:
            r = requests.patch(f"{BASE}/shots/{s['id']}", json=PATCHES[n], timeout=30)
            print("shot", n, r.status_code)


if __name__ == "__main__":
    main()
