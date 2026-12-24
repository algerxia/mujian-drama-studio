"""火山方舟 Seedance 视频生成客户端（异步任务式，和 Seedream 共用 Base URL 与 API Key）。"""
from __future__ import annotations

import asyncio
import base64
import io
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx
from PIL import Image

from .ark import ark_api_key, ark_base_url

DEFAULT_MODEL = "doubao-seedance-2-0-mini-260615"
DEFAULT_RESOLUTION = "480p"
MIN_DURATION = 4
MAX_DURATION = 30  # 2.5 系列 4~30 秒；2.0 系列实际限制 4~15 秒，见下

ProgressCB = Callable[[float, str], Awaitable[None]] | None


class SeedanceError(RuntimeError):
    pass


def seedance_model(runtime: dict[str, Any] | None = None) -> str:
    if runtime:
        m = str(runtime.get("seedance_model") or "").strip()
        if m:
            return m
    return DEFAULT_MODEL


def _image_data_url(path: Path, max_side: int = 960, quality: int = 88) -> str:
    img = Image.open(path).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _err(data: Any, text: str) -> str:
    if isinstance(data, dict):
        e = data.get("error")
        if isinstance(e, dict):
            msg = e.get("message") or e.get("code") or ""
            if msg:
                return str(msg)[:800]
        if data.get("message"):
            return str(data.get("message"))[:800]
    return (text or "")[:800]


