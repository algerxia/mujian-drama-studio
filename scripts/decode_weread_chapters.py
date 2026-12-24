import base64
import html
import re
from pathlib import Path

api = Path("data/review/weread/api")
for p in sorted(api.glob("*chapter*.txt")):
    raw = p.read_text(encoding="utf-8")
    print("===", p.name, len(raw), "rawstart", raw[:40])
    # format: 32 hex + one marker char + base64 data
    m = re.match(r"[0-9A-Fa-f]{32}(.*)", raw, re.S)
    if not m:
        continue
    tail = m.group(1)
    marker = tail[:1]
    data = tail[1:]
    print("marker", repr(marker))
    try:
        dec = base64.b64decode(data + "=" * (-len(data) % 4))
    except Exception as e:
        print("decode err", e)
        continue
    txt = dec.decode("utf-8", "ignore")
    head = txt[:120].replace("\n", " ")
    is_css = "{" in head and "font" in head.lower()
    print("decoded", len(txt), "css?", is_css, "head", head)
    if not is_css:
        titles = re.findall(r"<h[1-6][^>]*>(.*?)</h[1-6]>", txt, re.S)
        print("headings", [re.sub("<[^>]+>", "", t)[:80] for t in titles[:10]])
        body = re.sub(r"<style.*?</style>|<script.*?</script>", " ", txt, flags=re.S)
        body = re.sub(r"<[^>]+>", " ", body)
        body = html.unescape(re.sub(r"\s+", " ", body)).strip()
        print("textlen", len(body), "start", body[:150], "end", body[-150:])
