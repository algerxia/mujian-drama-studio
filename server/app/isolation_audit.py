"""数据隔离巡检：小说库（向量/关系）、项目/剧本库（关系数据/图谱素材）。

运行方式：
    python -m app.isolation_audit
"""
from __future__ import annotations

import json
from typing import Any

from sqlalchemy import text

from . import graph, vector
from .db import SessionLocal
from .models import Novel

QG = r"""
SELECT
  (SELECT count(*) FROM scenes s JOIN episodes e ON e.id = s.episode_id
    WHERE s.project_id <> e.project_id) AS scene_episode_project,
  (SELECT count(*) FROM shots sh JOIN episodes e ON e.id = sh.episode_id
    WHERE sh.project_id <> e.project_id) AS shot_episode_project,
  (SELECT count(*) FROM shots sh JOIN scenes s ON s.id = sh.scene_id
    WHERE sh.project_id <> s.project_id) AS shot_scene_project,
  (SELECT count(*) FROM shots sh JOIN scenes s ON s.id = sh.scene_id
    WHERE sh.episode_id <> s.episode_id) AS shot_scene_episode,
  (SELECT count(*) FROM story_assets a JOIN projects p ON p.id = a.project_id
    WHERE a.novel_id IS NOT NULL AND a.novel_id <> '' AND a.novel_id <> p.novel_id) AS asset_project_novel,
  (SELECT count(*) FROM story_assets a JOIN entities en ON en.id = a.entity_id
    WHERE a.entity_id IS NOT NULL AND a.entity_id <> '' AND en.novel_id <> a.novel_id) AS asset_entity_novel,
  (SELECT count(*) FROM story_assets a JOIN episodes e ON e.id = a.episode_id
    WHERE a.episode_id IS NOT NULL AND a.episode_id <> '' AND e.project_id <> a.project_id) AS asset_episode_project,
  (SELECT count(*) FROM media_assets ma JOIN episodes e ON e.id = ma.episode_id
    WHERE ma.episode_id IS NOT NULL AND ma.episode_id <> '' AND ma.project_id <> '' AND ma.project_id <> e.project_id) AS media_episode_project,
  (SELECT count(*) FROM media_assets ma JOIN shots sh ON sh.id = ma.shot_id
    WHERE ma.shot_id IS NOT NULL AND ma.shot_id <> '' AND ma.project_id <> '' AND ma.project_id <> sh.project_id) AS media_shot_project,
  (SELECT count(*) FROM jobs j JOIN projects p ON p.id = j.project_id
    WHERE j.project_id IS NOT NULL AND j.project_id <> '' AND j.novel_id IS NOT NULL AND j.novel_id <> '' AND j.novel_id <> p.novel_id) AS job_project_novel
"""


def _qdrant_audit() -> dict[str, Any]:
    """检查 Qdrant 是否每本小说一个 collection，且 payload 不串库。"""
    db = SessionLocal()
    try:
        novels = db.execute(text("SELECT id, title FROM novels ORDER BY created_at")).mappings().all()
        chunk_rows = {
            r["novel_id"]: int(r["c"])
            for r in db.execute(text("SELECT novel_id, count(*) c FROM chunks GROUP BY novel_id")).mappings().all()
        }
    finally:
        db.close()
    c = vector.get_client()
    legacy = vector.legacy_collection_name()
    legacy_exists = False
    try:
        legacy_exists = c.collection_exists(legacy)
    except Exception:
        pass
    collection_names = []
    try:
        collection_names = [x.name for x in c.get_collections().collections]
    except Exception:
        pass

    libraries: list[dict[str, Any]] = []
    issues: list[str] = []
    known: set[str] = set()
    for row in novels:
        nid = row["id"]
        known.add(vector.collection_name(nid))
        name = vector.collection_name(nid)
        exists = name in collection_names or _safe_collection_exists(c, name)
        count = 0
        bad_payload = 0
        missing_payload = 0
        if exists:
            try:
                count = int(c.count(name).count)
            except Exception:
                count = 0
            offset = None
            while True:
                records, offset = c.scroll(
                    collection_name=name, limit=256, offset=offset, with_payload=True, with_vectors=False
                )
                if not records:
                    break
                for rec in records:
                    nv = (rec.payload or {}).get("novel_id")
                    if not nv:
                        missing_payload += 1
                    elif str(nv) != str(nid):
                        bad_payload += 1
                if offset is None:
                    break
        expected = chunk_rows.get(nid, 0)
        if exists and bad_payload:
            issues.append(f"Qdrant《{row['title']}》collection 中有 {bad_payload} 个点的 novel_id 不属于该书")
        if exists and missing_payload:
            issues.append(f"Qdrant《{row['title']}》collection 中有 {missing_payload} 个点缺少 novel_id")
        if not exists and expected:
            issues.append(f"Qdrant《{row['title']}》缺少专属 collection（应有 {expected} 个分块）")
        libraries.append(
            {
                "novel_id": nid,
                "title": row["title"],
                "collection": name,
                "exists": exists,
                "vector_points": count,
                "chunk_rows": expected,
                "bad_payload": bad_payload,
                "missing_payload": missing_payload,
            }
        )
    orphan = sorted(x for x in collection_names if x.startswith(vector.collection_name("").rstrip("_")) and x != legacy and x not in known)
    if legacy_exists:
        issues.append(f"仍存在旧共享 collection `{legacy}`，需要完成一次性迁移并删除")
    if orphan:
        issues.append(f"存在无对应小说的孤立 collection：{', '.join(orphan[:8])}")
    return {
        "legacy_collection": legacy,
        "legacy_exists": legacy_exists,
        "collections": collection_names,
        "orphan_collections": orphan,
        "libraries": libraries,
        "issues": issues,
    }


