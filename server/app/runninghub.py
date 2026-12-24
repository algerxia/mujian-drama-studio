"""RunningHub HappyWan Standard 参考生视频客户端（480p/720p/1080p，支持多图关键帧与原生音频）。"""
from __future__ import annotations

import asyncio
import base64
import io
import mimetypes
import os
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx
from PIL import Image

from .config import get_settings

DEFAULT_BASE_URL = "https://www.runninghub.cn/openapi/v2"
DEFAULT_RESOLUTION = "480p"
MODEL_NAME = "HappyWan Standard"
ENDPOINT = "/alibaba/happywan-standard/reference-to-video"
QUERY_ENDPOINT = "/query"

ProgressCB = Callable[[float, str], Awaitable[None]] | None


class RunningHubError(RuntimeError):
    pass


def runninghub_api_key() -> str:
    key = (os.environ.get("RUNNINGHUB_API_KEY") or "").strip()
    if key:
        return key
    try:
        key = (get_settings().runninghub_api_key or "").strip()
    except Exception:
        key = ""
    return key


def runninghub_base_url() -> str:
    try:
        base = (get_settings().runninghub_base_url or "").strip()
    except Exception:
        base = ""
    return (base or DEFAULT_BASE_URL).rstrip("/")


def available() -> bool:
    return bool(runninghub_api_key())


def _data_url(path: Path, max_side: int = 1280, quality: int = 90) -> str:
    img = Image.open(path).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _message(data: Any, text: str) -> str:
    if isinstance(data, dict):
        for k in ("errorMessage", "error", "message"):
            v = data.get(k)
            if isinstance(v, str) and v.strip():
                return v.strip()[:800]
        code = data.get("errorCode")
        if code:
            return f"errorCode={code}"
    return (text or "")[:800]


async def upload_audio(path: Path, timeout: float = 120.0) -> str:
    """上传本地音频，返回 RunningHub 标准模型 API 可直接使用的 download_url。

    返回链接有效期约一天；视频生成前上传最新角色音色样本，避免旧外链过期。
    """
    key = runninghub_api_key()
    if not key:
        raise RunningHubError("未配置 RUNNINGHUB_API_KEY，无法上传角色音色样本")
    if not path.exists():
        raise RunningHubError(f"音色文件不存在：{path}")
    ctype = mimetypes.guess_type(str(path))[0] or "audio/mpeg"
    base = runninghub_base_url().rstrip("/")
    headers = {"Authorization": f"Bearer {key}"}
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        with path.open("rb") as fh:
            r = await client.post(
                f"{base}/media/upload/binary",
                headers=headers,
                files={"file": (path.name, fh, ctype)},
            )
    try:
        data = r.json()
    except Exception:
        data = None
    if r.status_code != 200 or not isinstance(data, dict) or data.get("code") != 0:
        raise RunningHubError(f"上传音色失败：{_message(data, r.text)}")
    payload = data.get("data") if isinstance(data.get("data"), dict) else {}
    url = str(payload.get("download_url") or "").strip()
    if not url:
        raise RunningHubError("上传音色成功但没有返回 download_url")
    return url


async def upload_image(path: Path, timeout: float = 120.0) -> str:
    """上传本地素材图，返回 RunningHub 标准模型 API 可用的 download_url。"""
    key = runninghub_api_key()
    if not key:
        raise RunningHubError("未配置 RUNNINGHUB_API_KEY，无法上传素材图")
    if not path.exists():
        raise RunningHubError(f"素材图不存在：{path}")
    ctype = mimetypes.guess_type(str(path))[0] or "image/png"
    base = runninghub_base_url().rstrip("/")
    headers = {"Authorization": f"Bearer {key}"}
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        with path.open("rb") as fh:
            r = await client.post(
                f"{base}/media/upload/binary",
                headers=headers,
                files={"file": (path.name, fh, ctype)},
            )
    try:
        data = r.json()
    except Exception:
        data = None
    if r.status_code != 200 or not isinstance(data, dict) or data.get("code") != 0:
        raise RunningHubError(f"上传素材图失败：{_message(data, r.text)}")
    payload = data.get("data") if isinstance(data.get("data"), dict) else {}
    url = str(payload.get("download_url") or "").strip()
    if not url:
        raise RunningHubError("上传素材图成功但没有返回 download_url")
    return url


