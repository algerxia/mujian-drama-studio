import requests

def call(user):
    system = ("You are a translator. Translate Chinese to English for a 1930s Republic-era China period drama image prompt. "
              "Do not add Qing dynasty or ancient imperial style, do not add people unless described, no readable text. "
              'Output JSON like {"translation":"..."} only.')
    payload = {"model": "qwen3:4b", "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "stream": False, "format": "json", "think": False,
               "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": 200}}
    r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, timeout=240)
    print("===", r.json()["message"]["content"][:900])

call("Translate this Chinese into English for an image prompt: 顾氏济生堂，沈万堂药铺被查封后，顾家接手的药铺，沈知微去查看旧账的药堂，钱有德负责管理")
call("Translate this Chinese into English appearance description (gender, age, face, hair, expression; no clothing): 沈知微，省城学医五年，医院实习三年，回临安查万堂药铺案的女子，性格坚毅")
