"""测试 Ark 上的强文本模型（剧本用）JSON 输出。"""
import json
import requests

key = [l.split("=", 1)[1].strip() for l in open(".env", encoding="utf-8").read().splitlines() if l.startswith("ARK_API_KEY=")][0]
prompt = (
    "你是顶级电影编剧。请为以下场景写 3 句潜台词式中文对白，"
    "不要解释，只要 JSON：{\"lines\":[{\"character\":\"...\",\"text\":\"...\"}]}。"
    "场景：雪夜，沈知微回到临安城，走进同福客栈。周掌柜递上一碗热汤，低声提到她父亲留下的铁盒。"
    "沈知微表面平静，手指却攥紧了旧皮箱。"
)
for model in ["deepseek-v4-1-flash-261214"]:
    r = requests.post(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + key},
        json={
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.7,
            "max_tokens": 500,
            "response_format": {"type": "json_object"},
        },
        timeout=120,
    )
    print(model, r.status_code)
    print(r.text[:2000])