async def generate_video(
    runtime: dict[str, Any],
    *,
    image_paths: list[Path],
    extra_image_urls: list[str] | None = None,
    prompt: str,
    duration: int = 5,
    resolution: str | None = None,
    aspect_ratio: str = "9:16",
    audio: bool = True,
    audio_urls: list[str] | None = None,
    progress_cb: ProgressCB = None,
    timeout: float = 7200.0,
    poll_interval: float = 10.0,
) -> tuple[bytes, dict[str, Any]]:
    """提交 HappyWan Standard 参考生视频任务，轮询结果并下载 mp4。

    - image_paths 按顺序作为「图1、图2…」关键帧/参考图。
    - audio=True 时视频自带音轨（不生成 TTS）。
    """
    key = runninghub_api_key()
    if not key:
        raise RunningHubError("未配置 RunningHub API Key（环境变量 RUNNINGHUB_API_KEY）")
    if not image_paths:
        raise RunningHubError("RunningHub 参考生视频至少需要一张参考图")
    base = runninghub_base_url()
    model_res = (
        resolution
        or (runtime.get("runninghub_resolution") if runtime else "")
        or DEFAULT_RESOLUTION
    ).strip()
    if model_res.lower() not in ("480p", "720p", "1080p"):
        model_res = DEFAULT_RESOLUTION
    dur = max(2, min(45, int(duration or 5)))
    images = [_data_url(Path(p)) for p in image_paths]
    # 关键帧先占图1..图N；其后追加已生成的角色/场景/道具设定图，作为素材参考库。
    extra = [str(u).strip() for u in (extra_image_urls or []) if str(u or "").strip()]
    images.extend(extra[: max(0, 50 - len(images))])
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    payload = {
        "prompt": prompt[:20000],
        "imageUrls": images,
        "videoUrls": [],
        "audioUrls": [str(u) for u in (audio_urls or []) if str(u or "").strip()][:10],
        "referenceTaskType": "reference",
        "resolution": model_res,
        "aspectRatio": aspect_ratio or "adaptive",
        "duration": str(dur),
        "audio": bool(audio),
        "returnLastFrame": False,
        "outputFormat": "mp4",
        "watermark": False,
    }
    # 给“请求/响应日志”用的脱敏请求体：base64 图片只保留文件名占位，其余参数原样保留。
    image_labels = [Path(p).name for p in image_paths]
    image_labels += [f"素材设定参考 {i + 1}" for i in range(len(extra))]
    request_record = {
        "method": "POST",
        "url": f"{base}{ENDPOINT}",
        "headers": {
            "Content-Type": "application/json",
            "Authorization": "Bearer ***",
        },
        "body": {
            **payload,
            "imageUrls": [
                f"<{label}，base64 图片数据已折叠；实际以 data URL 发送>"
                for label in image_labels
            ],
        },
        "note": "imageUrls 在真实请求中是 base64 data URL；此处只展示图片序号/文件名。prompt/参数为实际发送值。",
    }
    if progress_cb:
        await progress_cb(
            0.05,
            f"提交 RunningHub HappyWan（{len(image_paths)} 张关键帧 + {max(0, len(images) - len(image_paths))} 张素材设定参考，{dur}s，{model_res}，audio={'on' if audio else 'off'}，参考音频={len(audio_urls or [])}）…",
        )
    async with httpx.AsyncClient(timeout=180.0, follow_redirects=True) as client:
        task_id = ""
        submit_response: dict[str, Any] | None = None
        final_query: dict[str, Any] | None = None
        last_err: Exception | None = None
        for attempt in range(4):
            try:
                r = await client.post(f"{base}{ENDPOINT}", headers=headers, json=payload)
                try:
                    data = r.json()
                except Exception:
                    data = None
                if r.status_code == 200 and isinstance(data, dict) and data.get("taskId"):
                    task_id = str(data["taskId"])
                    submit_response = data
                    break
                msg = _message(data, r.text)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
                    last_err = RunningHubError(f"RunningHub 提交失败（HTTP {r.status_code}）：{msg}")
                    await asyncio.sleep(4 + attempt * 3)
                    continue
                raise RunningHubError(f"RunningHub 提交失败（HTTP {r.status_code}）：{msg}")
            except httpx.HTTPError as exc:
                last_err = exc
                if attempt < 3:
                    await asyncio.sleep(4 + attempt * 3)
                    continue
                raise RunningHubError(f"RunningHub 请求异常：{exc}") from exc
        if not task_id:
            raise RunningHubError(f"RunningHub 提交失败：{last_err}")

        if progress_cb:
            await progress_cb(0.18, f"RunningHub 任务已提交（{task_id}），等待生成…")
        deadline = time.monotonic() + timeout
        last_status = ""
        while time.monotonic() < deadline:
            await asyncio.sleep(poll_interval)
            try:
                q = await client.post(
                    f"{base}{QUERY_ENDPOINT}",
                    headers=headers,
                    json={"taskId": task_id},
                )
                qd = q.json()
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                continue
            if q.status_code != 200:
                if q.status_code in (429, 500, 502, 503, 504):
                    continue
                raise RunningHubError(f"RunningHub 查询失败（HTTP {q.status_code}）：{_message(qd, q.text)}")
            status = str(qd.get("status") or "").upper()
            if status in ("QUEUED", "RUNNING", "PENDING", "PROCESSING"):
                if status != last_status and progress_cb:
                    await progress_cb(0.35, f"RunningHub 生成中（{status}）…")
                last_status = status
                continue
            if status == "SUCCESS":
                final_query = qd
                results = qd.get("results") or []
                url = ""
                for item in results:
                    if not isinstance(item, dict):
                        continue
                    out_type = str(item.get("outputType") or "").lower()
                    u = str(item.get("url") or "")
                    if out_type in ("mp4", "mov") or u.lower().split("?")[0].endswith((".mp4", ".mov")):
                        url = u
                        break
                if not url:
                    raise RunningHubError("RunningHub 任务成功但没返回视频 URL")
                if progress_cb:
                    await progress_cb(0.88, "RunningHub 视频已生成，下载中…")
                vr = await client.get(url, timeout=600.0)
                if vr.status_code != 200:
                    raise RunningHubError(f"下载 RunningHub 视频失败（HTTP {vr.status_code}）")
                meta = {
                    "provider": "runninghub",
                    "model": MODEL_NAME,
                    "endpoint": "happywan-standard/reference-video",
                    "task_id": task_id,
                    "resolution": model_res,
                    "duration": dur,
                    "aspect_ratio": aspect_ratio,
                    "audio": bool(audio),
                    "reference_audio_count": len(audio_urls or []),
                    "reference_image_count": len(images),
                    "keyframe_count": len(image_paths),
                    "asset_reference_count": max(0, len(images) - len(image_paths)),
                    "usage": qd.get("usage") or {},
                    "result_url": url,
                    "status": status,
                    "request": request_record,
                    "response": {
                        "submit": submit_response or {"taskId": task_id},
                        "query": final_query or qd,
                    },
                }
                return vr.content, meta
            if status in ("FAILED", "ERROR", "CANCELED", "CANCELLED"):
                detail = _message(qd, "") or str(qd.get("failedReason") or "")
                raise RunningHubError(f"RunningHub 任务失败：{detail or status}")
        raise RunningHubError(f"RunningHub 生成超时（>{int(timeout)}s）：{last_err or ''}")
