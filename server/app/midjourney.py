"""Midjourney 生图客户端（通过 DeepWhite AI 的 /v1/midjourney/* 异步接口）。

流程：上传参考图 → 提交 imagine 任务 → 轮询 → 取第一张 U1 → 下载图片。
图片 provider 设为 midjourney 时，分镜首帧、尾帧和素材设定图都走这里。
"""
from __future__ import annotations

import asyncio
import mimetypes
import os
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx

from .config import get_settings

DEFAULT_BASE_URL = "https://api.deepwhiteai.com"
MODEL_NAME = "Midjourney"
# DeepWhite 的入口安全防护会重置非浏览器 UA；上传和任务请求统一用浏览器 UA。
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

ProgressCB = Callable[[float, str], Awaitable[None]] | None

# 参考图上传换取的 URL 24 小时有效；同一文件在有效期内复用，避免重复上传和触发 30 次/分钟限制。
_UPLOAD_CACHE: dict[str, tuple[float, float, str]] = {}


class MidjourneyError(RuntimeError):
    pass


def deepwhite_api_key() -> str:
    key = (os.environ.get("DEEPWHITE_API_KEY") or "").strip()
    if key:
        return key
    try:
        key = (get_settings().deepwhite_api_key or "").strip()
    except Exception:
        key = ""
    return key


def deepwhite_base_url() -> str:
    base = (os.environ.get("DEEPWHITE_BASE_URL") or "").strip()
    if not base:
        try:
            base = (get_settings().deepwhite_base_url or "").strip()
        except Exception:
            base = ""
    return (base or DEFAULT_BASE_URL).rstrip("/")


def available() -> bool:
    return bool(deepwhite_api_key())


def midjourney_version(runtime: dict[str, Any] | None = None) -> str:
    value = str((runtime or {}).get("midjourney_version") or "").strip()
    if not value:
        try:
            value = (get_settings().midjourney_version or "").strip()
        except Exception:
            value = ""
    return value or "6.1"


def midjourney_speed(runtime: dict[str, Any] | None = None) -> str:
    value = str((runtime or {}).get("midjourney_speed") or "").strip().lower()
    if not value:
        try:
            value = (get_settings().midjourney_speed or "").strip().lower()
        except Exception:
            value = ""
    return value if value in ("relax", "fast", "turbo") else "fast"


def midjourney_model(runtime: dict[str, Any] | None = None) -> str:
    return f"Midjourney v{midjourney_version(runtime)} ({midjourney_speed(runtime)})"


def _error_message(data: Any, text: str = "") -> str:
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            return str(err.get("message") or err.get("code") or "")
        if err:
            return str(err)
        if data.get("message"):
            return str(data.get("message"))
        if data.get("fail_reason"):
            return str(data.get("fail_reason"))
    return (text or "").strip()[:500]


def _ratio_for(width: int, height: int) -> str:
    w = max(1, int(width or 1))
    h = max(1, int(height or 1))
    ratio = w / h
    candidates = [
        ("9:16", 9 / 16),
        ("16:9", 16 / 9),
        ("3:4", 3 / 4),
        ("4:3", 4 / 3),
        ("1:1", 1.0),
        ("2:3", 2 / 3),
        ("3:2", 3 / 2),
    ]
    return min(candidates, key=lambda item: abs(item[1] - ratio))[0]


