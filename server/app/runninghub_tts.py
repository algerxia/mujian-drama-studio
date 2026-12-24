"""RunningHub 标准模型 TTS（qwen-audio-3.1-tts-flash）。

优点：69 个系统音色、500 字自由 instruction、单次最多 2 万字、直接模型 API，
不依赖本地 GPU / TTS sidecar。提交后轮询 /openapi/v2/query 获取音频 URL。
"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx

from .runninghub import runninghub_api_key, runninghub_base_url

DEFAULT_TTS_MODEL = "qwen-audio-3.1-tts-flash"
TTS_MODELS = {"qwen-audio-3.1-tts-flash", "qwen-audio-3.1-tts-plus"}


class RunningHubTTSError(RuntimeError):
    pass


def runninghub_tts_available() -> bool:
    return bool(runninghub_api_key())


def _error_text(data: Any, text: str = "") -> str:
    if isinstance(data, dict):
        code = str(data.get("errorCode") or "").strip()
        msg = str(data.get("errorMessage") or data.get("error") or data.get("message") or "").strip()
        if code or msg:
            return f"{msg} (errorCode={code})" if code else msg
    return (text or "")[:600]


async def design_voice(
    text: str,
    voice_prompt: str,
    runtime: dict[str, Any] | None = None,
    *,
    timeout: float = 600.0,
    poll_interval: float = 2.0,
) -> tuple[bytes, dict[str, Any]]:
    """Qwen3 TTS 声音设计：按文字描述定制音色，并生成一句试听。

    注意：文档示例字段与真实接口不一致；这里使用实测通过的字段：
    voiceMode / voicePrompt / scriptMode / customScriptText。
    """
    key = runninghub_api_key()
    if not key:
        raise RunningHubTTSError("未配置 RUNNINGHUB_API_KEY，无法调用 Qwen3 TTS 声音设计")
    text = str(text or "").strip()
    voice_prompt = str(voice_prompt or "").strip()
    if not text:
        raise RunningHubTTSError("TTS 试听文本为空")
    if not voice_prompt:
        raise RunningHubTTSError("定制音色描述为空")
    base = runninghub_base_url().rstrip("/")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    payload = {
        "voiceMode": "Handwritten timbre text",
        "voicePrompt": voice_prompt[:2000],
        "scriptMode": "Handwritten script text",
        "customScriptText": text[:2000],
    }
    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(f"{base}/rhart-audio/qwen3-tts/voice-design", headers=headers, json=payload)
        try:
            data = r.json()
        except Exception:
            data = None
        if r.status_code != 200:
            raise RunningHubTTSError(f"Qwen3 TTS 声音设计提交失败（HTTP {r.status_code}）：{_error_text(data, r.text)}")
        if not isinstance(data, dict):
            raise RunningHubTTSError(f"Qwen3 TTS 声音设计返回异常：{r.text[:300]}")
        if data.get("errorCode") or data.get("errorMessage"):
            raise RunningHubTTSError(f"Qwen3 TTS 声音设计提交失败：{_error_text(data)}")
        task_id = str(data.get("taskId") or "").strip()
        if not task_id:
            raise RunningHubTTSError(f"Qwen3 TTS 声音设计没有返回 taskId：{str(data)[:300]}")
        deadline = asyncio.get_running_loop().time() + max(30.0, float(timeout))
        status = str(data.get("status") or "").upper()
        result_url = ""
        last_error = ""
        while asyncio.get_running_loop().time() < deadline:
            if status == "SUCCESS":
                break
            if status in ("FAILED", "ERROR", "CANCELED", "CANCELLED"):
                raise RunningHubTTSError(f"Qwen3 TTS 声音设计失败：{last_error or status}")
            await asyncio.sleep(max(0.5, poll_interval))
            q = await client.post(f"{base}/query", headers=headers, json={"taskId": task_id})
            try:
                qd = q.json()
            except Exception:
                qd = None
            if q.status_code != 200:
                last_error = _error_text(qd, q.text)
                continue
            if not isinstance(qd, dict):
                continue
            status = str(qd.get("status") or "").upper()
            last_error = _error_text(qd)
            if status == "SUCCESS":
                for item in qd.get("results") or []:
                    if isinstance(item, dict) and str(item.get("url") or "").strip():
                        result_url = str(item["url"]).strip()
                        break
                if not result_url:
                    raise RunningHubTTSError("Qwen3 TTS 声音设计成功但没有返回音频 URL")
                break
            if status in ("FAILED", "ERROR", "CANCELED", "CANCELLED"):
                raise RunningHubTTSError(f"Qwen3 TTS 声音设计失败：{last_error or status}")
        if not result_url:
            raise RunningHubTTSError(f"Qwen3 TTS 声音设计超时（>{int(timeout)}s）：{last_error}")
        audio = await client.get(result_url, timeout=180.0)
        if audio.status_code != 200 or not audio.content:
            raise RunningHubTTSError(f"下载 Qwen3 TTS 声音设计音频失败（HTTP {audio.status_code}）")
        return audio.content, {
            "provider": "qwen_design",
            "model": "qwen3-tts-voice-design",
            "task_id": task_id,
            "url": result_url,
            "bytes": len(audio.content),
        }


async def synthesize_tts(
    text: str,
    voice: str,
    instruction: str,
    runtime: dict[str, Any] | None = None,
    *,
    model: str | None = None,
    timeout: float = 420.0,
    poll_interval: float = 2.0,
) -> tuple[bytes, dict[str, Any]]:
    """提交 RunningHub TTS 任务并等待音频。返回 (音频字节, 元信息)。"""
    key = runninghub_api_key()
    if not key:
        raise RunningHubTTSError("未配置 RUNNINGHUB_API_KEY，无法调用 RunningHub TTS")
    text = str(text or "").strip()
    if not text:
        raise RunningHubTTSError("TTS 文本为空")
    if len(text) > 20000:
        text = text[:20000]
    model = str((runtime or {}).get("runninghub_tts_model") or model or DEFAULT_TTS_MODEL).strip()
    if model not in TTS_MODELS:
        model = DEFAULT_TTS_MODEL
    base = runninghub_base_url().rstrip("/")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    payload: dict[str, Any] = {
        "text": text,
        "voice": voice,
        "format": "mp3",
        "sampleRate": "24000",
        "languageHint": "zh",
    }
    if instruction:
        payload["instruction"] = str(instruction)[:500]

    async with httpx.AsyncClient(timeout=120.0) as client:
        r = await client.post(f"{base}/alibaba/{model}", headers=headers, json=payload)
        try:
            data = r.json()
        except Exception:
            data = None
        if r.status_code != 200:
            raise RunningHubTTSError(f"RunningHub TTS 提交失败（HTTP {r.status_code}）：{_error_text(data, r.text)}")
        if not isinstance(data, dict):
            raise RunningHubTTSError(f"RunningHub TTS 返回异常：{r.text[:300]}")
        if data.get("errorCode") or data.get("errorMessage"):
            raise RunningHubTTSError(f"RunningHub TTS 提交失败：{_error_text(data)}")
        task_id = str(data.get("taskId") or "").strip()
        if not task_id:
            raise RunningHubTTSError(f"RunningHub TTS 没有返回 taskId：{str(data)[:300]}")

        deadline = asyncio.get_running_loop().time() + max(30.0, float(timeout))
        status = str(data.get("status") or "").upper()
        result_url = ""
        last_error = ""
        while asyncio.get_running_loop().time() < deadline:
            if status == "SUCCESS":
                break
            if status in ("FAILED", "ERROR", "CANCELED", "CANCELLED"):
                raise RunningHubTTSError(f"RunningHub TTS 任务失败：{last_error or status}")
            await asyncio.sleep(max(0.5, poll_interval))
            q = await client.post(f"{base}/query", headers=headers, json={"taskId": task_id})
            try:
                qd = q.json()
            except Exception:
                qd = None
            if q.status_code != 200:
                last_error = _error_text(qd, q.text)
                continue
            if not isinstance(qd, dict):
                continue
            status = str(qd.get("status") or "").upper()
            last_error = _error_text(qd)
            if status == "SUCCESS":
                results = qd.get("results") or []
                for item in results:
                    if not isinstance(item, dict):
                        continue
                    url = str(item.get("url") or "").strip()
                    if url:
                        result_url = url
                        break
                if not result_url:
                    raise RunningHubTTSError("RunningHub TTS 成功但没有返回音频 URL")
                break
            if status in ("FAILED", "ERROR", "CANCELED", "CANCELLED"):
                raise RunningHubTTSError(f"RunningHub TTS 任务失败：{last_error or status}")
        if not result_url:
            raise RunningHubTTSError(f"RunningHub TTS 生成超时（>{int(timeout)}s）：{last_error}")
        # 音频 URL 为公网/临时地址，不携带 Authorization
        audio = await client.get(result_url, timeout=180.0)
        if audio.status_code != 200 or not audio.content:
            raise RunningHubTTSError(f"下载 RunningHub TTS 音频失败（HTTP {audio.status_code}）")
        meta = {
            "provider": "runninghub",
            "model": model,
            "task_id": task_id,
            "voice": voice,
            "url": result_url,
            "bytes": len(audio.content),
        }
        return audio.content, meta
