import requests

def call(user):
    payload = {"model": "qwen3:4b", "messages": [{"role": "system", "content": "You translate Chinese to English for image prompts. Reply with JSON: {\"translation\": \"...\"} only."}, {"role": "user", "content": user}],
               "stream": False, "format": "json", "think": False,
               "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": 200}}
    r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, timeout=240)
    print("===", r.json()["message"]["content"][:900])

desc = "省城学医五年，医院实习三年，回临安查万堂药铺案的女子，性格坚毅 沈家女儿，冷静敏锐，调查旧账，发现顾砚舟可能非仇人 被怀疑纵火的女子，与顾砚舟有密切关系，隐藏重要信息 沈氏药堂继承人，冷静沉稳，为家族利益与顾砚舟合作，有坚定信念"
call(f"沈知微：{desc}\n把上面这段中文翻译成简短的英文角色外貌描述（性别、年龄段、脸型、发型、神态），不要提服装、古装、清朝、文字。")
call(f"Translate into English appearance description (gender, age, face, hair, expression; no clothing, no Qing dynasty, no text): 沈知微：{desc}")
