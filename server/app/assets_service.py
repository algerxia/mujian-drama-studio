"""从剧本同步素材设定（角色 / 场景 / 道具），并读取素材库。"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import graph
from .appearance import ensure_appearance
from .models import Entity, Episode, Project, Scene, Shot, StoryAsset
from .pronouns import is_pronoun_name
from .utils import new_id

TYPE_ORDER = {"character": 0, "location": 1, "prop": 2}


def _norm(s: Any) -> str:
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", str(s or ""))


def _clean_name(s: Any) -> str:
    name = re.sub(r"[（(]\s*[）)]", "", str(s or ""))
    name = re.sub(r"[（(][^）)]*[）)]", "", name).strip()
    return name[:120]


def serialize_asset(a: StoryAsset) -> dict[str, Any]:
    return {
        "id": a.id,
        "project_id": a.project_id,
        "novel_id": a.novel_id,
        "episode_id": a.episode_id,
        "type": a.type,
        "name": a.name,
        "entity_id": a.entity_id,
        "description": a.description,
        "appearance": a.appearance or {},
        "prompt": a.prompt,
        "status": a.status,
        "image_url": a.image_url,
        "details": a.details or {},
        "created_at": a.created_at.isoformat() if a.created_at else "",
        "updated_at": a.updated_at.isoformat() if a.updated_at else "",
    }


def _entities(db: Session, novel_id: str) -> list[Entity]:
    return db.execute(select(Entity).where(Entity.novel_id == novel_id)).scalars().all()


def _match_entity(entities: list[Entity], name: str, type_: str) -> Entity | None:
    """先精确、再包含（去掉「的」等虚词后），在同类型实体里找最匹配的。"""
    n = _norm(name)
    if not n:
        return None
    same = [e for e in entities if e.type == type_]
    for e in same:
        if e.name == name:
            return e
    for e in same:
        en = _norm(e.name)
        if en and (en in n or n in en):
            return e
    # 场景名可能带「后巷旧仓库」而实体是「后巷的旧仓库」
    n2 = n.replace("的", "")
    for e in same:
        en = _norm(e.name).replace("的", "")
        if en and (en in n2 or n2 in en):
            return e
    # 角色/实体别名
    for e in entities:
        for a in (e.aliases or []):
            an = _norm(a)
            if an and (an == n or an in n or n in an):
                return e
    return None


def _item_keywords(name: str) -> list[str]:
    """道具实体名往往很长（如 刻'祈'字的铜印、蓝布封皮账册），提取可用于匹配的子串。"""
    raw = _norm(name)
    out = {raw}
    if len(raw) >= 2:
        out.add(raw[:2])
        out.add(raw[-2:])
    if "的" in raw:
        tail = raw.split("的")[-1]
        if len(tail) >= 2:
            out.add(tail)
    # 去掉常见修饰词后剩余部分
    for part in re.split(r"的|与|和", raw):
        if len(part) >= 2:
            out.add(part)
    return [x for x in out if len(x) >= 2]


def sync_episode_assets(db: Session, project: Project, episode: Episode | None = None) -> dict[str, int]:
    """根据某一集的剧本场景/镜头，识别需要的角色、场景、道具，并在项目素材库中创建/补齐。"""
    if episode is not None and episode.project_id != project.id:
        raise ValueError("分集不属于当前项目，拒绝跨剧本同步素材")
    scenes = db.execute(
        select(Scene).where(
            Scene.project_id == project.id,
            Scene.episode_id == (episode.id if episode else ""),
        ).order_by(Scene.no)
    ).scalars().all() if episode else db.execute(
        select(Scene).where(Scene.project_id == project.id).order_by(Scene.id)
    ).scalars().all()
    if not scenes:
        return {"character": 0, "location": 0, "prop": 0, "total": 0, "reused": 0}
    shots: list[Shot] = []
    for sc in scenes:
        shots.extend(
            db.execute(
                select(Shot).where(Shot.project_id == project.id, Shot.scene_id == sc.id)
            ).scalars().all()
        )
    entities = _entities(db, project.novel_id)

    texts: list[str] = []
    for sc in scenes:
        texts += [sc.title or "", sc.location or "", sc.action or "", sc.notes or ""]
        for d in (sc.dialogue or []):
            texts.append(str(d.get("text") or ""))
    for sh in shots:
        texts += [sh.description or "", sh.dialogue or "", sh.video_prompt or ""]
    episode_text = " ".join(texts)

    # ---------- 角色 ----------
    char_names: set[str] = set()
    for sc in scenes:
        for d in (sc.dialogue or []):
            n = _clean_name(d.get("character"))
            if n and n not in ("旁白", "画外音", "解说") and not is_pronoun_name(n):
                char_names.add(n)
    for sh in shots:
        for part in re.split(r"[\n]+|\s/\s", sh.dialogue or ""):
            m = re.match(r"^([^：:]{1,24})[：:]", part.strip())
            if m:
                n = _clean_name(m.group(1))
                if n and n not in ("旁白", "画外音", "解说") and not is_pronoun_name(n):
                    char_names.add(n)
    for e in entities:
        if e.type != "character" or is_pronoun_name(e.name):
            continue
        names = [e.name] + list(e.aliases or [])
        if any(n and n in episode_text for n in names):
            char_names.add(e.name)

    # ---------- 场景 ----------
    loc_names: set[str] = set()
    for sc in scenes:
        loc = _clean_name(sc.location)
        if loc and loc not in ("未知地点", "地点"):
            loc_names.add(loc)

    def _loc_covered(name: str) -> bool:
        n = _norm(name).replace("的", "")
        if not n:
            return True
        for x in loc_names:
            xn = _norm(x).replace("的", "")
            if xn and (xn in n or n in xn):
                return True
        return False

    for e in entities:
        if e.type == "location" and any(n and n in episode_text for n in [e.name] + list(e.aliases or [])):
            # 剧本场景名已覆盖（如 临安城 被 临安城青石板街 覆盖、后巷的旧仓库 被 后巷旧仓库 覆盖）就不重复建
            if not _loc_covered(e.name):
                loc_names.add(e.name)

    # ---------- 道具 ----------
    prop_names: set[str] = set()
    matched_items: list[Entity] = []
    for e in entities:
        if e.type != "item":
            continue
        names = [e.name] + list(e.aliases or [])
        kws = set()
        for n in names:
            kws.update(_item_keywords(n))
        # 只把「词」当命中条件（太短的不算）
        if any(k and k in episode_text for k in kws):
            matched_items.append(e)
    # 同一道具的短名/长名去重（如 铁盒 / 铁盒子、铜牌 / 烧焦的铜牌），保留更具体的那个
    matched_items.sort(key=lambda e: len(e.name), reverse=True)
    kept: list[Entity] = []
    for e in matched_items:
        en = _norm(e.name)
        if any(en and (en in _norm(k.name) or _norm(k.name) in en) for k in kept):
            continue
        kept.append(e)
    for e in kept:
        prop_names.add(e.name)

    existing_rows = db.execute(select(StoryAsset).where(StoryAsset.project_id == project.id)).scalars().all()
    existing = {(a.type, a.name): a for a in existing_rows}
    by_entity = {(a.type, a.entity_id): a for a in existing_rows if a.entity_id}
    by_norm = {(a.type, _norm(a.name)): a for a in existing_rows if _norm(a.name)}
    counts = {"character": 0, "location": 0, "prop": 0, "total": 0, "reused": 0}

    def ensure(type_: str, name: str, entity: Entity | None, fallback_desc: str = "") -> None:
        key = (type_, name)
        desc = ((entity.description if entity else "") or fallback_desc or "").strip()[:1000]
        app = ensure_appearance(entity) if (type_ == "character" and entity is not None) else {}
        a = existing.get(key)
        # 跨剧集复用：同项目里已有同一实体的素材，或名称变体（如“后巷旧仓库/后巷的旧仓库”）也直接复用
        if a is None and entity is not None:
            a = by_entity.get((type_, entity.id))
        if a is None:
            a = by_norm.get((type_, _norm(name)))
        if a is None:
            a = StoryAsset(
                id=new_id("ast"),
                project_id=project.id,
                novel_id=project.novel_id,
                episode_id=episode.id if episode else "",
                type=type_,
                name=name,
                entity_id=entity.id if entity else "",
                description=desc,
                appearance=app,
                status="pending",
                details={},
            )
            db.add(a)
            existing[key] = a
            if entity is not None:
                by_entity[(type_, entity.id)] = a
            if _norm(name):
                by_norm[(type_, _norm(name))] = a
            counts[type_] += 1
        else:
            counts["reused"] += 1
            existing.setdefault(key, a)
            if not a.description and desc:
                a.description = desc
            if app:
                a.appearance = app
            if not a.entity_id and entity is not None:
                a.entity_id = entity.id
            if episode is not None:
                a.episode_id = episode.id

    for name in sorted(char_names):
        if is_pronoun_name(name):
            continue
        ent = _match_entity(entities, name, "character")
        ensure("character", name, ent)
    for name in sorted(loc_names):
        ent = _match_entity(entities, name, "location")
        ensure("location", name, ent)
    for name in sorted(prop_names):
        ent = _match_entity(entities, name, "item")
        ensure("prop", name, ent)

    db.commit()
    counts["total"] = counts["character"] + counts["location"] + counts["prop"]
    counts["library_total"] = len(existing)
    return counts


def _collect_image_urls(obj: Any, out: set[str] | None = None) -> list[str]:
    """递归收集素材 details 中所有的 /media/ 或 http 图片地址（底模、服装、结构、场景、分镜等）。"""
    if out is None:
        out = set()
    if isinstance(obj, str):
        s = obj.strip()
        if s.startswith("/media/") or s.startswith("http://") or s.startswith("https://"):
            out.add(s)
    elif isinstance(obj, dict):
        for v in obj.values():
            _collect_image_urls(v, out)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            _collect_image_urls(v, out)
    return sorted(out)


def link_assets_to_stores(
    db: Session,
    project: Project,
    asset_ids: list[str] | None = None,
    only_ready: bool = True,
) -> dict[str, Any]:
    """把已生成的素材图片同时挂到普通数据库（Entity.attributes.asset_links）和 Neo4j（Project/Asset/Entity）。

    普通数据库里 StoryAsset 表保存素材本体；这里额外把引用写到对应 Entity 的 attributes 中，
    图数据库里建立 Novel→Project→Asset→Entity 关系，并把当前选用的图片地址写到实体节点。
    """
    stmt = select(StoryAsset).where(StoryAsset.project_id == project.id)
    if asset_ids is not None:
        stmt = stmt.where(StoryAsset.id.in_(asset_ids))
    rows = db.execute(stmt).scalars().all()
    selected = [a for a in rows if (not only_ready or (a.status == "ready" and a.image_url))]
    entities = _entities(db, project.novel_id)
    entity_type_map = {"character": "character", "location": "location", "prop": "item"}
    linked_pg = 0
    for a in selected:
        ent = db.get(Entity, a.entity_id) if a.entity_id else None
        # 防止历史数据中串入其他小说的实体；只允许挂接到本项目所属小说
        if ent is not None and ent.novel_id != project.novel_id:
            ent = None
        if ent is None:
            ent = _match_entity(entities, a.name, entity_type_map.get(a.type, a.type))
            if ent is not None:
                a.entity_id = ent.id
        if ent is not None:
            attrs = dict(ent.attributes or {})
            links = dict(attrs.get("asset_links") or {})
            details = a.details or {}
            outfit = details.get("outfit") if isinstance(details.get("outfit"), dict) else {}
            structure = details.get("structure") if isinstance(details.get("structure"), dict) else {}
            scene = details.get("scene") if isinstance(details.get("scene"), dict) else {}
            images = _collect_image_urls(details)
            if a.image_url and a.image_url not in images:
                images.insert(0, a.image_url)
            links[project.id] = {
                "asset_id": a.id,
                "type": a.type,
                "name": a.name,
                "status": a.status,
                "episode_id": a.episode_id or "",
                "image_url": a.image_url,
                "images": images,
                "outfit_ref": outfit.get("ref") or "",
                "structure_top": structure.get("top") or "",
                "structure_three": structure.get("three_view") or "",
                "scene_master": scene.get("master") or "",
                "updated_at": a.updated_at.isoformat() if a.updated_at else "",
            }
            attrs["asset_links"] = links
            ent.attributes = attrs
            linked_pg += 1
    db.commit()

    graph_assets = [
        {
            "id": a.id,
            "type": a.type,
            "name": a.name,
            "entity_id": a.entity_id,
            "image_url": a.image_url,
            "status": a.status,
            "details": a.details or {},
            "images": sorted(
                set(_collect_image_urls(a.details or {})) | ({a.image_url} if a.image_url else set())
            ),
        }
        for a in selected
    ]
    graph_result = "skipped"
    graph_error = ""
    if graph_assets:
        try:
            graph.upsert_project_assets(project.id, project.title or "", project.novel_id, graph_assets)
            graph_result = "ok"
        except Exception as exc:  # noqa: BLE001
            graph_result = "error"
            graph_error = str(exc)[:500]
    return {
        "assets": len(selected),
        "linked_postgres": linked_pg,
        "graph": graph_result,
        "graph_error": graph_error,
    }


def list_assets(db: Session, project_id: str) -> dict[str, Any]:
    rows = db.execute(
        select(StoryAsset).where(StoryAsset.project_id == project_id).order_by(StoryAsset.type, StoryAsset.name)
    ).scalars().all()
    items = [serialize_asset(a) for a in rows]
    grouped = {"character": [], "location": [], "prop": []}
    for it in items:
        grouped.setdefault(it["type"], []).append(it)
    return {
        "items": items,
        "grouped": grouped,
        "stats": {
            "total": len(items),
            "ready": sum(1 for a in rows if a.status == "ready"),
            "pending": sum(1 for a in rows if a.status in ("pending", "failed")),
            "character": len(grouped.get("character", [])),
            "location": len(grouped.get("location", [])),
            "prop": len(grouped.get("prop", [])),
        },
    }
