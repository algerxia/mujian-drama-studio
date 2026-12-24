import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
shots = {s["no"]: s for sc in p["episodes"][0]["scenes"] for s in sc["shots"]}
updates = {
    1: {
        "image_prompt": (
            "1930s Republic-era China, snowy night, interior of a traditional medicine shop. "
            "A heavy wooden back door bursts open inward, snow and wood splinters exploding into the room; "
            "a young woman in a thick dark padded long coat stands just inside with one boot still raised from the kick, "
            "an old leather suitcase on the floor beside her, oil lamp flame leaping on a wooden counter, "
            "photorealistic film still, 35mm grain, cold blue snow light mixed with warm lamp light, vertical 9:16, "
            "no readable text, no watermark"
        )
    },
    6: {
        "image_prompt": (
            "Photorealistic 1930s Republic-era China film still, vertical 9:16, 35mm film grain, "
            "inside a dark inn room at night, an old male innkeeper in a thick padded winter gown leans toward a small oil lamp on a wooden table, "
            "lips pursed, blowing it out; the oil lamp is completely dark with a thin curl of smoke, no flame; "
            "only faint blue moonlight through a snow-frosted paper window, no other people, no electric light, "
            "naturalistic cinematic night look, no readable text, no watermark"
        )
    },
}
for no, body in updates.items():
    s = shots[no]
    r = requests.patch(f"{BASE}/shots/{s['id']}", json=body, timeout=30)
    print(no, r.status_code, r.text[:100])
