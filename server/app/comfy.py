"""ComfyUI HTTP 客户端。"""
from __future__ import annotations

import asyncio
import time
import uuid
from typing import Any, Awaitable, Callable

import httpx


class ComfyError(RuntimeError):
    pass


class ComfyClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.client_id = str(uuid.uuid4())
        self._client: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "ComfyClient":
        self._client = httpx.AsyncClient(base_url=self.base_url, timeout=120.0)
        return self

    async def __aexit__(self, *exc) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _c(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(base_url=self.base_url, timeout=120.0)
        return self._client

    async def available(self) -> bool:
        try:
            async with httpx.AsyncClient(timeout=5.0) as c:
                r = await c.get(f"{self.base_url}/system_stats")
                return r.status_code == 200
        except Exception:
            return False

    async def upload_image(self, data: bytes, filename: str) -> str:
        try:
            r = await self._c().post(
                "/upload/image",
                files={"image": (filename, data, "image/png")},
                data={"overwrite": "true", "type": "input"},
            )
        except httpx.HTTPError as exc:
            raise ComfyError(f"上传图片到 ComfyUI 失败: {exc}") from exc
        if r.status_code >= 400:
            raise ComfyError(f"ComfyUI 上传图片 HTTP {r.status_code}: {r.text[:300]}")
        return r.json().get("name") or filename

    async def queue_prompt(self, workflow: dict[str, Any]) -> str:
        try:
            r = await self._c().post("/prompt", json={"prompt": workflow, "client_id": self.client_id})
        except httpx.HTTPError as exc:
            raise ComfyError(f"无法连接 ComfyUI ({self.base_url}): {exc}") from exc
        if r.status_code >= 400:
            raise ComfyError(f"ComfyUI 提交任务失败 HTTP {r.status_code}: {r.text[:500]}")
        data = r.json()
        prompt_id = data.get("prompt_id")
        if not prompt_id:
            raise ComfyError(f"ComfyUI 未返回 prompt_id: {str(data)[:300]}")
        return prompt_id

    async def wait(
        self,
        prompt_id: str,
        *,
        timeout: float = 2400.0,
        poll: float = 1.5,
        progress_cb: Callable[[str], Awaitable[None]] | None = None,
        label: str = "ComfyUI 生成",
    ) -> dict[str, Any]:
        start = time.time()
        last_note = 0.0
        while True:
            try:
                r = await self._c().get(f"/history/{prompt_id}")
            except httpx.HTTPError as exc:
                raise ComfyError(f"ComfyUI 查询历史失败: {exc}") from exc
            if r.status_code == 200:
                history = r.json()
                entry = history.get(prompt_id)
                if entry:
                    status = entry.get("status") or {}
                    if status.get("status_str") == "error":
                        msgs = status.get("messages") or []
                        raise ComfyError(f"ComfyUI 执行失败: {str(msgs)[-400:]}")
                    outputs = entry.get("outputs") or {}
                    if outputs:
                        return outputs
                    if status.get("completed"):
                        return outputs
            elapsed = time.time() - start
            if elapsed > timeout:
                raise ComfyError(f"{label} 超时（{timeout:.0f}s）")
            if elapsed - last_note > 15 and progress_cb:
                last_note = elapsed
                try:
                    await progress_cb(f"{label}进行中… 已等待 {int(elapsed)}s")
                except Exception:
                    pass
            await asyncio.sleep(poll)

    async def download_output(self, outputs: dict[str, Any]) -> tuple[bytes, str]:
        for node_out in outputs.values():
            if not isinstance(node_out, dict):
                continue
            for key in ("images", "videos", "gifs", "audio"):
                items = node_out.get(key) or []
                for item in items:
                    if not isinstance(item, dict) or not item.get("filename"):
                        continue
                    params = {
                        "filename": item["filename"],
                        "subfolder": item.get("subfolder") or "",
                        "type": item.get("type") or "output",
                    }
                    r = await self._c().get("/view", params=params)
                    if r.status_code < 400:
                        return r.content, item["filename"]
        raise ComfyError(f"ComfyUI 输出为空: {str(outputs)[:300]}")

    async def free_models(self) -> None:
        try:
            await self._c().post("/free", json={"unload_models": True, "free_memory": True})
        except Exception:
            pass

    async def close(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None
