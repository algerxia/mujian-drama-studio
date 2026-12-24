import requests

def call(user):
    system = ("You are an art director for a 1930s Republic-era China period drama. Convert the Chinese into a short English "
              "VISUAL DESIGN description of the object or setting itself (appearance, materials, colors, shapes, architecture). "
              "Do not mention people, actions or plot. Do not add Qing dynasty style. No readable text. "
              'Output JSON like {"translation":"..."} only.')
    payload = {"model": "qwen3:4b", "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
               "stream": False, "format": "json", "think": False,
               "options": {"temperature": 0.1, "num_ctx": 2048, "num_predict": 160}}
    r = requests.post("http://127.0.0.1:11434/api/chat", json=payload, timeout=240)
    print("===", r.json()["message"]["content"][:700])

call("Convert into an English visual design description: 钥匙，顾砚舟从袖中取出钥匙，打开后巷旧仓库第三间")
call("Convert into an English visual design description: 铁盒子，周掌柜保管，内有残缺药方、铜印和照片")
call("Convert into an English visual design description: 同福客栈，沈知微暂住地，周掌柜经营")
