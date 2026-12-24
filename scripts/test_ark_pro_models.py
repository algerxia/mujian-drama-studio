"""测试更强文本模型是否可用。"""
import time

import requests

key = [l.split("=", 1)[1].strip() for l in open(".env", encoding="utf-8").read().splitlines() if l.startswith("ARK_API_KEY=")][0]
for model in ["deepseek-v4-pro-ga-260813", "doubao-seed-2-1-pro-260915"]:
    t = time.time()
    r = requests.post(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        json={
            "model": model,
            "messages": [{"role": "user", "content": '用一句话输出合法 JSON：{"ok":true,"shot":1}，不要解释。'}],
            "max_tokens": 200,
            "temperature": 0.2,
        },
        timeout=120,
    )
    print(model, r.status_code, round(time.time() - t, 1), r.text[:400])
