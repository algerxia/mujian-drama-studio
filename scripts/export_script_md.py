"""导出当前第 1 集剧本与分镜为 Markdown，供人工审核。"""
import requests
from pathlib import Path

BASE = "http://127.0.0.1:8088/api"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "review" / "episode1_script.md"
OUT.parent.mkdir(parents=True, exist_ok=True)


def main() -> None:
    pid = (ROOT / "data" / "last_project_id.txt").read_text(encoding="utf-8").strip()
    p = requests.get(f"{BASE}/projects/{pid}", timeout=30).json()
    ep = p["episodes"][0]
    shots = [s for sc in ep["scenes"] for s in sc["shots"]]
    lines = [f"# {p['title']} · 第 {ep['number']} 集《{ep['title']}》", ""]
    lines += [f"- 状态：{ep['status']}", f"- 风格：{p['style']}", f"- 计划时长：{ep['duration_sec']} 秒；当前镜头总时长：{round(sum(float(s['duration']) for s in shots), 1)} 秒", f"- 场次：{len(ep['scenes'])}；镜头：{len(shots)}", ""]
    lines += ["## 剧情梗概", "", ep["summary"] or "（空）", ""]
    if ep.get("hook"):
        lines += [f"- 开头钩子：{ep['hook']}"]
    if ep.get("cliffhanger"):
        lines += [f"- 结尾钩子：{ep['cliffhanger']}"]
    lines += [""]
    for sc in ep["scenes"]:
        lines += [f"## 第 {sc['no']} 场：{sc['title']}（{sc['interior']}景 · {sc['location']} · {sc['time_of_day']}）", ""]
        lines += [f"**动作**：{sc['action']}", ""]
        lines += ["**场次对白**：", ""]
        for d in sc["dialogue"]:
            lines += [f"- {d['character']}（{d.get('parenthetical', '') or '无提示'}）：{d['text']}"]
        lines += [""]
        lines += ["**镜头**：", ""]
        for s in sc["shots"]:
            lines += [f"### 镜头 #{s['no']}（{s['size']} · {s['angle']} · {s['movement']} · {float(s['duration']):.1f}s）", ""]
            lines += [f"- 画面：{s['description']}"]
            lines += [f"- 镜头台词：{(s['dialogue'] or '（无台词/静音）').replace(chr(10), ' / ')}"]
            lines += [f"- 音效：{s['sfx'] or '无'}"]
            lines += [f"- 出图提示词：{s['image_prompt']}"]
            lines += [f"- 图生视频提示词：{s['video_prompt']}"]
            lines += [f"- 出图：{'已生成' if s.get('image_url') else '未生成'}；视频：{'已生成' if s.get('video_url') else '未生成'}；配音：{'已生成' if s.get('audio_url') else '未生成'}", ""]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print("written", OUT, "lines", len(lines))


if __name__ == "__main__":
    main()
