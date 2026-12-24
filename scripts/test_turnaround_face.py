import json
import time
import requests
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
assets = requests.get(f"http://127.0.0.1:8088/api/projects/{pid}/assets", timeout=30).json()["items"]
a = next(x for x in assets if x["name"] == "顾砚舟")
face_url = a["details"]["face_ref"]
face_path = ROOT / "data" / "media" / face_url.split("/media/", 1)[1]
print("face", face_path, face_path.exists())

with face_path.open("rb") as f:
    r = requests.post("http://127.0.0.1:8188/upload/image", files={"image": ("face.png", f, "image/png")}, data={"overwrite": "true", "type": "input"}, timeout=60)
print("upload", r.status_code, r.text[:150])
img_name = r.json()["name"]

prompt = (
    "Character design reference sheet of the same 1930s Republic-era Chinese man, three full-body turnaround views: "
    "front view, 45-degree three-quarter view, back view, standing side by side, same face and same clothes, "
    "wearing a thick dark blue padded cotton long gown and dark loose trousers, dark leather boots, "
    "plain light grey studio background, soft even lighting, realistic photography, full body head to toe, "
    "no text, no watermark, no anime, no illustration"
)
workflow = {
    "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": "RealVisXL_V4.0.safetensors"}},
    "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
    "3": {"class_type": "CLIPTextEncode", "inputs": {"text": "anime, illustration, painting, drawing, text, watermark, logo, extra limbs, extra heads, bad anatomy, distorted face, different person, different clothes", "clip": ["1", 1]}},
    "4": {"class_type": "EmptyLatentImage", "inputs": {"width": 1344, "height": 1024, "batch_size": 1}},
    "10": {"class_type": "CLIPVisionLoader", "inputs": {"clip_name": "CLIP-ViT-H-14-laion2B-s32B-b79K.safetensors"}},
    "11": {"class_type": "LoadImage", "inputs": {"image": img_name}},
    "12": {"class_type": "IPAdapterModelLoader", "inputs": {"ipadapter_file": "ip-adapter-plus-face_sdxl_vit-h.safetensors"}},
    "13": {"class_type": "IPAdapterAdvanced", "inputs": {"model": ["1", 0], "ipadapter": ["12", 0], "image": ["11", 0], "clip_vision": ["10", 0], "weight": 0.45, "weight_type": "linear", "combine_embeds": "concat", "start_at": 0.0, "end_at": 1.0, "embeds_scaling": "V only"}},
    "5": {"class_type": "KSampler", "inputs": {"model": ["13", 0], "seed": 424243, "steps": 28, "cfg": 6.0, "sampler_name": "dpmpp_2m", "scheduler": "karras", "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0], "denoise": 1.0}},
    "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
    "7": {"class_type": "SaveImage", "inputs": {"images": ["6", 0], "filename_prefix": "drama/test_turnaround_face"}},
}
r = requests.post("http://127.0.0.1:8188/prompt", json={"prompt": workflow, "client_id": "test"}, timeout=30)
print(r.status_code, r.text[:200])
pid2 = r.json()["prompt_id"]
for _ in range(180):
    h = requests.get(f"http://127.0.0.1:8188/history/{pid2}", timeout=20).json()
    if h.get(pid2):
        out = h[pid2].get("outputs")
        if out:
            for node in out.values():
                for img in node.get("images", []):
                    rr = requests.get("http://127.0.0.1:8188/view", params={"filename": img["filename"], "subfolder": img.get("subfolder", ""), "type": img.get("type", "output")}, timeout=60)
                    p = ROOT / "data" / "review" / "test_turnaround_face.png"
                    p.write_bytes(rr.content)
                    print("saved", p)
            break
    time.sleep(3)
