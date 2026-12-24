import json
import requests

def call(messages, fmt=None):
    payload = {"model": "qwen3:4b", "messages": messages, "stream": False, "think": False,
               "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": 200}}
    if fmt:
        payload["format"] = fmt
    r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, timeout=240)
    print("---", r.status_code, "---")
    print(r.json()["message"]["content"][:1200])


call([
    {"role": "system", "content": "You are a translator. Translate Chinese to English. Output only the English translation, no explanation, no Chinese characters."},
    {"role": "user", "content": "铁盒子：周掌柜保管，内有残缺药方、铜印和照片。外观是一个旧铁盒。"},
])
call([
    {"role": "system", "content": 'You are a translator. Output JSON like {"translation":"..."} only.'},
    {"role": "user", "content": "Translate this Chinese into English for an image prompt: 铁盒子，周掌柜保管，内有残缺药方、铜印和照片。外观是一个旧铁盒。"},
], fmt="json")
