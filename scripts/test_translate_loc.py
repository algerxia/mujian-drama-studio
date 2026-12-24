import json
import requests

system = 'You are a translator. Output JSON like {"translation":"..."} only.'
user = (
    "把下面这个中文场景描述翻译并改写成简短的英文视觉描述："
    "用于1930年代民国时期写实电影设定图；写清外形、材质、颜色、空间或物件细节；"
    "不要提到清朝/古代宫廷，不要出现人物，不要可读文字和水印。"
    "名称：顾氏济生堂。描述：沈万堂药铺被查封后，顾家接手的药铺 沈知微去查看旧账的药堂，钱有德负责管理。"
    '输出 JSON：{"translation": "..."}'
)
payload = {"model": "qwen3:4b", "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
           "stream": False, "format": "json", "think": False,
           "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": 200}}
r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, timeout=240)
content = r.json()["message"]["content"]
print("len", len(content))
print(content[:1600])
try:
    json.loads(content)
    print("JSON OK")
except Exception as e:
    print("JSON FAIL", e)
