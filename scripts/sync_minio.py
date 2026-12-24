"""把所有本地媒体文件全量同步到 MinIO。"""
import json

import requests

r = requests.post("http://127.0.0.1:8088/api/storage/sync", params={"force": "true"}, timeout=1800)
print("HTTP", r.status_code)
print(r.text[:2000])
