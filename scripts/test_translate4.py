import json
import requests

def call(system, user, num_predict=200):
    payload = {"model": "qwen3:4b", "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "stream": False, "format": "json", "think": False,
               "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": num_predict}}
    r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, timeout=240)
    content = r.json()["message"]["content"]
    print("=== len", len(content), "===")
    print(content[:1200])
    try:
        json.loads(content)
        print("JSON OK")
    except Exception as e:
        print("JSON FAIL", e)

call(
    'You are a translator. Output JSON like {"translation":"..."} only.',
    "把下面这个中文道具描述翻译并改写成简短的英文视觉描述：用于1930年代民国时期写实电影设定图；写清外形、材质、颜色、空间或物件细节；不要提到清朝/古代宫廷，不要出现人物，不要可读文字和水印。名称：铁盒子。描述：周掌柜保管，内有残缺药方、铜印和照片。输出 JSON：{\"translation\": \"...\"}",
)
call(
    'You are a translator. Output JSON like {"translation":"..."} only.',
    "把下面这个中文角色资料翻译并改写成一段英文外貌描述：只写性别、年龄段、脸型、发型、神态，不要写服装、不要提到古装/清朝/宫廷、不要写对白和文字。角色：沈知微。资料：省城学医五年，医院实习三年，回临安查万堂药铺案的女子，性格坚毅 沈家女儿，冷静敏锐，调查旧账，发现顾砚舟可能非仇人 被怀疑纵火的女子，与顾砚舟有密切关系，隐藏重要信息 沈氏药堂继承人，冷静沉稳，为家族利益与顾砚舟合作，有坚定信念。输出 JSON：{\"translation\": \"...\"}",
)
