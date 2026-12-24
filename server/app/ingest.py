"""小说导入与 Ingestion 流水线：分章分块 → 向量化 → 知识抽取 → 写入 Neo4j/Postgres。"""
from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import graph, vector
from .appearance import ensure_all_inferred, ensure_appearance, merge_novel_appearance, normalize_novel_appearance
from .appearance_backfill import finalize_novel_appearances
from .chunker import chunk_text, clean_text, split_chapters
from .config import get_settings
from .db import SessionLocal
from .extractor import extract_chapter
from .llm import OllamaClient
from .models import Chapter, Chunk, Entity, Event, Fact, Novel
from .pronouns import is_pronoun_name
from .runtime import get_runtime
from .utils import new_id, text_len

TYPES = {"character", "location", "time", "organization", "item", "faction", "other"}
_IMPORTANCE = 3


def _clean(name: Any) -> str | None:
    if name is None:
        return None
    s = str(name).strip().strip("「」\"'“”")[:100]
    if not s or s.lower() in {"未知", "未提及", "不详", "无", "none", "null", "n/a", "不明"}:
        return None
    return s


def create_novel(db: Session, *, title: str, author: str, text: str, filename: str = "") -> Novel:
    text = clean_text(text)
    if not text:
        raise ValueError("小说内容为空")
    settings = get_settings()
    settings.ensure_dirs()
    novel = Novel(
        id=new_id("nov"),
        title=(clean_text(title or filename or "未命名小说").replace("\n", " ").strip() or "未命名小说")[:120],
        author=(clean_text(author or "佚名").replace("\n", " ").strip() or "佚名")[:80],
        synopsis=text[:160].replace("\n", " "),
        source_filename=clean_text(filename or "").replace("\n", " ")[:300],
        char_count=text_len(text),
        status="uploaded",
    )
    db.add(novel)
    db.flush()
    raw_path = settings.uploads_path / f"{novel.id}.txt"
    raw_path.write_text(text, encoding="utf-8")
    novel.raw_text_path = str(raw_path)

    chapters = split_chapters(text)
    for ch in chapters:
        chapter = Chapter(
            id=new_id("chp"),
            novel_id=novel.id,
            index=ch["index"],
            title=ch["title"][:200],
            content=ch["content"],
            char_count=text_len(ch["content"]),
        )
        db.add(chapter)
        db.flush()
        for i, ct in enumerate(chunk_text(ch["content"], size=900, overlap=120)):
            db.add(
                Chunk(
                    id=new_id("chk"),
                    novel_id=novel.id,
                    chapter_id=chapter.id,
                    chapter_index=chapter.index,
                    index=i,
                    content=ct,
                    char_count=text_len(ct),
                )
            )
    novel.chapter_count = len(chapters)
    db.commit()
    db.refresh(novel)
    return novel


class EntityIndex:
    """按 (type, name)、name/alias 查找或创建实体的内存索引。"""

    def __init__(self, db: Session, novel_id: str, chapter_index: int):
        self.db = db
        self.novel_id = novel_id
        self.chapter_index = chapter_index
        self.by_id: dict[str, Entity] = {}
        self.by_key: dict[tuple[str, str], Entity] = {}
        self.by_name: dict[str, Entity] = {}
        rows = db.execute(select(Entity).where(Entity.novel_id == novel_id)).scalars().all()
        for e in rows:
            self.add(e)

    def add(self, e: Entity) -> None:
        self.by_id[e.id] = e
        self.by_key[(e.type, e.name)] = e
        self.by_name.setdefault(e.name, e)
        for a in (e.aliases or []):
            self.by_name.setdefault(a, e)

    def find_any(self, name: str | None) -> Entity | None:
        n = _clean(name)
        return self.by_name.get(n) if n else None

    def get_or_create(
        self,
        type_: str,
        name: Any,
        *,
        description: str = "",
        aliases: list[str] | None = None,
        importance: int = 3,
        first_chapter: int | None = None,
        appearance: dict[str, Any] | None = None,
    ) -> Entity | None:
        n = _clean(name)
        if not n:
            return None
        if type_ == "character" and is_pronoun_name(n):
            return None
        type_ = type_ if type_ in TYPES else "other"
        ch = first_chapter if first_chapter else self.chapter_index
        e = self.by_key.get((type_, n))
        if e is None:
            e = Entity(
                id=new_id("ent"),
                novel_id=self.novel_id,
                type=type_,
                name=n,
                aliases=[],
                description=(description or "")[:500],
                attributes={},
                appearance={},
                first_chapter=ch,
                last_chapter=ch,
                importance=max(1, min(5, int(importance or 3))),
            )
            if type_ == "character":
                e.appearance = {
                    "novel": normalize_novel_appearance(appearance),
                    "inferred": {},
                    "source": "novel",
                    "updated_at": "",
                }
                ensure_appearance(e)
            self.db.add(e)
            self.db.flush()
            self.add(e)
            return e
        # 合并
        desc = (description or "").strip()
        if desc and desc not in (e.description or ""):
            e.description = ((e.description or "") + " " + desc).strip()[:800]
        if type_ == "character":
            existing_app = e.appearance if isinstance(e.appearance, dict) else {}
            novel_piece = normalize_novel_appearance(appearance)
            if novel_piece.get("has_description"):
                existing_app["novel"] = merge_novel_appearance(existing_app.get("novel"), novel_piece)
            e.appearance = existing_app
            ensure_appearance(e)
        for a in (aliases or []):
            an = _clean(a)
            if an and an != e.name and an not in (e.aliases or []):
                e.aliases = list(e.aliases or []) + [an]
                self.by_name.setdefault(an, e)
        if importance and importance > (e.importance or 3):
            e.importance = max(1, min(5, int(importance)))
        if e.first_chapter in (0, None) or ch < e.first_chapter:
            e.first_chapter = ch
        e.last_chapter = max(e.last_chapter or 0, ch)
        return e


