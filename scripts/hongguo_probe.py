"""探测红果分享页，寻找视频地址/接口。"""
import re
import requests

url = (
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
headers = {
    "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1",
    "Accept-Language": "zh-CN,zh;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
r = requests.get(url, headers=headers, timeout=60, allow_redirects=True)
print("status", r.status_code, "url", r.url)
print("headers", dict(r.headers))
text = r.text
print("len", len(text))
print(text[:3000])
for kw in ["mp4", "m3u8", "video_url", "play", "material", "vid", "video_id", "__INITIAL", "__NEXT", "window."]:
    print("KW", kw, text.count(kw))
open("data/review/hongguo_page.html", "w", encoding="utf-8").write(text)
urls = sorted(set(re.findall(r"https?://[^\"'\s<>]+", text)))
print("url count", len(urls))
for u in urls[:80]:
    if any(k in u for k in ("mp4", "m3u8", "video", "image", "cdn", "api", "novelquick", "snssdk", "byte")):
        print("URL", u[:500])
