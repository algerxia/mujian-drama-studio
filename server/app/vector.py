"""Qdrant 向量库封装：一本小说 = 一个独立 collection。

旧版本使用单个 `novel_chunks` collection，通过 payload.novel_id 过滤。
现在为每本小说创建 `novel_chunks__<novel_id>`，向量检索只访问该小说的 collection；
payload 中的 novel_id 仍作为第二道防线保留。
"""
from __future__ import annotations

import re
import uuid
from typing import Any

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    VectorParams,
)

from .config import get_settings

_NAMESPACE = uuid.UUID("7c1d6b54-3f5f-4f0b-9ab8-2f0d6c9e8b11")


def point_id(chunk_id: str) -> str:
    """Qdrant 只接受 UUID / 整数作为 point id。"""
    try:
        return str(uuid.UUID(chunk_id))
    except Exception:
        return str(uuid.uuid5(_NAMESPACE, chunk_id))


def get_client(runtime: dict | None = None) -> QdrantClient:
    s = get_settings()
    url = (runtime or {}).get("qdrant_url") or s.qdrant_url
    return QdrantClient(url=url, api_key=s.qdrant_api_key or None, timeout=30.0)


def legacy_collection_name() -> str:
    return get_settings().qdrant_collection


def collection_name(novel_id: str | None = None) -> str:
    """小说专属 collection 名；novel_id 为空时返回旧的共享 collection 名。"""
    base = get_settings().qdrant_collection
    if not novel_id:
        return base
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", str(novel_id)).strip("_") or "unknown"
    return f"{base}__{safe}"[:255]


def ensure_collection(
    client: QdrantClient | None = None,
    dim: int | None = None,
    novel_id: str | None = None,
) -> str:
    s = get_settings()
    c = client or get_client()
    name = collection_name(novel_id)
    dim = dim or s.embedding_dim
    exists = False
    try:
        exists = c.collection_exists(name)
    except Exception:
        exists = False
    if exists:
        try:
            info = c.get_collection(name)
            size = info.config.params.vectors.size  # type: ignore[union-attr]
        except Exception:
            size = dim
        if size != dim:
            c.delete_collection(name)
            exists = False
    if not exists:
        c.create_collection(collection_name=name, vectors_config=VectorParams(size=dim, distance=Distance.COSINE))
    return name


def upsert_chunks(points: list[dict[str, Any]]) -> int:
    """按 payload.novel_id 分组写入各自的小说 collection。

    点对象必须带 novel_id；不允许匿名点写入共享库，避免跨小说污染。
    """
    if not points:
        return 0
    groups: dict[str, list[dict[str, Any]]] = {}
    for p in points:
        novel_id = str((p.get("payload") or {}).get("novel_id") or "").strip()
        if not novel_id:
            raise ValueError("向量点缺少 novel_id，拒绝写入")
        groups.setdefault(novel_id, []).append(p)
    c = get_client()
    total = 0
    for novel_id, group in groups.items():
        name = ensure_collection(c, novel_id=novel_id)
        structs = [
            PointStruct(id=point_id(p["id"]), vector=p["vector"], payload=p.get("payload", {}))
            for p in group
        ]
        c.upsert(collection_name=name, points=structs, wait=True)
        total += len(structs)
    return total


def search_chunks(novel_id: str, vector: list[float], limit: int = 6) -> list[dict[str, Any]]:
    """只在指定小说的 collection 内检索；payload 过滤是第二道防线。"""
    c = get_client()
    name = ensure_collection(c, novel_id=novel_id)
    flt = Filter(must=[FieldCondition(key="novel_id", match=MatchValue(value=novel_id))])
    try:
        res = c.query_points(collection_name=name, query=vector, query_filter=flt, limit=limit, with_payload=True)
        points = res.points
    except Exception:
        points = c.search(collection_name=name, query_vector=vector, query_filter=flt, limit=limit, with_payload=True)
    out: list[dict[str, Any]] = []
    for p in points:
        payload = p.payload or {}
        # 即使 collection 被错误写入，也绝不把其他小说的片段带回检索结果
        if str(payload.get("novel_id") or "") != str(novel_id):
            continue
        out.append(
            {
                "chunk_id": payload.get("chunk_id", ""),
                "chapter_id": payload.get("chapter_id", ""),
                "chapter_index": payload.get("chapter_index", 0),
                "chapter_title": payload.get("chapter_title", ""),
                "text": payload.get("text", ""),
                "score": float(p.score),
            }
        )
    return out


def delete_novel(novel_id: str) -> None:
    """删除该小说的专属 collection，并清理旧共享 collection 里属于它的点。"""
    c = get_client()
    # 新库
    name = collection_name(novel_id)
    try:
        if c.collection_exists(name):
            c.delete_collection(name)
    except Exception:
        pass
    # 旧版本升级前的共享库残留
    legacy = legacy_collection_name()
    if legacy != name:
        try:
            if c.collection_exists(legacy):
                flt = Filter(must=[FieldCondition(key="novel_id", match=MatchValue(value=novel_id))])
                c.delete(collection_name=legacy, points_selector=FilterSelector(filter=flt), wait=True)
        except Exception:
            pass


def migrate_legacy_collection(delete_legacy: bool = False) -> dict[str, Any]:
    """把旧共享 collection 的向量按 novel_id 搬到各小说 collection。

    只搬运已有向量，不重新调用 embedding；迁移后默认保留旧 collection 供核对，
    确认数据完整后再传 delete_legacy=True 清理。
    """
    c = get_client()
    legacy = legacy_collection_name()
    if not c.collection_exists(legacy):
        return {"status": "no_legacy_collection", "migrated": 0, "skipped": 0}
    info = c.get_collection(legacy)
    dim = int(info.config.params.vectors.size)  # type: ignore[union-attr]
    migrated = 0
    skipped = 0
    by_novel: dict[str, int] = {}
    offset = None
    while True:
        records, offset = c.scroll(
            collection_name=legacy,
            limit=256,
            offset=offset,
            with_payload=True,
            with_vectors=True,
        )
        if not records:
            break
        groups: dict[str, list[Any]] = {}
        for rec in records:
            payload = rec.payload or {}
            nid = str(payload.get("novel_id") or "").strip()
            if not nid:
                skipped += 1
                continue
            groups.setdefault(nid, []).append(rec)
        for nid, recs in groups.items():
            name = ensure_collection(c, dim=dim, novel_id=nid)
            structs = [
                PointStruct(id=rec.id, vector=rec.vector, payload=rec.payload or {})
                for rec in recs
            ]
            c.upsert(collection_name=name, points=structs, wait=True)
            migrated += len(structs)
            by_novel[nid] = by_novel.get(nid, 0) + len(structs)
        if offset is None:
            break
    if delete_legacy and skipped == 0:
        try:
            c.delete_collection(legacy)
        except Exception:
            pass
    return {
        "status": "ok",
        "legacy_collection": legacy,
        "migrated": migrated,
        "skipped": skipped,
        "by_novel": by_novel,
        "legacy_deleted": bool(delete_legacy and skipped == 0),
    }


def check_health() -> dict:
    try:
        c = get_client()
        c.get_collections()
        return {"ok": True, "url": get_settings().qdrant_url}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "url": get_settings().qdrant_url, "error": str(exc)}


if __name__ == "__main__":
    import json
    import sys

    # 一次性迁移入口：把旧共享 collection 拆成每本小说一个 collection
    # 用法：python -m app.vector [--delete-legacy]
    result = migrate_legacy_collection(delete_legacy="--delete-legacy" in sys.argv[1:])
    print(json.dumps(result, ensure_ascii=False, indent=2))
