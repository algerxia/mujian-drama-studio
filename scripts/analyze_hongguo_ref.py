"""分析红果参考短片的开场：抽帧 + 语音转写 + 视觉理解。"""
import base64
import io
import json
import subprocess
from pathlib import Path

import requests
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
FFMPEG = r"C:\ProgramData\chocolatey\bin\ffmpeg.exe"
VIDEO = ROOT / "data" / "review" / "reference_videos" / "hongguo_7683511324139080729_h264.mp4"
OUT = ROOT / "data" / "review" / "reference_videos" / "analysis"
OUT.mkdir(parents=True, exist_ok=True)
key = [l.split("=", 1)[1].strip() for l in (ROOT / ".env").read_text(encoding="utf-8").splitlines() if l.startswith("ARK_API_KEY=")][0]
MODEL = "doubao-seed-2-0-lite-260428"
HEAD = {"Content-Type": "application/json", "Authorization": "Bearer " + key}


def audio_stt() -> None:
    audio = OUT / "ref_audio.mp3"
    subprocess.run(
        [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(VIDEO), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "64k", str(audio)],
        capture_output=True, text=True,
    )
    b64 = base64.b64encode(audio.read_bytes()).decode()
    payload = {
        "model": MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "input_audio", "input_audio": {"data": b64, "format": "mp3"}},
                {"type": "text", "text": (
                    "请逐字转写这段短剧视频里的中文旁白/对白，并描述配音语气、语速、停顿、音乐和音效。"
                    "特别指出：开头前3秒说了什么、信息密度和情绪钩子是什么。不要推测听不清的内容。"
                )},
            ],
        }],
        "max_tokens": 1000,
    }
    r = requests.post("https://ark.cn-beijing.volces.com/api/v3/chat/completions", headers=HEAD, json=payload, timeout=180)
    print("=== STT ===", r.status_code)
    print(r.text[:3000])


def frames_vlm() -> None:
    times = [0.2, 3, 6, 9, 12, 15, 18, 21, 24, 27, 29.5]
    paths = []
    for t in times:
        p = OUT / f"frame_{t:05.1f}.jpg"
        subprocess.run(
            [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(t), "-i", str(VIDEO),
             "-frames:v", "1", "-vf", "scale=720:-1", str(p)],
            capture_output=True, text=True,
        )
        if p.exists():
            paths.append((t, p))
    content = [{
        "type": "text",
        "text": (
            "这是同一条竖屏短剧（红果漫剧《小师妹她是最强仙界女符师》）开头 30 秒的抽帧，按时间顺序排列。"
            "请用中文导演/编剧视角分析：\n"
            "1) 每一段（0-3s、3-8s、8-15s、15-22s、22-30s）画面发生了什么，镜头节奏和字幕/文字是什么；\n"
            "2) 前 3 秒和第 1 个 10 秒里，钩子是什么？它怎样在极短时间内建立人物、冲突和观看欲望？\n"
            "3) 它用了哪些短剧式叙事手段（反差、悬念、金手指、倒计时、旁白、视觉奇观、快切、Q版/漫画、信息叠加等）？\n"
            "4) 与本剧目前‘雪夜归城、看牌匾、车停下、慢对白’的开场相比，差别在哪里？\n"
            "5) 给出可执行的 5 条开头改写规则，适用于我们的民国悬疑竖屏短剧。\n"
            "只根据画面和常识分析，不要编造听不到的台词。"
        ),
    }]
    for t, p in paths:
        img = Image.open(p).convert("RGB")
        img.thumbnail((480, 480))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        content.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()}})
    r = requests.post(
        "https://ark.cn-beijing.volces.com/api/v3/chat/completions",
        headers=HEAD,
        json={"model": MODEL, "messages": [{"role": "user", "content": content}], "max_tokens": 3000},
        timeout=240,
    )
    print("=== FRAMES ===", r.status_code)
    print(r.text[:8000])


if __name__ == "__main__":
    audio_stt()
    frames_vlm()
