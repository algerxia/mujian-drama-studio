"""Mobook OpenAI 兼容网关配置（密钥只从环境变量读取）。

网关提供 deepseek-v4-flash 等模型；它是一个 OpenAI 兼容的 /v1 接口，
文本和（按网关能力）多模态消息都通过同一个 /chat/completions 入口。
"""
from __future__ import annotations

from .config import get_settings

DEFAULT_BASE_URL = "http://sit-modelgw.mobook.local/v1"


def mobook_api_key() -> str:
    try:
        return (get_settings().mobook_api_key or "").strip()
    except Exception:
        return ""


def mobook_base_url() -> str:
    try:
        base = (get_settings().mobook_base_url or "").strip()
    except Exception:
        base = ""
    return (base or DEFAULT_BASE_URL).rstrip("/")
