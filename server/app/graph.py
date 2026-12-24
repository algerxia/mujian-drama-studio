"""Neo4j 图数据库封装：一部小说 = 一个世界网络。"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from neo4j import GraphDatabase

from .config import get_settings
from .drama_tags import classify_event, classify_relation

_driver = None

LABEL_MAP = {
    "character": "Character",
    "location": "Location",
    "time": "Time",
    "organization": "Organization",
    "item": "Item",
    "faction": "Faction",
    "other": "Other",
}


def get_driver():
    global _driver
    if _driver is None:
        s = get_settings()
        _driver = GraphDatabase.driver(s.neo4j_uri, auth=(s.neo4j_user, s.neo4j_password))
    return _driver


def check_health() -> dict:
    try:
        get_driver().verify_connectivity()
        return {"ok": True, "uri": get_settings().neo4j_uri}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "uri": get_settings().neo4j_uri, "error": str(exc)}


def delete_novel(novel_id: str) -> None:
    try:
        with get_driver().session() as session:
            session.run("MATCH (n:Novel {id: $nid}) DETACH DELETE n", nid=novel_id)
            session.run("MATCH (x {novelId: $nid}) DETACH DELETE x", nid=novel_id)
    except Exception:
        pass


def clear_world(novel_id: str) -> None:
    """删除某本小说的全部章节/实体/事件节点，保留 Novel 节点（随后会重写）。"""
    with get_driver().session() as session:
        for lbl in ("Chapter", "Entity", "Event"):
            session.run(f"MATCH (x:{lbl} {{novelId: $nid}}) DETACH DELETE x", nid=novel_id)
        session.run("MATCH (n:Novel {id: $nid}) DETACH DELETE n", nid=novel_id)


def write_chapter_graph(
    *,
    novel_id: str,
    novel_title: str,
    chapter_id: str,
    chapter_index: int,
    chapter_title: str,
    entities: list[dict[str, Any]],
    chapter_entity_ids: list[str],
    relations: list[dict[str, Any]],
    events: list[dict[str, Any]],
) -> None:
    driver = get_driver()
    with driver.session() as s:
        s.run(
            "MERGE (n:Novel {id: $nid}) SET n.title = $title, n.novelId = $nid",
            nid=novel_id,
            title=novel_title,
        )
        s.run(
            "MATCH (n:Novel {id: $nid}) "
            "MERGE (c:Chapter {id: $cid, novelId: $nid}) "
            "SET c.index = $idx, c.title = $ctitle "
            "MERGE (n)-[:HAS_CHAPTER]->(c)",
            nid=novel_id,
            cid=chapter_id,
            idx=chapter_index,
            ctitle=chapter_title,
        )
        for e in entities:
            label = LABEL_MAP.get(e.get("type", "other"), "Other")
            s.run(
                f"MERGE (x:Entity:`{label}` {{id: $eid, novelId: $nid}}) "
                "SET x.name = $name, x.type = $type, "
                "x.description = $desc, x.aliases = $aliases, x.importance = $imp, "
                "x.firstChapter = $first, x.lastChapter = $last "
                "WITH x MATCH (n:Novel {id: $nid}) MERGE (n)-[:HAS_ENTITY]->(x)",
                nid=novel_id,
                eid=e["id"],
                name=e.get("name", ""),
                type=e.get("type", "other"),
                desc=e.get("description", ""),
                aliases=e.get("aliases", []),
                imp=int(e.get("importance", 3) or 3),
                first=int(e.get("first_chapter", chapter_index) or chapter_index),
                last=int(e.get("last_chapter", chapter_index) or chapter_index),
            )
        for eid in chapter_entity_ids:
            s.run(
                "MATCH (x:Entity {id: $eid, novelId: $nid}), (c:Chapter {id: $cid, novelId: $nid}) "
                "MERGE (x)-[r:APPEARS_IN]->(c) SET r.novelId = $nid",
                eid=eid,
                cid=chapter_id,
                nid=novel_id,
            )
        for r in relations:
            if not r.get("source_id") or not r.get("target_id"):
                continue
            s.run(
                "MATCH (a:Entity {id: $a, novelId: $nid}), (b:Entity {id: $b, novelId: $nid}) "
                "MERGE (a)-[rel:RELATES_TO {novelId: $nid, type: $type}]->(b) "
                "SET rel.description = $desc",
                a=r["source_id"],
                b=r["target_id"],
                nid=novel_id,
                type=r.get("type", "相关"),
                desc=r.get("description", ""),
            )
        for ev in events:
            s.run(
                "MATCH (n:Novel {id: $nid}), (c:Chapter {id: $cid, novelId: $nid}) "
                "MERGE (ev:Event {id: $evid, novelId: $nid}) "
                "SET ev.title = $title, ev.summary = $summary, "
                "ev.chapterIndex = $ch, ev.orderIndex = $ord, ev.locationName = $loc, ev.timeLabel = $time "
                "MERGE (n)-[:HAS_EVENT]->(ev) MERGE (ev)-[ic:IN_CHAPTER]->(c) SET ic.novelId = $nid",
                nid=novel_id,
                cid=chapter_id,
                evid=ev["id"],
                title=ev.get("title", ""),
                summary=ev.get("summary", ""),
                ch=chapter_index,
                ord=int(ev.get("order_index", 0) or 0),
                loc=ev.get("location", ""),
                time=ev.get("time_label", ""),
            )
            if ev.get("location_id"):
                s.run(
                    "MATCH (ev:Event {id: $evid, novelId: $nid}), (loc:Entity {id: $lid, novelId: $nid}) "
                    "MERGE (ev)-[r:OCCURS_AT]->(loc) SET r.novelId = $nid",
                    evid=ev["id"],
                    lid=ev["location_id"],
                    nid=novel_id,
                )
            if ev.get("time_id"):
                s.run(
                    "MATCH (ev:Event {id: $evid, novelId: $nid}), (t:Entity {id: $tid, novelId: $nid}) "
                    "MERGE (ev)-[r:OCCURS_DURING]->(t) SET r.novelId = $nid",
                    evid=ev["id"],
                    tid=ev["time_id"],
                    nid=novel_id,
                )
            for pid in ev.get("participant_ids", []):
                s.run(
                    "MATCH (ev:Event {id: $evid, novelId: $nid}), (p:Entity {id: $pid, novelId: $nid}) "
                    "MERGE (p)-[r:PARTICIPATES_IN]->(ev) SET r.novelId = $nid",
                    evid=ev["id"],
                    pid=pid,
                    nid=novel_id,
                )


def set_event_participants(novel_id: str, event_id: str, names: list[str]) -> None:
    """按真实角色名重写事件的参与边（用于指代消解后的纠正）。"""
    with get_driver().session() as s:
        s.run(
            "MATCH (ev:Event {id: $evid, novelId: $nid})<-[r:PARTICIPATES_IN]-() DELETE r",
            evid=event_id,
            nid=novel_id,
        )
        for name in names:
            s.run(
                "MATCH (ev:Event {id: $evid, novelId: $nid}), (p:Entity {novelId: $nid, name: $name}) "
                "MERGE (p)-[r:PARTICIPATES_IN]->(ev) SET r.novelId = $nid",
                evid=event_id,
                name=name,
                nid=novel_id,
            )


def rebind_entity(novel_id: str, old_id: str, new_id: str, event_ids: list[str] | None = None) -> None:
    """把指代角色的事件参与边改挂到真实角色，并删除指代节点。"""
    if not old_id or not new_id or old_id == new_id:
        return
    with get_driver().session() as s:
        for evid in event_ids or []:
            s.run(
                "MATCH (ev:Event {id: $evid, novelId: $nid}), (p:Entity {id: $pid, novelId: $nid}) "
                "MERGE (p)-[r:PARTICIPATES_IN]->(ev) SET r.novelId = $nid",
                evid=evid,
                pid=new_id,
                nid=novel_id,
            )
        # 旧指代节点上的关系尽量转移到真实角色
        s.run(
            "MATCH (old:Entity {id: $old, novelId: $nid})-[r:RELATES_TO]->(b:Entity {novelId: $nid}) "
            "MATCH (p:Entity {id: $new, novelId: $nid}) "
            "MERGE (p)-[r2:RELATES_TO {novelId: $nid, type: r.type}]->(b) SET r2.description = r.description",
            old=old_id, new=new_id, nid=novel_id,
        )
        s.run(
            "MATCH (a:Entity {novelId: $nid})-[r:RELATES_TO]->(old:Entity {id: $old, novelId: $nid}) "
            "MATCH (p:Entity {id: $new, novelId: $nid}) "
            "MERGE (a)-[r2:RELATES_TO {novelId: $nid, type: r.type}]->(p) SET r2.description = r.description",
            old=old_id, new=new_id, nid=novel_id,
        )
        s.run(
            "MATCH (old:Entity {id: $old, novelId: $nid}) DETACH DELETE old",
            old=old_id,
            nid=novel_id,
        )


def upsert_project_assets(
    project_id: str,
    project_title: str,
    novel_id: str,
    assets: list[dict[str, Any]],
) -> None:
    """把项目的素材库（角色/场景/道具设定图）挂到图数据库：
    Novel -> Project -> Asset，并把 Entity 实体与对应 Asset 相连，实体节点写回当前选用的图片地址。
    """
    now = datetime.now(timezone.utc).isoformat()
    driver = get_driver()
    with driver.session() as s:
        s.run(
            "MERGE (p:Project {id: $pid}) "
            "SET p.title = $title, p.novelId = $nid, p.updatedAt = $ts",
            pid=project_id,
            title=project_title or "",
            nid=novel_id,
            ts=now,
        )
        s.run(
            "MATCH (n:Novel {id: $nid}), (p:Project {id: $pid}) "
            "MERGE (n)-[:HAS_PROJECT]->(p)",
            nid=novel_id,
            pid=project_id,
        )
        for a in assets:
            details = a.get("details") or {}
            images = a.get("images") or []
            s.run(
                "MERGE (a:Asset {id: $aid}) "
                "SET a.name = $name, a.type = $type, a.projectId = $pid, a.novelId = $nid, "
                "a.entityId = $eid, a.imageUrl = $url, a.status = $status, "
                "a.updatedAt = $ts, a.detailsJson = $details, a.imagesJson = $images, "
                "a.imageCount = $img_count "
                "WITH a MATCH (p:Project {id: $pid}) MERGE (p)-[:HAS_ASSET]->(a)",
                aid=a["id"],
                name=a.get("name", ""),
                type=a.get("type", ""),
                pid=project_id,
                nid=novel_id,
                eid=a.get("entity_id", ""),
                url=a.get("image_url", ""),
                status=a.get("status", ""),
                ts=now,
                details=json.dumps(details, ensure_ascii=False)[:20000],
                images=json.dumps(images, ensure_ascii=False)[:20000],
                img_count=len(images),
            )
            if a.get("entity_id"):
                s.run(
                    "MATCH (e:Entity {id: $eid, novelId: $nid}), (a:Asset {id: $aid, novelId: $nid}) "
                    "MERGE (e)-[r:HAS_ASSET {projectId: $pid}]->(a) "
                    "SET r.updatedAt = $ts, r.imageUrl = $url, "
                    "e.assetId = $aid, e.assetImageUrl = $url, e.assetStatus = $status, "
                    "e.assetProjectId = $pid, e.assetType = $type, e.assetName = $name, "
                    "e.assetUpdatedAt = $ts",
                    eid=a["entity_id"],
                    aid=a["id"],
                    pid=project_id,
                    ts=now,
                    url=a.get("image_url", ""),
                    status=a.get("status", ""),
                    type=a.get("type", ""),
                    name=a.get("name", ""),
                )


def get_project_assets_graph(project_id: str) -> list[dict[str, Any]]:
    """读取项目素材在图数据库中的挂靠情况。"""
    with get_driver().session() as s:
        rows = s.run(
            "MATCH (p:Project {id: $pid})-[:HAS_ASSET]->(a:Asset) "
            "OPTIONAL MATCH (e:Entity)-[:HAS_ASSET {projectId: $pid}]->(a) "
            "WHERE e IS NULL OR (p.novelId IS NOT NULL AND e.novelId = p.novelId) "
            "RETURN a.id AS id, a.name AS name, a.type AS type, a.imageUrl AS image_url, "
            "a.status AS status, e.id AS entity_id "
            "ORDER BY a.type, a.name",
            pid=project_id,
        ).data()
    return rows


def link_timeline(novel_id: str, event_ids: list[str]) -> None:
    """按顺序给事件建立 NEXT 链。"""
    if len(event_ids) < 2:
        return
    with get_driver().session() as s:
        for a, b in zip(event_ids, event_ids[1:]):
            s.run(
                "MATCH (a:Event {id: $a, novelId: $nid}), (b:Event {id: $b, novelId: $nid}) "
                "MERGE (a)-[r:NEXT]->(b) SET r.novelId = $nid",
                a=a,
                b=b,
                nid=novel_id,
            )


def get_graph(novel_id: str, limit: int = 250) -> dict[str, Any]:
    with get_driver().session() as s:
        ent_rows = s.run(
            "MATCH (e:Entity {novelId: $nid}) "
            "RETURN e.id AS id, e.name AS name, e.type AS type, e.description AS description, "
            "e.importance AS importance, e.firstChapter AS first_chapter, "
            "coalesce(e.assetImageUrl, '') AS image_url, coalesce(e.assetId, '') AS asset_id "
            "ORDER BY e.importance DESC LIMIT $limit",
            nid=novel_id,
            limit=limit,
        ).data()
        ev_rows = s.run(
            "MATCH (ev:Event {novelId: $nid}) "
            "RETURN ev.id AS id, ev.title AS title, ev.summary AS summary, "
            "ev.chapterIndex AS chapter_index, ev.orderIndex AS order_index, "
            "ev.locationName AS location, ev.timeLabel AS time_label "
            "ORDER BY ev.chapterIndex, ev.orderIndex LIMIT $limit",
            nid=novel_id,
            limit=limit,
        ).data()
        rel_rows = s.run(
            "MATCH (a:Entity {novelId: $nid})-[r:RELATES_TO {novelId: $nid}]->(b:Entity {novelId: $nid}) "
            "RETURN a.id AS source, b.id AS target, r.type AS type, r.description AS description",
            nid=novel_id,
        ).data()
        ev_edges = s.run(
            "MATCH (ev:Event {novelId: $nid})-[r:PARTICIPATES_IN|OCCURS_AT|OCCURS_DURING]->(x:Entity {novelId: $nid}) "
            "RETURN ev.id AS source, x.id AS target, type(r) AS type, '' AS description",
            nid=novel_id,
        ).data()
    nodes: list[dict[str, Any]] = []
    for r in ent_rows:
        nodes.append(
            {
                "id": r["id"],
                "name": r.get("name") or "",
                "type": r.get("type") or "other",
                "description": r.get("description") or "",
                "importance": r.get("importance") or 3,
                "first_chapter": r.get("first_chapter") or 0,
                "image_url": r.get("image_url") or "",
                "asset_id": r.get("asset_id") or "",
            }
        )
    event_meta: dict[str, dict[str, Any]] = {}
    for r in ev_rows:
        meta = classify_event(r.get("title") or "", r.get("summary") or "")
        event_meta[r["id"]] = meta
        nodes.append(
            {
                "id": r["id"],
                "name": r.get("title") or "事件",
                "type": "event",
                "description": r.get("summary") or "",
                "importance": 4,
                "first_chapter": r.get("chapter_index") or 0,
                "chapter_index": r.get("chapter_index") or 0,
                "location": r.get("location") or "",
                "time_label": r.get("time_label") or "",
                **meta,
            }
        )
    node_ids = {n["id"] for n in nodes}
    edges: list[dict[str, Any]] = []
    for r in rel_rows:
        if r["source"] in node_ids and r["target"] in node_ids:
            meta = classify_relation(r.get("type") or "", r.get("description") or "")
            edges.append(
                {
                    "source": r["source"],
                    "target": r["target"],
                    "type": r.get("type") or "相关",
                    "description": r.get("description") or "",
                    **meta,
                }
            )
    for r in ev_edges:
        if r["source"] in node_ids and r["target"] in node_ids:
            meta = event_meta.get(r["source"]) or {"satisfaction_tag": "日常铺垫", "conflict_weight": 1}
            edges.append(
                {
                    "source": r["source"],
                    "target": r["target"],
                    "type": r.get("type") or "相关",
                    "description": r.get("description") or "",
                    **meta,
                }
            )
    return {"nodes": nodes, "edges": edges}


def get_entity_detail(novel_id: str, entity_id: str) -> dict[str, Any] | None:
    with get_driver().session() as s:
        row = s.run(
            "MATCH (e:Entity {id: $eid, novelId: $nid}) RETURN properties(e) AS p",
            eid=entity_id,
            nid=novel_id,
        ).single()
        if not row:
            return None
        props = row["p"]
        conns = s.run(
            "MATCH (e:Entity {id: $eid, novelId: $nid})-[r]-(x) WHERE x.novelId = $nid "
            "RETURN type(r) AS rel_type, coalesce(r.type, '') AS rtype, coalesce(r.description, '') AS rdesc, "
            "x.id AS xid, labels(x) AS xlabels, coalesce(x.name, x.title, '') AS xname, "
            "coalesce(x.description, x.summary, '') AS xdesc",
            eid=entity_id,
            nid=novel_id,
        ).data()
    connections = []
    for c in conns:
        xlab = [l for l in c.get("xlabels", []) if l not in ("Entity",)]
        connections.append(
            {
                "node_id": c.get("xid"),
                "name": c.get("xname"),
                "type": (xlab[0].lower() if xlab else "other"),
                "labels": c.get("xlabels", []),
                "relation": c.get("rtype") or c.get("rel_type"),
                "description": c.get("rdesc") or c.get("xdesc") or "",
                **classify_relation(
                    c.get("rtype") or c.get("rel_type") or "",
                    c.get("rdesc") or c.get("xdesc") or "",
                ),
            }
        )
    return {"entity": props, "connections": connections}
