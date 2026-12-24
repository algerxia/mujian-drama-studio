import json
import re
import requests

text = open("samples/长夜有灯.txt", encoding="utf-8").read()
# take windows around 顾砚舟
wins = []
for m in re.finditer("顾砚舟", text):
    wins.append(text[max(0, m.start()-220):m.end()+320])
ctx = "\n……\n".join(wins[:4])
print("CONTEXT_LEN", len(ctx))
print(ctx[:800])
prompt = """你是严谨的小说人物外貌抽取器。只根据下面的小说原文片段，提取「顾砚舟」本人的外貌描写，绝不能用职业、性格、身份推测长相。

输出 JSON：
{
  "appearance": {
    "gender": "仅原文明确写出时填 男/女，否则空字符串",
    "age": "原文明确写出的年龄/年龄段，否则空字符串",
    "face": "脸型、五官、肤色、表情等原文明确描写，否则空字符串",
    "hair": "发型、发色、发量等原文明确描写，否则空字符串",
    "build": "高矮胖瘦、体态等原文明确描写，否则空字符串",
    "clothing": "原文明确描写的服饰、鞋帽、配饰",
    "features": ["眼镜/胡须/疤痕/胎记等原文明确写到的特征"],
    "summary": "仅基于原文的外貌概括，60字内；原文没有就空字符串",
    "summary_en": "summary 的英文翻译；没有就空字符串",
    "evidence": ["逐字引用原文中描写该角色外貌的原句；没有就空数组"]
  }
}
要求：
1. 只提取「顾砚舟」本人的外貌；其他人的外貌不要混入；
2. 如果一句外貌描写本身没写名字，但紧邻的上一句或下一句明确点明是「顾砚舟」，可以提取，并在 evidence 中原样引用相关句子；
3. 除此之外严禁编造或根据职业/年龄/性别推断；原文没有就留空；
4. evidence 必须逐字引用；
5. 只输出 JSON，不要 markdown、不要解释。

原文片段：
""" + ctx
payload = {
    "model": "qwen3:4b",
    "messages": [
        {"role": "system", "content": "你是严谨的小说信息抽取器，只输出合法 JSON。"},
        {"role": "user", "content": prompt},
    ],
    "stream": False,
    "format": "json",
    "think": False,
    "options": {"temperature": 0.1, "num_ctx": 4096, "num_predict": 1000},
}
r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, timeout=300)
print("RAW", r.json()["message"]["content"][:2500])
