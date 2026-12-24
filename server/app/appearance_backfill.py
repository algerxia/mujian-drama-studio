"""人物样貌回填：按章节从小说原文抽取所有角色外貌，过滤动作/道具误判，并翻译英文。"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .appearance import (
    empty_appearance,
    empty_novel_appearance,
    ensure_appearance,
    filter_novel_appearance,
    merge_novel_appearance,
    normalize_novel_appearance,
)
from .llm import OllamaClient
from .models import Chapter, Entity, StoryAsset
from .utils import extract_json

CJK_RE = re.compile(r"[\u4e00-\u9fff]")

CHAPTER_APPEARANCE_PROMPT = """阅读下面小说章节，提取其中明确写到（或紧邻上下句明确指向）的人物外貌。

已知人物：{names}。

输出 JSON：
{{
  "characters": [
    {{
      "name": "人物名",
      "appearance": {{
        "gender": "仅原文明确写出时填 男/女，否则空字符串",
        "age": "原文明确写出的年龄/年龄段，否则空字符串",
        "face": "脸型、五官、肤色、表情等原文明确描写，否则空字符串",
        "hair": "发型、发色、发量等原文明确描写，否则空字符串",
        "build": "高矮胖瘦、体态等原文明确描写，否则空字符串",
        "clothing": "原文明确描写的服饰、鞋帽、配饰",
        "features": ["眼镜/胡须/疤痕/胎记等原文明确写到的特征"],
        "summary": "仅基于原文的外貌概括，60字内；原文没有就空字符串",
        "summary_en": "summary 的英文翻译；没有就空字符串",
        "evidence": ["逐字引用原文中描写该人物外貌的原句；没有就空数组"]
      }}
    }}
  ]
}}
规则：
1. 只提取原文明确写到的外貌；职业、性格、身份推测不算；
2. 一句外貌本身没写名字，但紧邻的下一句明确点出是谁（例如先写一张脸、下一句才出现名字），可以算，evidence 引用相关句子；
3. 同一句中如果写的是别人（例如「他身边站着一个穿长衫的男人」），不要把那个人的外貌算到他头上；
4. 没有外貌描写的人物不要输出；evidence 必须逐字引用；
5. 只输出 JSON，不要 markdown、不要解释。

