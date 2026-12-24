import json
import re
import requests

text = open("samples/长夜有灯.txt", encoding="utf-8").read()
ch1 = text.split("第二章")[0]
names = ["顾砚舟", "沈知微", "周掌柜", "钱有德", "巡长", "顾言川", "沈万堂"]
user = f"""阅读下面小说章节，提取其中明确写到（或紧邻上下句明确指向）的人物外貌。

已知人物：{ '、'.join(names) }。
输出 JSON：
{{"characters":[{{"name":"人物名","appearance":{{"gender":"","age":"","face":"","hair":"","build":"","clothing":"","features":[],"summary":"","summary_en":"","evidence":[]}}}}]}}
规则：
- 只提取原文明确写到的外貌；职业、性格、年龄推测不算；
- 一句外貌没写名字、但紧接着的句子点明是谁，可以算（如先写"露出一张轮廓冷硬的脸"，下一句出现人物名），evidence 引用相关句子；
- 没有描写的人物不要输出，或外观字段留空；
- evidence 必须逐字引用；只输出 JSON，不要解释。

章节：
{ch1}
"""
payload = {"model": "qwen3:4b", "messages": [{"role": "system", "content": "你是严谨的小说信息抽取器，只输出合法 JSON。"}, {"role": "user", "content": user}], "stream": False, "format": "json", "think": False, "options": {"temperature": 0.1, "num_ctx": 8192, "num_predict": 1800}}
r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, timeout=300)
print(r.json()["message"]["content"][:3000])