def _as_node(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    data = payload.get("data")
    if isinstance(data, dict):
        return data
    if isinstance(data, list) and data and isinstance(data[0], dict):
        return data[0]
    return payload


async def _upload_ref(client: httpx.AsyncClient, base: str, key: str, path: Path) -> str:
    """把本地参考图上传到 DeepWhite，换 24 小时有效的公网 URL。"""
    resolved = path.resolve()
    mtime = resolved.stat().st_mtime
    cached = _UPLOAD_CACHE.get(str(resolved))
    if cached and cached[0] == mtime and cached[1] > time.time() + 60:
        return cached[2]
    mime = mimetypes.guess_type(resolved.name)[0] or "image/png"
    data = resolved.read_bytes()
    headers = {"Authorization": f"Bearer {key}", "User-Agent": DEFAULT_UA}
    r = await client.post(
        f"{base}/v1/files/upload",
        headers=headers,
        files={"file": (resolved.name, data, mime)},
    )
    try:
        payload = r.json()
    except Exception:
        payload = None
    if r.status_code != 200:
        raise MidjourneyError(f"参考图上传失败（HTTP {r.status_code}）：{_error_message(payload, r.text)}")
    url = str((payload or {}).get("url") or "").strip() if isinstance(payload, dict) else ""
    if not url:
        raise MidjourneyError("参考图上传成功但没有返回 URL")
    ttl = 24 * 3600
    _UPLOAD_CACHE[str(resolved)] = (mtime, time.time() + ttl, url)
    return url


async def generate_image(
    runtime: dict[str, Any],
    *,
    prompt: str,
    width: int,
    height: int,
    refs: list[Path] | None = None,
    label: str = "Midjourney 出图",
    progress_cb: ProgressCB = None,
    timeout: float = 1500.0,
    allow_text: bool = False,
) -> bytes:
    """提交 Midjourney imagine 并轮询，取 U1 原图返回字节。

    分镜/素材默认禁止文字；做知识卡片、海报等需要中文标题时传 allow_text=True，
    此时不再追加 --no text，需要由调用方在 prompt 里写明排版和文案。
    """
    key = deepwhite_api_key()
    if not key:
        raise MidjourneyError("未配置 DeepWhite API Key（请在后端环境变量 DEEPWHITE_API_KEY 中设置）")
    base = deepwhite_base_url()
    version = midjourney_version(runtime)
    speed = midjourney_speed(runtime)
    size = _ratio_for(width, height)
    headers = {
        "Authorization": f"Bearer {key}",
        "User-Agent": DEFAULT_UA,
        "Content-Type": "application/json",
    }
    ref_paths = [p for p in (refs or []) if p is not None and Path(p).exists()][:4]
    prompt_text = (prompt or "").strip()
    # Midjourney 单条 prompt 不宜过长；保留视觉主体，后缀交给原生参数。
    prompt_text = prompt_text[:1500].rstrip()
    if not allow_text and "--no" not in prompt_text:
        prompt_text += " --no text, watermark, subtitles, logo, letters, captions"
    if progress_cb:
        await progress_cb(0.05, f"{label}（Midjourney v{version} / {speed}，{size}，参考图 {len(ref_paths)} 张）…")

    async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
        image_urls: list[str] = []
        for index, ref in enumerate(ref_paths):
            try:
                image_urls.append(await _upload_ref(client, base, key, ref))
            except Exception as exc:  # noqa: BLE001
                raise MidjourneyError(f"Midjourney 参考图上传失败：{exc}") from exc
            if progress_cb:
                await progress_cb(0.08 + 0.08 * (index + 1) / max(1, len(ref_paths)), f"上传参考图 {index + 1}/{len(ref_paths)}…")

        payload: dict[str, Any] = {
            "prompt": prompt_text,
            "size": size,
            "version": version,
            "speed": speed,
            "raw": True,
            "metadata": {"app": "drama-studio", "label": str(label or "")[:80]},
        }
        if image_urls:
            payload["image_urls"] = image_urls
            payload["iw"] = 1.0

        if progress_cb:
            await progress_cb(0.2, "提交 Midjourney Imagine 任务…")
        submit = await client.post(f"{base}/v1/midjourney/generations", headers=headers, json=payload)
        try:
            sub = submit.json()
        except Exception:
            sub = None
        if submit.status_code != 200:
            raise MidjourneyError(f"Midjourney 提交失败（HTTP {submit.status_code}）：{_error_message(sub, submit.text)}")
        node = _as_node(sub)
        task_id = str(node.get("task_id") or node.get("id") or "").strip()
        if not task_id:
            raise MidjourneyError(f"Midjourney 提交成功但没有返回 task_id：{str(sub)[:300]}")
        if progress_cb:
            await progress_cb(0.26, f"Midjourney 任务已提交（{task_id}），等待生成…")

        deadline = time.monotonic() + timeout
        last_status = ""
        while time.monotonic() < deadline:
            await asyncio.sleep(5.0)
            try:
                q = await client.get(f"{base}/v1/midjourney/tasks/{task_id}", headers=headers)
                qd = q.json()
            except Exception:
                continue
            if q.status_code != 200:
                if q.status_code in (429, 500, 502, 503, 504):
                    continue
                raise MidjourneyError(f"Midjourney 查询失败（HTTP {q.status_code}）：{_error_message(qd, q.text)}")
            node = _as_node(qd)
            status = str(node.get("status") or qd.get("status") or "").upper()
            if status != last_status and progress_cb:
                progress = node.get("progress")
                await progress_cb(0.35, f"Midjourney 生成中（{status} {progress or ''}）…")
            last_status = status
            if status in ("SUBMITTED", "IN_PROGRESS", "PROCESSING", "RUNNING", "QUEUED", "PENDING"):
                continue
            if status == "SUCCESS":
                urls = node.get("image_urls") or qd.get("image_urls") or []
                if not isinstance(urls, list):
                    urls = [str(urls)]
                urls = [str(u) for u in urls if u]
                chosen = urls[0] if urls else str(node.get("grid_image_url") or qd.get("grid_image_url") or "")
                if not chosen:
                    raise MidjourneyError("Midjourney 任务成功但没有返回图片 URL")
                if progress_cb:
                    await progress_cb(0.9, "Midjourney 图片已生成，下载中…")
                vr = await client.get(chosen, timeout=300.0)
                if vr.status_code != 200:
                    raise MidjourneyError(f"下载 Midjourney 图片失败（HTTP {vr.status_code}）")
                return vr.content
            if status in ("FAILURE", "FAILED", "MODAL", "CANCELED", "CANCELLED", "ERROR"):
                detail = _error_message(node, "") or _error_message(qd, "") or status
                raise MidjourneyError(f"Midjourney 任务失败：{detail}")
        raise MidjourneyError(f"Midjourney 任务超时（>{int(timeout)}s）：{task_id}")
