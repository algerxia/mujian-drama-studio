"""Ollama 客户端：对话（JSON 模式）与向量嵌入。"""
from __future__ import annotations

import asyncio
from typing import Any

import httpx


class OllamaError(RuntimeError):
    pass


class ArkChatClient:
    """火山方舟 OpenAI 兼容文本模型（仅用于剧本/分镜等需要更强写作能力的任务）。"""

    def __init__(self, model: str, base_url: str | None = None):
        self.model = model
        self.base_url = base_url

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.7,
        json_mode: bool = False,
        num_ctx: int = 8192,
        num_predict: int = 2048,
        timeout: float = 900.0,
    ) -> str:
        from .ark import ark_api_key, ark_base_url

        key = ark_api_key()
        if not key:
            raise OllamaError("未配置 ARK_API_KEY，无法调用剧本文本模型")
        base = (self.base_url or ark_base_url()).rstrip("/")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max(256, int(num_predict)),
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(f"{base}/chat/completions", headers=headers, json=payload)
                if resp.status_code >= 400 and json_mode:
                    # 个别模型不支持 response_format；退回普通文本模式，由 _call_json 提取 JSON
                    payload.pop("response_format", None)
                    resp = await client.post(f"{base}/chat/completions", headers=headers, json=payload)
                if resp.status_code >= 400:
                    raise OllamaError(f"Ark chat HTTP {resp.status_code}: {resp.text[:400]}")
                data = resp.json()
        except httpx.HTTPError as exc:
            raise OllamaError(f"无法连接 Ark ({base}): {exc}") from exc
        msg = ((data.get("choices") or [{}])[0].get("message") or {})
        content = (msg.get("content") or "").strip()
        if not content:
            raise OllamaError(f"Ark 返回空内容: {str(data)[:300]}")
        return content

    async def available(self) -> bool:
        try:
            from .ark import ark_api_key

            return bool(ark_api_key())
        except Exception:
            return False

    async def models(self) -> list[str]:
        try:
            from .ark import ark_api_key, ark_base_url

            key = ark_api_key()
            if not key:
                return []
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.get(
                    f"{ark_base_url().rstrip('/')}/models",
                    headers={"Authorization": f"Bearer {key}"},
                )
                if r.status_code != 200:
                    return []
                return [m.get("id", "") for m in r.json().get("data", [])]
        except Exception:
            return []


class OpenAICompatChatClient:
    """通用 OpenAI 兼容 Chat Completions 客户端（Mobook 等网关）。

    messages 里的 content 可以是字符串，也可以是 OpenAI 多模态内容数组：
    [{"type":"text","text":"..."},{"type":"image_url","image_url":{"url":"data:image/png;base64,..."}}]
    """

    def __init__(
        self,
        model: str,
        *,
        base_url: str,
        api_key: str,
        provider: str = "OpenAI",
        disable_thinking: bool = False,
    ):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.provider = provider
        self.disable_thinking = disable_thinking

    async def chat(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 0.7,
        json_mode: bool = False,
        num_ctx: int = 8192,
        num_predict: int = 2048,
        timeout: float = 900.0,
    ) -> str:
        if not self.api_key:
            raise OllamaError(f"未配置 {self.provider} API Key")
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max(256, int(num_predict)),
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        if self.disable_thinking:
            # Mobook 的 deepseek-v4-flash 默认会先输出很长的 reasoning_content；
            # 对剧本/JSON 任务先关闭 thinking，避免推理占满 max_tokens 导致正文为空。
            payload["thinking"] = {"type": "disabled"}
        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"}
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
                if resp.status_code >= 400 and json_mode:
                    payload.pop("response_format", None)
                    resp = await client.post(f"{self.base_url}/chat/completions", headers=headers, json=payload)
                if resp.status_code >= 400:
                    raise OllamaError(f"{self.provider} chat HTTP {resp.status_code}: {resp.text[:400]}")
                data = resp.json()
        except httpx.HTTPError as exc:
            raise OllamaError(f"无法连接 {self.provider} ({self.base_url}): {exc}") from exc
        choice = (data.get("choices") or [{}])[0] or {}
        msg = choice.get("message") or choice.get("delta") or {}
        content = msg.get("content")
        if isinstance(content, list):
            content = "".join(
                str(part.get("text") or "")
                for part in content
                if isinstance(part, dict) and part.get("type") in (None, "text")
            )
        if not content and choice.get("text"):
            content = choice.get("text")
        text = str(content or "").strip()
        if not text:
            raise OllamaError(
                f"{self.provider} 返回空内容或输出被截断（finish_reason={choice.get('finish_reason')}）: {str(data)[:300]}"
            )
        return text

    async def available(self) -> bool:
        return bool(self.api_key)

    async def models(self) -> list[str]:
        if not self.api_key:
            return []
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.get(
                    f"{self.base_url}/models",
                    headers={"Authorization": f"Bearer {self.api_key}"},
                )
                if r.status_code != 200:
                    return []
                return [m.get("id", "") for m in r.json().get("data", [])]
        except Exception:
            return []


