"""对新分镜图提示词做第二轮动作/道具细化，减少提前出盒、车窗关闭、车辆太近等偏差。"""
import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]}

def replace_once(text: str, old: str, new: str) -> str:
    return text.replace(old, new, 1)

updates = {
    2: {
        "image_prompt": replace_once(
            shots[2]["image_prompt"],
            "A black vintage car has just stopped across a snowy street from an old Chinese pharmacy storefront.",
            "A black vintage car has just stopped on the far side of a wide snowy street, separated from the woman by the road, in front of an old Chinese pharmacy storefront.",
        )
    },
    3: {
        "image_prompt": replace_once(
            replace_once(
                shots[3]["image_prompt"],
                "through a rolled-down window",
                "through a car window glass lowered halfway",
            ),
            "seated in car,",
            "seated in car, looking toward the woman off-camera left, gray scarf pulled up over his chin,",
        )
    },
    4: {
        "image_prompt": replace_once(
            replace_once(
                shots[4]["image_prompt"],
                "standing on a snowy street at dusk",
                "taking one step forward on a snowy street at dusk, one boot pressing into thin snow",
            ),
            "breath fog visible in cold air, facing a vintage black car",
            "breath fog visible in cold air, eyes fixed on a vintage black car off-camera right",
        )
    },
    5: {
        "image_prompt": replace_once(
            shots[5]["image_prompt"],
            "holding an old iron box just taken from his inner coat",
            "one hand reaching into the front of his padded coat and pulling out a closed old iron box that is still mostly hidden by his robe",
        )
    },
    6: {
        "image_prompt": replace_once(
            replace_once(
                shots[6]["image_prompt"],
                "old iron box resting on wooden table",
                "closed old iron box resting on wooden table",
            ),
            "gripping a white handkerchief tightly",
            "fingers tense, not touching the box",
        )
    },
    7: {
        "image_prompt": replace_once(
            shots[7]["image_prompt"],
            "holding a yellowed photograph",
            "reaching into an open old iron box to lift a yellowed photograph",
        )
    },
    8: {
        "image_prompt": replace_once(
            shots[8]["image_prompt"],
            "she clenches a bronze seal in one hand while holding a yellowed photograph in the other",
            "her hand is closed in a tight fist around a bronze seal, the seal hidden inside the fist, while her other hand holds a yellowed photograph",
        )
    },
}
for no, body in updates.items():
    r = requests.patch(f"{BASE}/shots/{shots[no]['id']}", json=body, timeout=30)
    print(no, r.status_code, r.text[:100])
