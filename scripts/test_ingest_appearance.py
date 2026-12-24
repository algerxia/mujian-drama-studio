"""端到端验证：新导入的小说能在 ingest 时抽取人物样貌字段。"""
import json
import time
import requests

BASE = "http://127.0.0.1:8088/api"
text = """第一章 雨夜
林青二十出头，剑眉星目，鼻梁高挺，左颊有一道浅疤，身材清瘦，常穿一件洗得发白的青布长衫。他推开药铺的门，屋里站着掌柜周伯。周伯六十来岁，圆脸，花白头发，戴着一副铜边圆眼镜，身穿深蓝色厚棉袍，腰间系着旧围裙。柜台后还有个小女孩阿棠，十二三岁，梳着双丫髻，眼睛明亮，穿一件补丁棉袄。"""

r = requests.post(f"{BASE}/novels/text", json={"title": "样貌测试", "author": "测试", "text": text}, timeout=30)
print("create", r.status_code, r.text[:200])
r.raise_for_status()
d = r.json()
nid = d["novel"]["id"]
r = requests.post(f"{BASE}/novels/{nid}/ingest", json={"quick": True}, timeout=30)
print("ingest", r.status_code, r.text[:200])
jid = r.json()["id"]
start = time.time()
while time.time() - start < 600:
    j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
    print(j["status"], round(j.get("progress", 0), 2), j.get("message", "")[:80], flush=True)
    if j["status"] in ("succeeded", "failed"):
        print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:500], "ERR", j.get("error"))
        break
    time.sleep(4)
w = requests.get(f"{BASE}/novels/{nid}/world", timeout=30).json()
for e in w.get("grouped", {}).get("character", []):
    app = e.get("appearance") or {}
    print("===", e["name"], "source", app.get("source"))
    print(" novel:", (app.get("novel") or {}).get("summary"), "| en:", (app.get("novel") or {}).get("summary_en"), "| evidence:", (app.get("novel") or {}).get("evidence"))
    print(" inferred:", (app.get("inferred") or {}).get("summary", "")[:160])
r = requests.delete(f"{BASE}/novels/{nid}", timeout=60)
print("delete", r.status_code)
