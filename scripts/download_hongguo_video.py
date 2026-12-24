"""从红果分享页提取并下载视频到本地。"""
import html
import json
import re
import time
from pathlib import Path

import requests

PAGE_URL = (
    "https://novelquickapp.com/hongguo/ug/pages/video-animation-share?"
    "encrypt_did=MDIEDL%2BYp%2F9X60WXyhKZ3QQQf%2BtyOtjhAn2pu7dwDgtMXgQQ2Nh%2FS1p0tm1kuEHNHGZ1Cw%3D%3D"
    "&video_id=7683471366242176024"
    "&vid=7683511324139080729"
    "&share_toast_vid=7683511324139080729"
    "&share_type=4"
    "&landing_source=share"
    "&encrypt_uid=MDIEDM2SmzCvdWKr%2B11L1AQQFluK5wjtnddl5zy7wWn0LAQQb1ENBUcZsc1vDBNMbfi5yg%3D%3D"
    "&user_id=7caf52503b6314f30e648d95a0fbfb2e"
    "&did=9966dc6abcf7f7ad7136dd07df2ee35c"
    "&share_channel=douyin_im"
    "&report_params=%7B%22content_id_key%22%3A%22material_id%22%2C%22share_timestamp%22%3A1797755620%2C%22entrance%22%3A%22video_player_more_panel_share%22%2C%22content_id%22%3A%227683511324139080729%22%2C%22if_full_screen%22%3A0%2C%22type%22%3A%22video_player%22%2C%22read_progress%22%3A%220.02%22%2C%22content_type%22%3A%22motion_comic%22%7D"
    "&page_type=video-animation-share"
)
ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "review" / "reference_videos"
OUT_DIR.mkdir(parents=True, exist_ok=True)
HEADERS = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.16",
    "Accept-Language": "zh-CN,zh;q=0.9",
}
page = requests.get(PAGE_URL, headers=HEADERS, timeout=60)
page.raise_for_status()
text = html.unescape(page.text)
open(ROOT / "data/review/hongguo_page.html", "w", encoding="utf-8").write(text)

m = re.search(r'"play_url":"([^"]+)"', text)
if not m:
    raise SystemExit("play_url not found")
play_url = m.group(1).replace("\\u0026", "&")
title_m = re.search(r'"title":"([^"]*)"', text)
intro_m = re.search(r'"series_intro":"([^"]*)"', text)
title = html.unescape(title_m.group(1)) if title_m else ""
intro = html.unescape(intro_m.group(1)) if intro_m else ""
print("title:", title)
print("play_url:", play_url[:200], "...")
video_headers = {
    **HEADERS,
    "Referer": "https://novelquickapp.com/",
    "Accept": "*/*",
}
r = requests.get(play_url, headers=video_headers, stream=True, timeout=120)
print("video status:", r.status_code, "content-type:", r.headers.get("Content-Type"), "content-length:", r.headers.get("Content-Length"))
r.raise_for_status()
out = OUT_DIR / "hongguo_7683511324139080729.mp4"
total = 0
with open(out, "wb") as f:
    for chunk in r.iter_content(1024 * 256):
        if chunk:
            f.write(chunk)
            total += len(chunk)
print("downloaded bytes:", total, "path:", out)
meta = {
    "page_url": PAGE_URL,
    "title": title,
    "series_intro": intro,
    "video_id": "7683471366242176024",
    "vid": "7683511324139080729",
    "play_url": play_url,
    "file": str(out),
    "bytes": total,
    "downloaded_at": time.strftime("%Y-%m-%d %H:%M:%S"),
}
(OUT_DIR / "hongguo_7683511324139080729.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
