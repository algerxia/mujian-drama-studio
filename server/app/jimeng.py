"""火山视觉 · 即梦视频 3.0（720P 图生视频·首尾帧）客户端。

文档接口：
- 提交：Action=CVSync2AsyncSubmitTask（req_key=jimeng_i2v_first_tail_v30）
- 查询：Action=CVSync2AsyncGetResult
鉴权：火山引擎 AK/SK（Region=cn-north-1, Service=cv），与方舟的 ARK_API_KEY 是两套凭证。
"""
from __future__ import annotations

import asyncio
import base64
import io
import os
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx
from PIL import Image

from .config import get_settings

DEFAULT_REQ_KEY = "jimeng_i2v_first_tail_v30"
DEFAULT_MODEL_NAME = "即梦视频 3.0"
RETRY_CODES = {50429, 50430, 50500, 50501, 50511, 50516, 50517}
# 审核类错误不重试
FATAL_CODES = {50411, 50412, 50413, 50418, 50512, 50519, 50520, 50521, 50522}

ProgressCB = Callable[[float, str], Awaitable[None]] | None


class JimengError(RuntimeError):
    pass


def access_key() -> str:
    key = (os.environ.get("VOLC_ACCESS_KEY") or "").strip()
    if key:
        return key
    try:
        return (get_settings().volc_access_key or "").strip()
    except Exception:
        return ""


def secret_key() -> str:
    key = (os.environ.get("VOLC_SECRET_KEY") or "").strip()
    if key:
        return key
    try:
        return (get_settings().volc_secret_key or "").strip()
    except Exception:
        return ""


def available() -> bool:
    return bool(access_key() and secret_key())


def req_key(runtime: dict[str, Any] | None = None) -> str:
    key = ""
    if runtime:
        key = str(runtime.get("jimeng_req_key") or "").strip()
    return key or DEFAULT_REQ_KEY


def image_base64(path: Path, max_bytes: int = 4_500_000) -> str:
    """首尾帧图片转 base64（API 限制 4.7MB、JPEG/PNG；这里统一转 JPEG 并压缩到限制内）。"""
    img = Image.open(path).convert("RGB")
    img.thumbnail((2048, 2048))
    quality = 90
    while True:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality)
        raw = buf.getvalue()
        if len(raw) <= max_bytes or quality <= 55:
            return base64.b64encode(raw).decode("ascii")
        quality -= 10


def _service():
    try:
        from volcengine.visual.VisualService import VisualService
    except Exception as exc:  # noqa: BLE001
        raise JimengError("未安装火山引擎 SDK（volcengine），请重新构建 API 容器") from exc
    svc = VisualService()
    svc.set_ak(access_key())
    svc.set_sk(secret_key())
    return svc


def _code(resp: Any) -> int:
    if not isinstance(resp, dict):
        return -1
    try:
        return int(resp.get("code") or 0)
    except Exception:
        return -1


def _msg(resp: Any) -> str:
    if isinstance(resp, dict):
        return str(resp.get("message") or resp.get("msg") or "")[:600]
    return str(resp)[:600]


def _is_retryable(code: int) -> bool:
    return code in RETRY_CODES or code in (429, 500, 502, 503, 504)


async def _submit_sync(form: dict[str, Any]) -> dict[str, Any]:
    def call() -> Any:
        svc = _service()
        return svc.cv_sync2async_submit_task(form)

    return await asyncio.to_thread(call)


async def _result_sync(form: dict[str, Any]) -> dict[str, Any]:
    def call() -> Any:
        svc = _service()
        return svc.cv_sync2async_get_result(form)

    return await asyncio.to_thread(call)