def _safe_collection_exists(c: Any, name: str) -> bool:
    try:
        return bool(c.collection_exists(name))
    except Exception:
        return False


def _graph_audit() -> dict[str, Any]:
    checks = {
        "nodes_without_novel_scope": (
            "MATCH (n) WHERE n.novelId IS NULL AND ANY(l IN labels(n) "
            "WHERE l IN ['Novel','Chapter','Entity','Event','Project','Asset']) RETURN count(n) AS c"
        ),
        "cross_novel_edges": (
            "MATCH (a)-[r]->(b) WHERE a.novelId IS NOT NULL AND b.novelId IS NOT NULL "
            "AND a.novelId <> b.novelId RETURN count(r) AS c"
        ),
        "project_novel_mismatch": (
            "MATCH (n:Novel)-[:HAS_PROJECT]->(p:Project) "
            "WHERE p.novelId IS NULL OR p.novelId <> n.id RETURN count(p) AS c"
        ),
        "asset_project_novel_mismatch": (
            "MATCH (p:Project)-[:HAS_ASSET]->(a:Asset) "
            "WHERE a.novelId IS NULL OR p.novelId IS NULL OR a.novelId <> p.novelId RETURN count(a) AS c"
        ),
        "entity_asset_novel_mismatch": (
            "MATCH (e:Entity)-[r:HAS_ASSET]->(a:Asset) "
            "WHERE e.novelId IS NULL OR a.novelId IS NULL OR e.novelId <> a.novelId RETURN count(r) AS c"
        ),
    }
    out: dict[str, Any] = {}
    with graph.get_driver().session() as s:
        for key, q in checks.items():
            out[key] = int(s.run(q).single()["c"])
    issues = [f"Neo4j: {k}={v}" for k, v in out.items() if v]
    return {"checks": out, "issues": issues}


def _postgres_audit() -> dict[str, Any]:
    db = SessionLocal()
    try:
        row = db.execute(text(QG)).mappings().first() or {}
    finally:
        db.close()
    checks = {k: int(v or 0) for k, v in dict(row).items()}
    issues = [f"PostgreSQL: {k}={v}" for k, v in checks.items() if v]
    return {"checks": checks, "issues": issues}


def audit() -> dict[str, Any]:
    q = _qdrant_audit()
    g = _graph_audit()
    p = _postgres_audit()
    issues = list(q["issues"]) + list(g["issues"]) + list(p["issues"])
    return {
        "ok": not issues,
        "summary": "所有小说与剧本数据均在各自库/命名空间内" if not issues else "发现跨库引用，需要修复",
        "issues": issues,
        "qdrant": q,
        "neo4j": g,
        "postgres": p,
    }


if __name__ == "__main__":
    print(json.dumps(audit(), ensure_ascii=False, indent=2))