async def ingest_novel(
    novel_id: str,
    options: dict[str, Any] | None = None,
    progress_cb: Callable[[float, str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    options = options or {}
    settings = get_settings()

    async def report(p: float, msg: str) -> None:
        if progress_cb:
            try:
                await progress_cb(max(0.0, min(1.0, p)), msg)
            except Exception:
                pass

    db = SessionLocal()
    try:
        novel = db.get(Novel, novel_id)
        if novel is None:
            raise ValueError("小说不存在")
        novel.status = "processing"
        novel.progress = 0.01
        novel.error = ""
        db.commit()
        await report(0.02, "开始处理小说")

        runtime = get_runtime(db)
        llm = OllamaClient(
            runtime["llm_base_url"],
            runtime["llm_model"],
            runtime["embedding_model"],
            int(runtime.get("embedding_dim") or 1024),
        )
        # 本地 qwen 抽取 JSON 失败时，允许用已配置的方舟写作模型兜底（只影响失败片段）。
        fallback_llm = None
        try:
            from .llm import make_script_llm

            candidate = make_script_llm(runtime)
            if not isinstance(candidate, OllamaClient):
                fallback_llm = candidate
        except Exception:  # noqa: BLE001
            fallback_llm = None

        # ---------- 1. 向量化分块 ----------
        chunks = db.execute(
            select(Chunk).where(Chunk.novel_id == novel_id).order_by(Chunk.chapter_index, Chunk.index)
        ).scalars().all()
        chapter_title_map = {
            c.id: c.title
            for c in db.execute(select(Chapter).where(Chapter.novel_id == novel_id)).scalars().all()
        }
        embedding_warning = ""
        if chunks:
            try:
                await report(0.05, f"向量化 {len(chunks)} 个文本块")
                # 只重置这一本小说的向量库；旧共享 collection 中该小说的点也一并清掉
                vector.delete_novel(novel_id)
                batch_size = 16
                for i in range(0, len(chunks), batch_size):
                    batch = chunks[i : i + batch_size]
                    texts = [f"{chapter_title_map.get(c.chapter_id, '')}\n{c.content}" for c in batch]
                    vecs = await llm.embed(texts)
                    points = []
                    for c, v in zip(batch, vecs):
                        points.append(
                            {
                                "id": c.id,
                                "vector": v,
                                "payload": {
                                    "chunk_id": c.id,
                                    "novel_id": novel_id,
                                    "chapter_id": c.chapter_id,
                                    "chapter_index": c.chapter_index,
                                    "chapter_title": chapter_title_map.get(c.chapter_id, ""),
                                    "chunk_index": c.index,
                                    "text": c.content,
                                },
                            }
                        )
                    vector.upsert_chunks(points)
                    novel.progress = 0.05 + 0.2 * (i + len(batch)) / len(chunks)
                    db.commit()
                    await report(novel.progress, f"向量化 {min(i + batch_size, len(chunks))}/{len(chunks)}")
            except Exception as exc:  # noqa: BLE001
                embedding_warning = f"向量化失败（可稍后重试）：{exc}"
                await report(0.2, embedding_warning)
        else:
            embedding_warning = "没有可分块的文本"

        # ---------- 2. 知识抽取 ----------
        skip_extract = bool(options.get("skip_extract"))
        chapter_limit = options.get("chapter_limit")
        quick = options.get("quick")
        chapters = db.execute(
            select(Chapter).where(Chapter.novel_id == novel_id).order_by(Chapter.index)
        ).scalars().all()
        if quick:
            chapter_limit = chapter_limit or settings.quick_extract_chapters
        if chapter_limit:
            chapters = chapters[: int(chapter_limit)]

        stats = {"chapters": len(chapters), "entities": 0, "events": 0, "facts": 0, "failed_chapters": 0}
        extraction_warning = ""
        if not skip_extract and chapters:
            await report(0.25, "重建世界知识图谱")
            db.execute(delete(Fact).where(Fact.novel_id == novel_id))
            db.execute(delete(Event).where(Event.novel_id == novel_id))
            db.execute(delete(Entity).where(Entity.novel_id == novel_id))
            db.commit()
            graph.clear_world(novel_id)

            event_seq = 0
            errors: list[str] = []
            for ci, ch in enumerate(chapters):
                await report(0.25 + 0.65 * ci / len(chapters), f"抽取第 {ch.index} 章《{ch.title}》")
                try:
                    ex = await extract_chapter(llm, ch.index, ch.title, ch.content, fallback_llm=fallback_llm)
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"第{ch.index}章: {exc}")
                    stats["failed_chapters"] += 1
                    continue

                idx = EntityIndex(db, novel_id, ch.index)
                chapter_entities: dict[str, Entity] = {}

                for ent in ex.get("entities", []):
                    e = idx.get_or_create(
                        ent.get("type", "other"),
                        ent.get("name"),
                        description=ent.get("description", ""),
                        aliases=ent.get("aliases", []),
                        importance=int(ent.get("importance", 3) or 3),
                        first_chapter=ch.index,
                        appearance=ent.get("appearance"),
                    )
                    if e is not None:
                        chapter_entities[e.id] = e

                graph_relations: list[dict[str, Any]] = []
                for rel in ex.get("relations", []):
                    src = idx.find_any(rel.get("source"))
                    tgt = idx.find_any(rel.get("target"))
                    if src is None:
                        src = idx.get_or_create("character", rel.get("source"), importance=2)
                    if tgt is None:
                        tgt = idx.get_or_create("character", rel.get("target"), importance=2)
                    if src is None or tgt is None:
                        continue
                    chapter_entities[src.id] = src
                    chapter_entities[tgt.id] = tgt
                    rtype = str(rel.get("type") or "相关")[:40]
                    rdesc = str(rel.get("description") or "")[:300]
                    db.add(
                        Fact(
                            id=new_id("fct"),
                            novel_id=novel_id,
                            subject_id=src.id,
                            subject=src.name,
                            predicate=rtype,
                            object_id=tgt.id,
                            object=tgt.name,
                            chapter=ch.index,
                            confidence=0.8,
                            evidence=rdesc,
                        )
                    )
                    graph_relations.append(
                        {"source_id": src.id, "target_id": tgt.id, "type": rtype, "description": rdesc}
                    )

                graph_events: list[dict[str, Any]] = []
                for ev in ex.get("events", []):
                    # 确保地点 / 时间 / 参与者都有对应实体，便于图关联
                    loc_name = _clean(ev.get("location"))
                    loc_ent = idx.find_any(loc_name) if loc_name else None
                    if loc_name and loc_ent is None:
                        loc_ent = idx.get_or_create("location", loc_name, importance=2)
                    time_name = _clean(ev.get("time"))
                    time_ent = idx.find_any(time_name) if time_name else None
                    if time_name and time_ent is None:
                        time_ent = idx.get_or_create("time", time_name, importance=2)
                    participant_ents: list[Entity] = []
                    for pname in ev.get("participants") or []:
                        pn = _clean(pname)
                        if not pn or is_pronoun_name(pn):
                            continue
                        pe = idx.find_any(pn) or idx.get_or_create("character", pn, importance=2)
                        if pe is not None:
                            participant_ents.append(pe)
                            chapter_entities[pe.id] = pe
                    if loc_ent:
                        chapter_entities[loc_ent.id] = loc_ent
                    if time_ent:
                        chapter_entities[time_ent.id] = time_ent
                    event_seq += 1
                    event_id = new_id("evt")
                    db.add(
                        Event(
                            id=event_id,
                            novel_id=novel_id,
                            chapter_index=ch.index,
                            order_index=event_seq,
                            title=str(ev.get("title") or "")[:200],
                            summary=str(ev.get("summary") or "")[:600],
                            location=loc_name or "",
                            time_label=time_name or "",
                            participants=[p.name for p in participant_ents],
                        )
                    )
                    graph_events.append(
                        {
                            "id": event_id,
                            "title": str(ev.get("title") or "")[:200],
                            "summary": str(ev.get("summary") or "")[:600],
                            "order_index": event_seq,
                            "location": loc_name or "",
                            "time_label": time_name or "",
                            "location_id": loc_ent.id if loc_ent else "",
                            "time_id": time_ent.id if time_ent else "",
                            "participant_ids": [p.id for p in participant_ents],
                        }
                    )
                    if loc_name:
                        db.add(
                            Fact(
                                id=new_id("fct"),
                                novel_id=novel_id,
                                subject_id=event_id,
                                subject=graph_events[-1]["title"],
                                predicate="发生地点",
                                object_id=loc_ent.id if loc_ent else "",
                                object=loc_name,
                                chapter=ch.index,
                                confidence=0.8,
                                evidence=graph_events[-1]["summary"],
                            )
                        )
                    if time_name:
                        db.add(
                            Fact(
                                id=new_id("fct"),
                                novel_id=novel_id,
                                subject_id=event_id,
                                subject=graph_events[-1]["title"],
                                predicate="发生时间",
                                object_id=time_ent.id if time_ent else "",
                                object=time_name,
                                chapter=ch.index,
                                confidence=0.8,
                                evidence=graph_events[-1]["summary"],
                            )
                        )
                    if participant_ents:
                        db.add(
                            Fact(
                                id=new_id("fct"),
                                novel_id=novel_id,
                                subject_id=event_id,
                                subject=graph_events[-1]["title"],
                                predicate="参与者",
                                object_id="",
                                object="、".join(p.name for p in participant_ents),
                                chapter=ch.index,
                                confidence=0.8,
                                evidence=graph_events[-1]["summary"],
                            )
                        )

                db.commit()
                if graph_events or graph_relations or chapter_entities:
                    graph.write_chapter_graph(
                        novel_id=novel_id,
                        novel_title=novel.title,
                        chapter_id=ch.id,
                        chapter_index=ch.index,
                        chapter_title=ch.title,
                        entities=[
                            {
                                "id": e.id,
                                "type": e.type,
                                "name": e.name,
                                "description": e.description,
                                "aliases": e.aliases or [],
                                "importance": e.importance,
                                "first_chapter": e.first_chapter,
                                "last_chapter": e.last_chapter,
                            }
                            for e in chapter_entities.values()
                        ],
                        chapter_entity_ids=list(chapter_entities.keys()),
                        relations=graph_relations,
                        events=graph_events,
                    )
                novel.progress = 0.25 + 0.65 * (ci + 1) / len(chapters)
                db.commit()
                await report(novel.progress, f"已抽取 {ci + 1}/{len(chapters)} 章")

            # 时间线 NEXT 链
            all_events = db.execute(
                select(Event).where(Event.novel_id == novel_id).order_by(Event.chapter_index, Event.order_index)
            ).scalars().all()
            if all_events:
                graph.link_timeline(novel_id, [e.id for e in all_events])
            # 小说原文样貌 + 按身份补全（分开存储，推断部分会明确标注非原文）
            ensure_all_inferred(db, novel_id)
            try:
                await finalize_novel_appearances(db, llm, novel_id)
            except Exception:
                pass

            stats["entities"] = db.query(Entity).filter_by(novel_id=novel_id).count()
            stats["events"] = db.query(Event).filter_by(novel_id=novel_id).count()
            stats["facts"] = db.query(Fact).filter_by(novel_id=novel_id).count()
            if errors:
                extraction_warning = "部分章节抽取失败：" + "；".join(errors[:3])

        # ---------- 3. 生成简介 ----------
        if novel.synopsis.strip() and len(novel.synopsis) < 30:
            try:
                first = chapters[0].content[:2200] if chapters else ""
                content = await llm.chat(
                    [
                        {"role": "system", "content": "你是资深短剧策划。只输出故事梗概正文，不要标题和解释。"},
                        {
                            "role": "user",
                            "content": f"请用80到120字概括这部小说的故事梗概：\n\n{first}",
                        },
                    ],
                    temperature=0.4,
                    json_mode=False,
                    num_ctx=4096,
                    num_predict=300,
                )
                if content.strip():
                    novel.synopsis = content.strip()[:400]
            except Exception:
                pass

        novel.status = "ready"
        novel.progress = 1.0
        warn = "；".join(x for x in (embedding_warning, extraction_warning) if x)
        if warn:
            novel.error = warn
            stats["warning"] = warn
        db.commit()
        await report(1.0, "小说处理完成")
        return stats
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        novel = db.get(Novel, novel_id)
        if novel is not None:
            novel.status = "failed"
            novel.error = str(exc)[:1000]
            db.commit()
        raise
    finally:
        db.close()
