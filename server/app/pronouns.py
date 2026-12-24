"""人物指代词清理：不把“他/她/他们”当成独立角色，尽量回填为真实角色。"""
from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Chapter, Entity, Event, Fact, Project, StoryAsset

# 明确不作为人物实体名的指代词/泛称。
PRONOUN_NAMES = {
    "他", "她", "它", "他们", "她们", "它们", "其", "自己", "本人", "对方",
    "那人", "此人", "这人", "某人", "有人", "众人", "大家", "别人", "旁人",
    "男人", "女人", "男子", "女子", "男孩", "女孩", "少年", "少女", "老人",
    "老头", "老太太", "中年人", "年轻人", "父亲", "母亲", "爸爸", "妈妈",
}


def is_pronoun_name(name: Any) -> bool:
    s = str(name or "").strip()
    return s in PRONOUN_NAMES


_MALE_PRONOUNS = {"他", "他们", "男人", "男子", "男孩", "少年", "老头", "父亲", "爸爸"}
_FEMALE_PRONOUNS = {"她", "她们", "女人", "女子", "女孩", "少女", "老太太", "母亲", "妈妈"}


def _pronoun_gender(pronoun: str) -> str:
    if pronoun in _MALE_PRONOUNS:
        return "男"
    if pronoun in _FEMALE_PRONOUNS:
        return "女"
    return ""


def _entity_gender(entity: Entity) -> str:
    app = entity.appearance if isinstance(entity.appearance, dict) else {}
    for block in (app.get("novel"), app.get("inferred")):
        if isinstance(block, dict):
            g = str(block.get("gender") or "").strip()
            if g in ("男", "女", "male", "female"):
                return "男" if g in ("男", "male") else "女"
    text = f"{entity.description or ''} {entity.name or ''}"
    if any(k in text for k in ("男", "少年", "男孩", "男子", "先生", "叔", "伯", "哥", "儿子", "丈夫", "父亲")):
        return "男"
    if any(k in text for k in ("女", "少女", "女孩", "女子", "姑娘", "嫂", "婶", "姐", "妹", "女儿", "妻子", "母亲")):
        return "女"
    return ""


