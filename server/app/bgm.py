"""短剧背景音乐库（本地文件 + library.json 索引）。

音乐包来源：用户下载的 Bilibili「短剧bgm分类合集」（BV15FWs6XE4W，UP主 CiCi宝藏音乐）。
平台只做本地试听、按集选择和成片混音；商用/公开发行前需要自行取得版权授权。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .config import get_settings

_CACHE: tuple[float, dict[str, Any]] | None = None


def library_path() -> Path:
    return get_settings().data_path / "bgm" / "library.json"


def load_library() -> dict[str, Any]:
    """读取 BGM 索引；文件不存在时返回空库，不阻塞平台启动。"""
    global _CACHE
    path = library_path()
    if not path.exists():
        return {"source": {}, "categories": [], "tracks": []}
    try:
        mtime = path.stat().st_mtime
    except OSError:
        mtime = 0.0
    if _CACHE and _CACHE[0] == mtime:
        return _CACHE[1]
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        data = {"source": {}, "categories": [], "tracks": []}
    tracks = data.get("tracks") if isinstance(data.get("tracks"), list) else []
    cats = data.get("categories") if isinstance(data.get("categories"), list) else []
    # 清理每首曲目的私有字段，补上可用 URL
    clean_tracks: list[dict[str, Any]] = []
    for t in tracks:
        if not isinstance(t, dict) or not t.get("id"):
            continue
        item = {k: t.get(k) for k in ("id", "title", "category", "duration", "url", "source_url", "page") if t.get(k) is not None}
        item["title"] = str(item.get("title") or "")
        item["category"] = str(item.get("category") or "")
        item["duration"] = int(item.get("duration") or 0)
        item["url"] = f"/api/bgm/{item['id']}/audio"
        clean_tracks.append(item)
    data = {
        "source": data.get("source") if isinstance(data.get("source"), dict) else {},
        "categories": [str(c) for c in cats],
        "tracks": clean_tracks,
        "count": len(clean_tracks),
    }
    _CACHE = (mtime, data)
    return data


def track_by_id(track_id: str) -> dict[str, Any] | None:
    tid = str(track_id or "").strip()
    if not tid:
        return None
    for t in load_library().get("tracks", []):
        if t.get("id") == tid:
            return t
    return None


def track_audio_path(track_id: str) -> Path | None:
    """只允许读取 library.json 中登记的曲目，避免路径穿越。"""
    tid = str(track_id or "").strip()
    if not tid:
        return None
    path = library_path()
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    for t in raw.get("tracks", []):
        if isinstance(t, dict) and t.get("id") == tid:
            rel = str(t.get("file") or "").strip()
            if not rel:
                return None
            base = (get_settings().data_path / "bgm").resolve()
            candidate = (base / rel).resolve()
            if base not in candidate.parents and candidate != base:
                return None
            return candidate if candidate.exists() else None
    return None