def make_script_llm(runtime: dict[str, Any]):
    """剧本/分镜文本模型：按 provider 选择 Mobook / 方舟；未配置 Key 时回退 Ollama。"""
    provider = str(runtime.get("script_llm_provider") or "mobook").strip().lower()
    if provider == "mobook":
        try:
            from .mobook import mobook_api_key, mobook_base_url

            key = mobook_api_key()
            if key:
                model = str(runtime.get("script_llm_model") or "deepseek-v4-flash").strip()
                return OpenAICompatChatClient(
                    model,
                    base_url=mobook_base_url(),
                    api_key=key,
                    provider="Mobook",
                    disable_thinking=True,
                )
        except Exception:
            pass
    if provider == "ark":
        try:
            from .ark import ark_api_key

            if ark_api_key():
                model = str(runtime.get("script_llm_model") or "deepseek-v4-pro-ga-260813").strip()
                return ArkChatClient(model)
        except Exception:
            pass
    return OllamaClient(
        runtime["llm_base_url"],
        runtime["llm_model"],
        runtime["embedding_model"],
        int(runtime.get("embedding_dim") or 1024),
    )


class OllamaClient:
    def __init__(self, base_url: str, model: str, embed_model: str, embed_dim: int = 1024):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.embed_model = embed_model
        self.embed_dim = embed_dim

    async def chat(
        self,
        messages: list[dict[str, str]],
        *,
        temperature: float = 0.7,
        json_mode: bool = False,
        num_ctx: int = 8192,
        num_predict: int = 2048,
        timeout: float = 900.0,
    ) -> str:
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_ctx": num_ctx,
                "num_predict": num_predict,
            },
        }
        if json_mode:
            payload["format"] = "json"
        if "qwen3" in self.model.lower():
            payload["think"] = False
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.post(f"{self.base_url}/api/chat", json=payload)
                if resp.status_code >= 400:
                    raise OllamaError(f"Ollama chat HTTP {resp.status_code}: {resp.text[:300]}")
                data = resp.json()
        except httpx.HTTPError as exc:
            raise OllamaError(f"无法连接 Ollama ({self.base_url}): {exc}") from exc
        content = (data.get("message") or {}).get("content") or ""
        if not content and data.get("response"):
            content = data["response"]
        if not content:
            raise OllamaError(f"Ollama 返回空内容: {str(data)[:300]}")
        return content

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors: list[list[float]] = []
        batch_size = 16
        async with httpx.AsyncClient(timeout=300.0) as client:
            for i in range(0, len(texts), batch_size):
                batch = texts[i : i + batch_size]
                try:
                    resp = await client.post(
                        f"{self.base_url}/api/embed",
                        json={"model": self.embed_model, "input": batch},
                    )
                except httpx.HTTPError as exc:
                    raise OllamaError(f"无法连接 Ollama embed ({self.base_url}): {exc}") from exc
                if resp.status_code >= 400:
                    raise OllamaError(f"Ollama embed HTTP {resp.status_code}: {resp.text[:300]}")
                data = resp.json()
                batch_vectors = data.get("embeddings")
                if not batch_vectors:
                    raise OllamaError(f"Ollama embed 未返回向量: {str(data)[:200]}")
                vectors.extend(batch_vectors)
        return vectors

    async def available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                r = await client.get(f"{self.base_url}/api/tags")
                return r.status_code == 200
        except Exception:
            return False

    async def models(self) -> list[str]:
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.get(f"{self.base_url}/api/tags")
                r.raise_for_status()
                return [m.get("name", "") for m in r.json().get("models", [])]
        except Exception:
            return []


async def gather_limited(coros: list, limit: int = 4):
    sem = asyncio.Semaphore(limit)

    async def run(coro):
        async with sem:
            return await coro

    return await asyncio.gather(*(run(c) for c in coros))
