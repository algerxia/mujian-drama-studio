import json
import time
import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
prompt = (
    "Character design reference sheet of the same 1930s Republic-era Chinese man, one large face close-up portrait on the left, "
    "three full-body turnaround views on the right: front view, side profile view, back view, standing side by side, "
    "wearing a thick dark blue padded cotton long gown and dark trousers, dark leather boots, "
    "plain light grey studio background, soft even lighting, realistic photography, full body head to toe, consistent face, "
    "no text, no watermark, no anime, no illustration"
)
workflow = {
    "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "RealVisXL_V4.0.safetensors"}},
    "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
    "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "anime, illustration, painting, drawing, text, watermark, logo, extra limbs, extra heads, bad anatomy, distorted face", "clip": ["1", 1]}},
    "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 1344, "height": 1024, "batch_size": 1}},
    "5": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "seed": 424242, "steps": 28, "cfg": 6.0, "sampler_name": "dpmpp_2m", "scheduler": "karras", "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0], "denoise": 1.0}},
    "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
    "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": "drama/test_turnaround"}},
}
r = requests.post("http://127.0.0.1:8188/prompt", json={"prompt": workflow, "client_id": "test"}, timeout=30)
print(r.status_code, r.text[:200])
pid = r.json()["prompt_id"]
for _ in range(180):
    h = requests.get(f"http://127.0.0.1:8188/history/{pid}", timeout=20).json()
    if h.get(pid):
        out = h[pid].get("outputs")
        if out:
            for node in out.values():
                for img in node.get("images", []):
                    rr = requests.get("http://127.0.0.1:8188/view", params={"filename": img["filename"], "subfolder": img.get("subfolder", ""), "type": img.get("type", "output")}, timeout=60)
                    p = ROOT / "data" / "review" / "test_turnaround.png"
                    p.write_bytes(rr.content)
                    print("saved", p)
            break
    time.sleep(3)