章节《{title}》：
{text}"""


def _find_translation(data: Any) -> str:
    if isinstance(data, dict):
        for key in ("translation", "summary_en", "english", "text", "output", "result"):
            v = data.get(key)
            if isinstance(v, str) and v.strip():
                return v.strip().strip('"')
        for v in data.values():
            r = _find_translation(v)
            if r:
                return r
    elif isinstance(data, list):
        for v in data:
            r = _find_translation(v)
            if r:
                return r
    return ""


async def _translate_to_en(llm: OllamaClient, zh: str) -> str:
    if not zh or not CJK_RE.search(zh):
        return ""
    prompt = (
        "Translate this Chinese description of a person's appearance into one concise English phrase "
        "for a photorealistic 1930s Republic-era China image prompt. Keep every concrete visual detail, "
        "do not invent new details, no modern words. "
        'Output JSON like {"translation":"..."} only. Input: ' + zh
    )
    for _ in range(2):
        try:
            raw = await llm.chat(
                [
                    {"role": "system", "content": "You are a translator. Output JSON only."},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.1,
                json_mode=True,
                num_ctx=2048,
                num_predict=240,
                timeout=240,
            )
            data = extract_json(raw)
            out = _find_translation(data)
            out = re.sub(r"[\u4e00-\u9fff]+", " ", out)
            out = re.sub(r"\s+", " ", out).strip(" ,.;:\"'")
            if len(out) >= 8 and re.search(r"[A-Za-z]{3,}", out):
                return out[:600]
        except Exception:
            continue
    return ""


async def _ensure_summary_en(llm: OllamaClient, novel: dict[str, Any]) -> None:
    if not novel.get("has_description") or novel.get("summary_en"):
        return
    zh = (novel.get("summary") or "").strip()
    if not zh:
        bits = []
        for label, key in (("性别", "gender"), ("年龄", "age"), ("脸", "face"), ("发型", "hair"), ("身材", "build"), ("服饰", "clothing")):
            if novel.get(key):
                bits.append(f"{label}：{novel[key]}")
        if novel.get("features"):
            bits.append("特征：" + "、".join(novel["features"]))
        zh = "；".join(bits)
    if not zh:
        return
    en = await _translate_to_en(llm, zh)
    if en:
        novel["summary_en"] = en


def _match_character(chars: list[Entity], name: str) -> Entity | None:
    name = (name or "").strip()
    if not name:
        return None
    for e in chars:
        if e.name == name:
            return e
    for e in chars:
        if name in (e.aliases or []) or e.name in name or name in e.name:
            return e
    return None


def _char_appearance(ent: Entity) -> dict[str, Any]:
    app = ent.appearance if isinstance(ent.appearance, dict) else {}
    return app


async def finalize_novel_appearances(db: Session, llm: OllamaClient, novel_id: str) -> list[Entity]:
    """校验每人的 novel 样貌、补英文翻译、补 inferred，并刷新素材库。"""
    chars = db.execute(select(Entity).where(Entity.novel_id == novel_id, Entity.type == "character")).scalars().all()
    for e in chars:
        app = _char_appearance(e)
        novel = filter_novel_appearance(app.get("novel"))
        await _ensure_summary_en(llm, novel)
        app = {**app, "novel": novel}
        e.appearance = app
        ensure_appearance(e)
    db.commit()
    for e in chars:
        assets = db.execute(
            select(StoryAsset).where(StoryAsset.novel_id == novel_id, StoryAsset.entity_id == e.id)
        ).scalars().all()
        for a in assets:
            a.appearance = e.appearance
    db.commit()
    return chars


async def backfill_novel_appearance(novel_id: str, progress_cb=None) -> dict[str, Any]:
    """按章节从小说原文提取全部角色外貌（比逐角色片段更能识别上下文指代）。"""
    from .db import SessionLocal
    from .models import Novel
    from .runtime import get_runtime

    db = SessionLocal()
    try:
        novel = db.get(Novel, novel_id)
        if novel is None:
            raise ValueError("小说不存在")
        chapters = db.execute(
            select(Chapter).where(Chapter.novel_id == novel_id).order_by(Chapter.index)
        ).scalars().all()
        chars = db.execute(
            select(Entity).where(Entity.novel_id == novel_id, Entity.type == "character")
        ).scalars().all()
        runtime = get_runtime(db)
        llm = OllamaClient(
            runtime["llm_base_url"], runtime["llm_model"], runtime["embedding_model"], int(runtime.get("embedding_dim") or 1024)
        )
        char_names = [e.name for e in chars if e.name]
        total = len(chapters)
        chapter_hits = 0
        collected: dict[str, dict[str, Any]] = {}
        for i, ch in enumerate(chapters):
            if progress_cb:
                await progress_cb(i / max(1, total), f"从第 {ch.index} 章提取人物样貌（{i + 1}/{total}）")
            text = (ch.content or "")[:9000]
            if not text or not char_names:
                continue
            user = CHAPTER_APPEARANCE_PROMPT.format(names="、".join(char_names), title=ch.title, text=text)
            data = None
            for _ in range(2):
                try:
                    raw = await llm.chat(
                        [
                            {"role": "system", "content": "你是严谨的小说信息抽取器，只输出合法 JSON。"},
                            {"role": "user", "content": user},
                        ],
                        temperature=0.1,
                        json_mode=True,
                        num_ctx=8192,
                        num_predict=1800,
                        timeout=300,
                    )
                    data = extract_json(raw)
                    break
                except Exception:
                    continue
            if not isinstance(data, dict):
                continue
            for item in data.get("characters") or []:
                if not isinstance(item, dict):
                    continue
                ent = _match_character(chars, str(item.get("name") or ""))
                if ent is None:
                    continue
                piece = filter_novel_appearance(item.get("appearance"))
                if not piece.get("has_description"):
                    continue
                collected[ent.id] = merge_novel_appearance(collected.get(ent.id), piece)
                chapter_hits += 1
            db.commit()
        for ent in chars:
            app = _char_appearance(ent)
            new_novel = collected.get(ent.id)
            if new_novel is not None:
                app["novel"] = new_novel
                ent.appearance = app
            elif chapter_hits > 0:
                # 本次重新抽取没有找到该角色的外貌：清掉旧数据里的噪声
                app["novel"] = empty_novel_appearance()
                ent.appearance = app
        db.commit()
        if progress_cb:
            await progress_cb(0.85, "校验样貌字段并翻译英文…")
        await finalize_novel_appearances(db, llm, novel_id)
        described = [e for e in chars if (e.appearance or {}).get("novel", {}).get("has_description")]
        results = []
        for e in chars:
            nv = (e.appearance or {}).get("novel", {}) if isinstance(e.appearance, dict) else {}
            results.append(
                {
                    "name": e.name,
                    "has_novel_description": bool(nv.get("has_description")),
                    "summary": nv.get("summary", ""),
                    "summary_en": nv.get("summary_en", ""),
                    "evidence": nv.get("evidence", []),
                }
            )
        if progress_cb:
            await progress_cb(1.0, "人物样貌提取完成")
        return {
            "characters": len(chars),
            "with_novel_description": len(described),
            "chapter_hits": chapter_hits,
            "results": results,
        }
    finally:
        db.close()
