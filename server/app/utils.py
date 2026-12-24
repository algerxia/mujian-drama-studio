from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str = "") -> str:
    raw = uuid.uuid4().hex
    return f"{prefix}{raw}" if prefix else raw


def safe_filename(name: str) -> str:
    name = name.replace("\\", "/").split("/")[-1].strip() or "file"
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name)
    return name[:120]


def text_len(text: str) -> int:
    return len(re.sub(r"\s", "", text or ""))


def extract_json(text: str) -> Any:
    """从大模型输出中稳健地提取 JSON 对象/数组。"""
    if text is None:
        raise ValueError("empty model output")
    s = text.strip()
    # 去掉 markdown code fence
    fence = re.search(r"```(?:json)?\s*(.*?)```", s, re.S)
    if fence:
        s = fence.group(1).strip()
    try:
        return json.loads(s)
    except Exception:
        pass
    # 找到第一个 { 或 [
    start_candidates = [i for i in (s.find("{"), s.find("[")) if i >= 0]
    if not start_candidates:
        raise ValueError(f"no JSON found in model output: {s[:200]}")
    start = min(start_candidates)
    open_ch = s[start]
    close_ch = "}" if open_ch == "{" else "]"
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(s)):
        ch = s[i]
        if in_str:
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                candidate = s[start : i + 1]
                try:
                    return json.loads(candidate)
                except Exception as exc:  # noqa: BLE001
                    raise ValueError(f"invalid JSON block: {exc}") from exc
    raise ValueError("unbalanced JSON in model output")


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))
