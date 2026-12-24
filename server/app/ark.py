"""火山方舟 Seedream 图片生成客户端（文生图 / 多参考图）。"""
from __future__ import annotations

import base64
import io
import os
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx
from PIL import Image

from .config import get_settings

DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/v3"
DEFAULT_MODEL = "doubao-seedream-5-0-flash-260915"

ProgressCB = Callable[[float, str], Awaitable[None]] | None


class ArkError(RuntimeError):
    pass


def ark_api_key() -> str:
    key = (os.environ.get("ARK_API_KEY") or "").strip()
    if key:
        return key
    try:
        key = (get_settings().ark_api_key or "").strip()
    except Exception:
        key = ""
    return key


def ark_base_url() -> str:
    base = (os.environ.get("ARK_BASE_URL") or "").strip()
    if not base:
        try:
            base = (get_settings().ark_base_url or "").strip()
        except Exception:
            base = ""
    return (base or DEFAULT_BASE_URL).rstrip("/")


def seedream_model(runtime: dict[str, Any] | None = None) -> str:
    model = ""
    if runtime:
        model = str(runtime.get("seedream_model") or "").strip()
    if not model:
        try:
            model = (get_settings().seedream_model or "").strip()
        except Exception:
            model = ""
    return model or DEFAULT_MODEL


def size_for(width: int, height: int) -> str:
    """按画面比例映射到 Seedream 的 2K 尺寸档。"""
    w = max(1, int(width or 1))
    h = max(1, int(height or 1))
    ratio = w / h
    if ratio < 0.8:  # 竖屏 9:16
        return "1440x2560"
    if ratio < 1.15:  # 方图
        return "2048x2048"
    if ratio < 1.55:  # 4:3 / 3:2 附近
        return "2048x1536"
    return "2560x1440"  # 16:9


def _ref_data_url(path: Path, max_side: int = 1280) -> str:
    img = Image.open(path).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _error_text(data: Any, text: str) -> str:
    if isinstance(data, dict):
        err = data.get("error")
        if isinstance(err, dict):
            msg = err.get("message") or err.get("code") or ""
            if msg:
                return str(msg)[:800]
        if data.get("message"):
            return str(data.get("message"))[:800]
    return (text or "")[:800]


async def generate_image(
    runtime: dict[str, Any],
    *,
    prompt: str,
    width: int,
    height: int,
    refs: list[Path] | None = None,
    label: str = "Seedream 出图",
    progress_cb: ProgressCB = None,
    timeout: float = 300.0,
) -> bytes:
    """调用 Seedream 生成图片；refs 会按顺序作为参考图（图1、图2…）传给模型。"""
    key = ark_api_key()
    if not key:
        raise ArkError("未配置火山方舟 API Key（请在后端环境变量 ARK_API_KEY 中设置）")
    model = seedream_model(runtime)
    size = size_for(width, height)
    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt[:4000],
        "size": size,
        "response_format": "url",
        "output_format": "png",
        "watermark": False,
        "stream": False,
    }
    if refs:
        payload["image"] = [_ref_data_url(p) for p in refs if p is not None and p.exists()]

    url = f"{ark_base_url()}/images/generations"
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
    if progress_cb:
        await progress_cb(0.15, f"{label}（Seedream，{model}，{size}，参考图 {len(payload.get('image') or [])} 张）")

    last_err: Exception | None = None
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
        for attempt in range(3):
            try:
                r = await client.post(url, headers=headers, json=payload)
                try:
                    data = r.json()
                except Exception:
                    data = None
                if r.status_code == 200 and isinstance(data, dict) and (data.get("data") or []):
                    break
                msg = _error_text(data, r.text)
                if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                    last_err = ArkError(f"Seedream HTTP {r.status_code}: {msg}")
                    await _maybe_progress(progress_cb, 0.3 + 0.1 * attempt, f"Seedream 限流/繁忙，重试 {attempt + 1}/2…")
                    import asyncio

                    await asyncio.sleep(2 + attempt * 3)
                    continue
                raise ArkError(f"Seedream 生成失败（HTTP {r.status_code}）：{msg}")
            except httpx.HTTPError as exc:
                last_err = exc
                if attempt < 2:
                    import asyncio

                    await asyncio.sleep(2 + attempt * 3)
                    continue
                raise ArkError(f"Seedream 请求失败：{exc}") from exc
        else:
            raise ArkError(f"Seedream 多次重试仍失败：{last_err}")

        item = (data.get("data") or [{}])[0]
        if item.get("b64_json"):
            if progress_cb:
                await progress_cb(0.9, f"{label}：已生成，解码中")
            return base64.b64decode(item["b64_json"])
        img_url = item.get("url")
        if not img_url:
            raise ArkError("Seedream 返回中没有图片地址")
        if progress_cb:
            await progress_cb(0.8, f"{label}：已生成，下载图片")
        ir = await client.get(img_url)
        if ir.status_code != 200:
            raise ArkError(f"下载 Seedream 图片失败（HTTP {ir.status_code}）")
        if progress_cb:
            await progress_cb(0.95, f"{label}：完成")
        return ir.content


async def _maybe_progress(progress_cb: ProgressCB, p: float, msg: str) -> None:
    if progress_cb:
        try:
            await progress_cb(p, msg)
        except Exception:
            pass