async def generate_video(
    runtime: dict[str, Any],
    *,
    image_path: Path | None = None,
    reference_paths: list[Path] | None = None,
    prompt: str,
    duration: int = 4,
    resolution: str | None = None,
    model: str | None = None,
    seed: int | None = None,
    generate_audio: bool = False,
    ratio: str | None = None,
    prompt_limit: int = 1200,
    progress_cb: ProgressCB = None,
    timeout: float = 3600.0,
    poll_interval: float = 6.0,
) -> tuple[bytes, dict[str, Any]]:
    """提交 Seedance 视频任务，轮询并下载视频。

    - image_path：首帧/首尾帧图生视频（兼容现有链路）。
    - reference_paths：全模态参考生视频（Seedance 2.5），每张图 role=reference_image；
      prompt 中用“图片1、图片2…”指代。
    """
    key = ark_api_key()
    if not key:
        raise SeedanceError("未配置火山方舟 API Key（环境变量 ARK_API_KEY）")
    base = ark_base_url().rstrip("/")
    model_id = model or seedance_model(runtime)
    res = (resolution or (runtime.get("seedance_resolution") if runtime else "") or DEFAULT_RESOLUTION).strip()
    dur = max(MIN_DURATION, min(MAX_DURATION, int(duration or MIN_DURATION)))
    if "seedance-2-0" in model_id.lower():
        dur = min(dur, 15)
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    refs = [Path(p) for p in (reference_paths or []) if p is not None and Path(p).exists()][:30]
    if not refs and image_path is None:
        raise SeedanceError("Seedance 至少需要一张首帧图或参考图")
    mode_label = f"参考图 {len(refs)} 张" if refs else "首帧 1 张"
    if progress_cb:
        await progress_cb(0.06, f"提交 Seedance 任务（{model_id}，{dur}s，{res}，{mode_label}）…")

    # 实测：把首帧压到 960 长边/质量 88 能通过大多数图片的内容审核；1280 长边会被判「可能含真人」。
    # 不同图片（尤其近距离写实人脸）在 960 还可能被拒绝，这里按 960 → 840 → 720 → 640 → 560 → 480 逐步降级。
    encodings = [(960, 88), (840, 84), (720, 78), (640, 74), (560, 70), (480, 65)]
    max_attempts = len(encodings) * 2
    async with httpx.AsyncClient(timeout=180.0, follow_redirects=True) as client:
        task_id = ""
        last_err: Exception | None = None
        for attempt in range(max_attempts):
            max_side, quality = encodings[min(attempt // 2, len(encodings) - 1)]
            content: list[dict[str, Any]] = [{"type": "text", "text": prompt[:prompt_limit]}]
            if refs:
                for ref in refs:
                    content.append(
                        {
                            "type": "image_url",
                            "image_url": {"url": _image_data_url(ref, max_side, quality)},
                            "role": "reference_image",
                        }
                    )
            elif image_path is not None:
                content.append(
                    {"type": "image_url", "image_url": {"url": _image_data_url(image_path, max_side, quality)}}
                )
            payload: dict[str, Any] = {
                "model": model_id,
                "content": content,
                "duration": dur,
                "resolution": res,
                "watermark": False,
                "generate_audio": bool(generate_audio),
            }
            if ratio:
                payload["ratio"] = ratio
            if seed is not None:
                payload["seed"] = int(seed)
            try:
                r = await client.post(f"{base}/contents/generations/tasks", headers=headers, json=payload)
                try:
                    data = r.json()
                except Exception:
                    data = None
                if r.status_code == 200 and isinstance(data, dict) and data.get("id"):
                    task_id = str(data["id"])
                    break
                msg = _err(data, r.text)
                if r.status_code == 400 and "real person" in msg.lower():
                    if attempt < max_attempts - 2:
                        if progress_cb:
                            await progress_cb(0.05, f"首帧审核建议降低细节，压缩后重试（{max_side}px）…")
                        continue
                    raise SeedanceError(f"Seedance 内容审核未通过（输入图片疑似真人）：{msg}")
                if r.status_code in (429, 500, 502, 503, 504) and attempt < max_attempts - 1:
                    last_err = SeedanceError(f"Seedance 提交失败（HTTP {r.status_code}）：{msg}")
                    await asyncio.sleep(3 + (attempt % 3) * 3)
                    continue
                raise SeedanceError(f"Seedance 提交失败（HTTP {r.status_code}）：{msg}")
            except httpx.HTTPError as exc:
                last_err = exc
                if attempt < max_attempts - 1:
                    await asyncio.sleep(3 + (attempt % 3) * 3)
                    continue
                raise SeedanceError(f"Seedance 请求异常：{exc}") from exc
        if not task_id:
            raise SeedanceError(f"Seedance 提交失败：{last_err}")

        if progress_cb:
            await progress_cb(0.18, f"Seedance 任务已提交（{task_id}），等待生成…")
        deadline = time.monotonic() + timeout
        last_status = ""
        while time.monotonic() < deadline:
            await asyncio.sleep(poll_interval)
            try:
                g = await client.get(f"{base}/contents/generations/tasks/{task_id}", headers=headers)
                gd = g.json()
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                continue
            status = str(gd.get("status") or "")
            if g.status_code != 200:
                if g.status_code in (429, 500, 502, 503, 504):
                    continue
                raise SeedanceError(f"Seedance 查询失败（HTTP {g.status_code}）：{_err(gd, g.text)}")
            if status in ("queued", "running"):
                if status != last_status and progress_cb:
                    await progress_cb(0.35, f"Seedance 生成中（{status}）…")
                last_status = status
                continue
            if status == "succeeded":
                content = gd.get("content") or {}
                url = content.get("video_url") or (content.get("video_urls") or [None])[0]
                if not url:
                    raise SeedanceError("Seedance 任务完成但没返回 video_url")
                if progress_cb:
                    await progress_cb(0.88, "Seedance 视频已生成，下载中…")
                vr = await client.get(url, timeout=300.0)
                if vr.status_code != 200:
                    raise SeedanceError(f"下载 Seedance 视频失败（HTTP {vr.status_code}）")
                meta = {
                    "provider": "seedance",
                    "model": model_id,
                    "task_id": task_id,
                    "duration": gd.get("duration") or dur,
                    "resolution": gd.get("resolution") or res,
                    "ratio": gd.get("ratio") or "",
                    "fps": gd.get("framespersecond") or 24,
                    "seed": gd.get("seed"),
                    "generate_audio": bool(gd.get("generate_audio")),
                    "usage": gd.get("usage") or {},
                }
                return vr.content, meta
            if status in ("failed", "cancelled", "expired"):
                raise SeedanceError(
                    f"Seedance 任务{status}：{_err(gd, '') or (gd.get('error') or {}).get('message', '')}"
                )
        raise SeedanceError(f"Seedance 生成超时（>{int(timeout)}s）：{last_err or ''}")
