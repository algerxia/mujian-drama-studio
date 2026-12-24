"""端到端测试：通过平台 API 用 Seedance 生成第 2 个镜头的视频。"""
import json
import shutil
import subprocess
import time
from pathlib import Path

import requests

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()


def main() -> None:
    # 先用 480p 做测试，跑完恢复 720p
    r = requests.put(f"{BASE}/settings", json={"values": {"seedance_resolution": "480p"}}, timeout=30)
    print("set 480p", r.status_code, r.text[:200], flush=True)
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shot = [s for sc in ep["scenes"] for s in sc["shots"] if s["no"] == 2][0]
    print("shot", shot["no"], shot["duration"], shot["image_url"][-60:], flush=True)
    r = requests.post(f"{BASE}/shots/{shot['id']}/video", timeout=30)
    print("start", r.status_code, r.text[:200], flush=True)
    r.raise_for_status()
    jid = r.json()["id"]
    start = time.time()
    while time.time() - start < 900:
        j = requests.get(f"{BASE}/jobs/{jid}", timeout=20).json()
        print(j["status"], round(j.get("progress", 0), 2), j.get("message", "")[:100], flush=True)
        if j["status"] in ("succeeded", "failed"):
            print("RESULT", json.dumps(j.get("result") or {}, ensure_ascii=False)[:600], "ERR", j.get("error"), flush=True)
            break
        time.sleep(6)
    else:
        print("TIMEOUT")
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    shot2 = [s for sc in p["episodes"][0]["scenes"] for s in sc["shots"] if s["no"] == 2][0]
    print("shot video", shot2.get("video_url"), flush=True)
    requests.put(f"{BASE}/settings", json={"values": {"seedance_resolution": "720p"}}, timeout=30)
    print("restored 720p", flush=True)
    if shot2.get("video_url"):
        src = ROOT / "data" / "media" / shot2["video_url"].split("/media/", 1)[1]
        out = ROOT / "data" / "review" / "seedance_shot2.mp4"
        shutil.copyfile(src, out)
        print("copied", out, out.stat().st_size, flush=True)
        ff = shutil.which("ffmpeg") or r"C:\ProgramData\chocolatey\bin\ffmpeg.exe"
        trim = ROOT / "data" / "review" / "seedance_shot2_3s.mp4"
        subprocess.run(
            [ff, "-y", "-v", "error", "-i", str(out), "-t", "3", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "128k", str(trim)],
            check=True,
        )
        print("trimmed", trim, trim.stat().st_size, flush=True)


if __name__ == "__main__":
    main()
