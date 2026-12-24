import json
import requests

def call(user: str, system: str = "You are an art director for a 1930s Republic-era China period drama."):
    payload = {
        "model": "qwen3:4b",
        "messages": [
            {"role": "system", "content": system + " Output valid JSON only."},
            {"role": "user", "content": user},
        ],
        "stream": False,
        "format": "json",
        "think": False,
        "options": {"temperature": 0.2, "num_ctx": 2048, "num_predict": 220},
    }
    r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, timeout=240)
    print(r.status_code, r.json()["message"]["content"][:1500])


u = (
    "Setting or object: 铁盒子\nType: prop\n"
    "Details: 周掌柜保管，内有残缺药方、铜印和照片\n"
    "Write a concise English visual description for a photorealistic 1930s Republic-era China period drama: "
    "object materials, colors, style, props, atmosphere. No people. No readable text, no watermark. "
    "Do NOT mention Qing dynasty or ancient Chinese imperial style. "
    'Output JSON: {"description": "..."}'
)
call(u)
