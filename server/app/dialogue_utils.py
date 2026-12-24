"""对白类型解析：真实开口对白 / 人物内心 OS / 画外音。

约定：
- 真实开口：character 为真实角色名，kind=spoken
- 人物内心 OS：character 仍为真实角色名，kind=inner；视频里是画外音，不对口型
- 画外音/旁白：character 为“画外音/旁白/解说”，kind=voiceover；不对口型
"""
from __future__ import annotations

import re
from typing import Any

VOICEOVER_NAMES = ("画外音", "旁白", "解说", "旁白音")
_INNER_WORDS = ("内心", "内心OS", "内心os", "OS", "os", "独白", "心声")
_VOICEOVER_WORDS = ("画外音", "旁白", "解说")


def clean_character(value: Any) -> str:
    text = str(value or "").strip()
    text = re.sub(r"[（(][^）)]*[）)]", "", text).strip()
    text = re.sub(r"\s+", " ", text)
    return text[:40]


def normalize_kind(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    if any(k in text for k in ("inner", "内心", "独白", "心声", "os", "mouth")):
        return "inner"
    if any(k in text for k in ("voiceover", "voice-over", "画外", "旁白", "解说", "narrat")):
        return "voiceover"
    if any(k in text for k in ("spoken", "dialogue", "对白", "开口", "台词")):
        return "spoken"
    return ""


def detect_kind(
    character: Any,
    parenthetical: Any = "",
    explicit: Any = "",
) -> str:
    kind = normalize_kind(explicit)
    if kind:
        return kind
    name = clean_character(character)
    if name in VOICEOVER_NAMES:
        return "voiceover"
    if name in ("内心OS", "内心", "OS"):
        return "inner"
    p = str(parenthetical or "").strip()
    if any(k in p for k in _INNER_WORDS):
        return "inner"
    if any(k in p for k in _VOICEOVER_WORDS):
        return "voiceover"
    return "spoken"


def format_line(character: Any, text: Any, kind: str = "spoken") -> str:
    name = clean_character(character) or "角色"
    content = str(text or "").strip()
    kind = normalize_kind(kind) or "spoken"
    if kind == "inner":
        return f"{name}（内心OS）：{content}"
    if kind == "voiceover":
        if name in VOICEOVER_NAMES:
            return f"{name}：{content}"
        return f"{name}（画外音）：{content}"
    return f"{name}：{content}"


def parse_line(part: str) -> dict[str, str] | None:
    raw = str(part or "").strip().strip("“”\"'「」")
    if not raw:
        return None
    m = re.match(r"^([^：:]{1,40})[：:]\s*(.+)$", raw)
    if not m:
        return None
    prefix = m.group(1).strip()
    content = m.group(2).strip()
    if not content:
        return None
    paren = ""
    pm = re.search(r"[（(]([^）)]*)[）)]", prefix)
    if pm:
        paren = pm.group(1)
    character = clean_character(prefix)
    kind = detect_kind(character, paren)
    return {"character": character, "text": content, "kind": kind, "parenthetical": paren}


def parse_dialogue_text(text: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for part in re.split(r"\n+|\s/\s", str(text or "").strip()):
        item = parse_line(part)
        if item:
            out.append(item)
    return out


def dialogue_kind_from_scene_item(item: Any) -> str:
    if not isinstance(item, dict):
        return "spoken"
    return detect_kind(
        item.get("character") or item.get("speaker") or item.get("人物") or "",
        item.get("parenthetical") or item.get("emotion") or item.get("提示") or "",
        item.get("kind") or item.get("mode") or item.get("type") or "",
    )
