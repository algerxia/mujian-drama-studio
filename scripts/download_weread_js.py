import re
from pathlib import Path

import requests

h = Path("data/review/weread/page_after_login.html").read_text(encoding="utf-8")
srcs = sorted(set(re.findall(r'https://cdn\.weread\.qq\.com/[^"\']+\.js', h)))
print("js count", len(srcs))
out = Path("data/review/weread/js")
out.mkdir(parents=True, exist_ok=True)
for u in srcs:
    name = u.split("/")[-1]
    p = out / name
    if p.exists():
        continue
    try:
        r = requests.get(u, timeout=60)
        p.write_bytes(r.content)
        print(name, r.status_code, len(r.content))
    except Exception as e:
        print("ERR", u, e)
