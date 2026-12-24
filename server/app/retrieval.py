"""剧本生成前的资料检索：世界设定（图/关系型）+ 原文片段（向量检索）。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import vector
from .drama_tags import classify_event, classify_relation
from .llm import OllamaClient
from .models import Entity, Episode, Event, Fact, Novel, Project

TYPE_LABELS = {
    "character": "人物",
    "location": "地点",
    "time": "时间",
    "organization": "组织/势力",
    "item": "关键物品",
    "faction": "流派/阵营",
    "other": "其他",
}


async def build_context(
    db: Session,
    novel: Novel,
    query: str,
    runtime: dict[str, Any],
    project: Project | None = None,
    before_episode: int | None = None,
    limit_chunks: int = 5,
) -> dict[str, Any]:
    llm = OllamaClient(
        runtime["llm_base_url"],
        runtime["llm_model"],
        runtime["embedding_model"],
        int(runtime.get("embedding_dim") or 1024),
    )
    chunks: list[dict[str, Any]] = []
    retrieval_warning = ""
    try:
        vecs = await llm.embed([query[:1500]])
        if vecs:
            chunks = vector.search_chunks(novel.id, vecs[0], limit=limit_chunks)
    except Exception as exc:  # noqa: BLE001
        retrieval_warning = f"向量检索不可用：{exc}"

    entities = db.execute(
        select(Entity).where(Entity.novel_id == novel.id).order_by(Entity.importance.desc(), Entity.first_chapter)
    ).scalars().all()
    events = db.execute(
        select(Event).where(Event.novel_id == novel.id).order_by(Event.chapter_index, Event.order_index)
    ).scalars().all()
    facts = db.execute(select(Fact).where(Fact.novel_id == novel.id)).scalars().all()

    lines: list[str] = [f"【小说】《{novel.title}》 作者：{novel.author}"]
    if novel.synopsis:
        lines.append(f"【故事梗概】{novel.synopsis}")

    event_meta = [(ev, classify_event(ev.title, ev.summary)) for ev in events]
    fact_meta = [(f, classify_relation(f.predicate, f.evidence)) for f in facts]
    priority_events = sorted(
        event_meta,
        key=lambda pair: (pair[1]["conflict_weight"], -pair[0].chapter_index),
        reverse=True,
    )[:10]
    priority_facts = sorted(
        [(f, meta) for f, meta in fact_meta if f.predicate not in {"发生地点", "发生时间", "参与者"}],
        key=lambda pair: (pair[1]["conflict_weight"], -pair[0].chapter),
        reverse=True,
    )[:10]
    if priority_events or priority_facts:
        lines.append("【短剧改编优先级：爽点/高冲突池（权重越高越优先；可用于重组冲突，不必照搬时间线）】")
        for ev, meta in priority_events:
            lines.append(
                f"- [权重 {meta['conflict_weight']}/10｜爽点：{meta['satisfaction_tag']}] "
                f"第{ev.chapter_index}章《{ev.title}》：{ev.summary[:180]}"
            )
        for fact, meta in priority_facts:
            lines.append(
                f"- [权重 {meta['conflict_weight']}/10｜爽点：{meta['satisfaction_tag']}] "
                f"{fact.subject} --{fact.predicate}--> {fact.object}"
                + (f"（{fact.evidence[:100]}）" if fact.evidence else "")
            )

    by_type: dict[str, list[Entity]] = {}
    for e in entities:
        by_type.setdefault(e.type, []).append(e)
    for t, label in TYPE_LABELS.items():
        items = by_type.get(t, [])
        if not items:
            continue
        lines.append(f"【{label}】")
        for e in items[:30]:
            alias = "、".join(e.aliases or [])
            desc = (e.description or "")[:120]
            line = f"- {e.name}"
            if alias:
                line += f"（别名：{alias}）"
            if desc:
                line += f"：{desc}"
            lines.append(line)
    if facts:
        lines.append("【人物/事件关系】")
        seen: set[tuple[str, str, str]] = set()
        for f, meta in fact_meta:
            key = (f.subject, f.predicate, f.object)
            if key in seen:
                continue
            seen.add(key)
            line = (
                f"- [权重 {meta['conflict_weight']}/10｜爽点：{meta['satisfaction_tag']}] "
                f"{f.subject} --{f.predicate}--> {f.object}"
            )
            if f.evidence:
                line += f"（{f.evidence[:60]}）"
            lines.append(line)
            if len(seen) >= 60:
                break
    if events:
        lines.append("【事件时间线】")
        for ev, meta in event_meta[:60]:
            line = (
                f"- [权重 {meta['conflict_weight']}/10｜爽点：{meta['satisfaction_tag']}] "
                f"第{ev.chapter_index}章｜{ev.title}：{ev.summary}"
            )
            line += f"（地点：{ev.location or '未明'}；时间：{ev.time_label or '未明'}；人物：{'、'.join(ev.participants or []) or '未明'}）"
            lines.append(line)

    prev_eps: list[Episode] = []
    if project is not None:
        q = select(Episode).where(Episode.project_id == project.id)
        if before_episode is not None:
            q = q.where(Episode.number < before_episode)
        prev_eps = db.execute(q.order_by(Episode.number)).scalars().all()
        if prev_eps:
            lines.append("【前集剧情（必须保持一致，不得遗忘）】")
            for ep in prev_eps:
                lines.append(
                    f"- 第{ep.number}集《{ep.title}》：{ep.summary}（开头钩子：{ep.hook}；结尾钩子：{ep.cliffhanger}）"
                )

    if chunks:
        lines.append("【原文相关片段（向量检索）】")
        for i, c in enumerate(chunks, start=1):
            lines.append(f"[片段{i}｜第{c['chapter_index']}章《{c['chapter_title']}》] {c['text'][:800]}")

    context = "\n".join(lines)
    if len(context) > 16000:
        context = context[:16000] + "\n……（资料已截断）"
    return {
        "text": context,
        "chunks": chunks,
        "warning": retrieval_warning,
        "stats": {"entities": len(entities), "events": len(events), "facts": len(facts), "chunks": len(chunks)},
    }