async def _resolve_event_target(
    llm: Any,
    pronoun: str,
    event: Event,
    chapter_text: str,
    candidates: list[tuple[str, str, str]],
) -> str | None:
    from .utils import extract_json

    pgender = _pronoun_gender(pronoun)
    candidate_lines = "\n".join(
        f"- {name}（{gender or '性别未标注'}）：{desc}" for name, gender, desc in candidates
    ) or "无"
    prompt = f"""你是短剧改编的人物指代消解器。知识图谱把指代词“{pronoun}”错误地保留成了一个独立角色。
请只根据给出的章节原文和事件，判断这个事件里的“{pronoun}”实际指哪个已有角色。
指代词性别：{pgender or '未知'}。只能选同性别的候选角色（除非原文明确出现性别反转/不确定）。

事件：第{event.chapter_index}章《{event.title}》——{event.summary}
候选角色：
{candidate_lines}

章节原文：
{chapter_text[:7000]}

只输出合法 JSON：{{"target": "候选角色名，无法判断填空字符串", "confidence": 0到1, "reason": "一句话依据"}}。
禁止输出候选角色之外的新名字。"""

    raw = await llm.chat(
        [
            {"role": "system", "content": "只做指代消解，严格输出 JSON，不要编造角色。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.1,
        num_predict=300,
        timeout=120.0,
    )
    try:
        data = extract_json(raw)
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    target = str(data.get("target") or "").strip()
    if not target:
        return None
    target_info = next((c for c in candidates if c[0] == target), None)
    if target_info is None:
        return None
    try:
        confidence = float(data.get("confidence") or 0)
    except (TypeError, ValueError):
        confidence = 0
    if confidence and confidence < 0.55:
        return None
    if pgender and target_info[1] and pgender != target_info[1]:
        return None
    return target


async def clean_pronoun_entities(db: Session, novel_id: str, runtime: dict[str, Any]) -> dict[str, Any]:
    """将已有图谱/素材里的“他/她”回填为真实角色并删除指代实体。"""
    from . import graph
    from .llm import make_script_llm

    characters = db.execute(
        select(Entity).where(Entity.novel_id == novel_id, Entity.type == "character")
    ).scalars().all()
    pronoun_entities = [e for e in characters if is_pronoun_name(e.name)]
    if not pronoun_entities:
        return {"pronoun_entities": 0, "resolved_events": 0, "removed_assets": 0, "unresolved": []}

    real_entities = [e for e in characters if not is_pronoun_name(e.name) and e.name]
    candidate_info = [
        (e.name, _entity_gender(e), (e.description or "")[:120])
        for e in real_entities
    ]
    llm = make_script_llm(runtime)
    resolved_events = 0
    unresolved: list[str] = []
    chapter_cache: dict[int, str] = {}

    def chapter_text(idx: int) -> str:
        if idx not in chapter_cache:
            ch = db.execute(
                select(Chapter).where(Chapter.novel_id == novel_id, Chapter.index == idx)
            ).scalars().first()
            chapter_cache[idx] = (ch.content if ch else "") or ""
        return chapter_cache[idx]

    for pronoun_entity in pronoun_entities:
        pronoun = pronoun_entity.name
        events = db.execute(
            select(Event).where(Event.novel_id == novel_id).order_by(Event.chapter_index, Event.order_index)
        ).scalars().all()
        mapped: list[tuple[Event, str]] = []
        for ev in events:
            parts = list(ev.participants or [])
            if not any(str(p) == pronoun for p in parts):
                continue
            target = await _resolve_event_target(llm, pronoun, ev, chapter_text(int(ev.chapter_index or 0)), candidate_info)
            if not target:
                unresolved.append(f"事件「{ev.title}」的指代「{pronoun}」")
                continue
            new_parts: list[str] = []
            for p in parts:
                v = target if str(p) == pronoun else str(p)
                if v and v not in new_parts:
                    new_parts.append(v)
            ev.participants = new_parts
            mapped.append((ev, target))
            resolved_events += 1

        if mapped:
            target_names = {t for _ev, t in mapped}
            # 回填 facts 中把代词当主语/宾语的行
            facts = db.execute(select(Fact).where(Fact.novel_id == novel_id)).scalars().all()
            for fact in facts:
                if fact.subject == pronoun:
                    fact.subject = next(iter(target_names)) if len(target_names) == 1 else fact.subject
                if fact.object == pronoun:
                    fact.object = next(iter(target_names)) if len(target_names) == 1 else fact.object

            # 重新挂靠项目素材：目标角色已有卡则删掉代词卡；否则把代词卡改成目标角色卡
            pronoun_assets = db.execute(
                select(StoryAsset).where(StoryAsset.novel_id == novel_id, StoryAsset.name == pronoun)
            ).scalars().all()
            for a in pronoun_assets:
                target = next((t for _ev, t in mapped), "")
                existing = db.execute(
                    select(StoryAsset).where(
                        StoryAsset.project_id == a.project_id,
                        StoryAsset.type == "character",
                        StoryAsset.name == target,
                    )
                ).scalars().first()
                if existing is not None:
                    db.delete(a)
                else:
                    target_ent = db.execute(
                        select(Entity).where(Entity.novel_id == novel_id, Entity.type == "character", Entity.name == target)
                    ).scalars().first()
                    a.name = target
                    a.entity_id = target_ent.id if target_ent else ""
                    a.description = (target_ent.description if target_ent else a.description)[:1000]

            # 图谱：把事件参与边改挂到真实角色，再删代词节点
            target_ent = db.execute(
                select(Entity).where(Entity.novel_id == novel_id, Entity.type == "character", Entity.name == mapped[0][1])
            ).scalars().first()
            if target_ent is not None:
                try:
                    graph.rebind_entity(
                        novel_id,
                        pronoun_entity.id,
                        target_ent.id,
                        [ev.id for ev, _t in mapped],
                    )
                except Exception:
                    pass
        # 若没有可映射目标，不保留独立的指代角色实体；相关事件仍保留文本
        db.delete(pronoun_entity)

    db.commit()
    return {
        "pronoun_entities": len(pronoun_entities),
        "resolved_events": resolved_events,
        "unresolved": unresolved,
    }
