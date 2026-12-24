import requests

BASE = "http://127.0.0.1:8088/api"
pid = open("data/last_project_id.txt", encoding="utf-8").read().strip()
p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
s = {sh["no"]: sh for sc in p["episodes"][0]["scenes"] for sh in sc["shots"]}[1]
prompt = (
    "1930s Republic-era China, snowy night, interior of a traditional medicine shop, "
    "a woman in a thick padded long coat kicks open a wooden back door, an old leather suitcase slams onto a wooden counter, "
    "brass lock popping upward, oil lamp flame flaring violently, snowflakes blowing in from dark doorway, "
    "photorealistic, 35mm film grain, natural light, vertical 9:16 composition, wide shot with full body visible, "
    "natural anatomy, no readable text, no watermark"
)
r = requests.patch(f"{BASE}/shots/{s['id']}", json={"image_prompt": prompt}, timeout=30)
print(r.status_code, r.text[:120])