async def generate_video(
    runtime: dict[str, Any],
    *,
    first_path: Path,
    tail_path: Path,
    prompt: str,
    frames: int = 121,
    seed: int = -1,
    progress_cb: ProgressCB = None,
    timeout: float = 3600.0,
    poll_interval: float = 6.0,
) -> tuple[bytes, dict[str, Any]]:
    """提交即梦视频 3.0 首尾帧任务并轮询，返回 (mp4 字节, 元数据)。"""
    if not available():
        raise JimengError("未配置火山视觉 AK/SK，请在后端环境变量 VOLC_ACCESS_KEY / VOLC_SECRET_KEY 中设置")
    if frames not in (121, 241):
        frames = 241 if frames >= 241 else 121
    key = req_key(runtime)
    form: dict[str, Any] = {
        "req_key": key,
        "binary_data_base64": [image_base64(first_path), image_base64(tail_path)],
        "prompt": prompt[:800],
        "frames": int(frames),
        "seed": int(seed),
    }
    if progress_cb:
        await progress_cb(0.08, f"提交即梦视频任务（{frames // 24}s，{len(prompt)} 字提示词）…")
    task_id = ""
    last_err: Exception | None = None
    for attempt in range(3):
        try:
            resp = await _submit_sync(form)
            code = _code(resp)
            if code == 10000 and isinstance(resp, dict):
                task_id = str((resp.get("data") or {}).get("task_id") or "")
                if not task_id:
                    raise JimengError(f"即梦提交成功但没返回 task_id：{_msg(resp)}")
                break
            if code in FATAL_CODES:
                raise JimengError(f"即梦审核未通过（{code}）：{_msg(resp)}")
            if _is_retryable(code) and attempt < 2:
                last_err = JimengError(f"即梦提交失败（{code}）：{_msg(resp)}")
                if progress_cb:
                    await progress_cb(0.1 + 0.05 * attempt, f"即梦繁忙，重试 {attempt + 1}/2…")
                await asyncio.sleep(3 + attempt * 3)
                continue
            raise JimengError(f"即梦提交失败（{code}）：{_msg(resp)}")
        except JimengError:
            raise
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            if attempt < 2:
                await asyncio.sleep(3 + attempt * 3)
                continue
            raise JimengError(f"即梦提交异常：{exc}") from exc
    if not task_id:
        raise JimengError(f"即梦提交失败：{last_err}")

    if progress_cb:
        await progress_cb(0.2, f"即梦任务已提交（task_id={task_id}），等待生成…")
    deadline = time.monotonic() + timeout
    last_status = ""
    while time.monotonic() < deadline:
        await asyncio.sleep(poll_interval)
        try:
            resp = await _result_sync({"req_key": key, "task_id": task_id})
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            continue
        code = _code(resp)
        data = resp.get("data") if isinstance(resp, dict) else None
        status = str((data or {}).get("status") or "") if isinstance(data, dict) else ""
        if code != 10000:
            msg = _msg(resp)
            if _is_retryable(code):
                if progress_cb:
                    await progress_cb(0.4, f"即梦查询繁忙（{code}），继续等待…")
                continue
            raise JimengError(f"即梦任务失败（{code}）：{msg}")
        if status in ("in_queue", "generating"):
            if status != last_status and progress_cb:
                await progress_cb(0.35, f"即梦生成中（{status}）…")
            last_status = status
            continue
        if status == "done":
            video_url = str((data or {}).get("video_url") or "")
            if not video_url:
                raise JimengError("即梦任务完成但没返回 video_url")
            if progress_cb:
                await progress_cb(0.85, "即梦视频已生成，下载视频（URL 1 小时内有效）…")
            async with httpx.AsyncClient(timeout=300.0, follow_redirects=True) as client:
                r = await client.get(video_url)
                if r.status_code != 200:
                    raise JimengError(f"下载即梦视频失败（HTTP {r.status_code}）")
                return r.content, {
                    "req_key": key,
                    "task_id": task_id,
                    "frames": frames,
                    "duration": frames / 24.0,
                    "video_url": video_url,
                }
        if status in ("not_found", "expired"):
            raise JimengError(f"即梦任务 {status}：请重新提交")
        # 未知状态继续等
        if progress_cb:
            await progress_cb(0.4, f"即梦状态：{status or '未知'}")
    raise JimengError(f"即梦生成超时（>{int(timeout)}s）：{last_err or ''}")
