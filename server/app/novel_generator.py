"""原创长篇小说生成器。

输入一本或多本已入库小说，只抽取抽象叙事 DNA（类型、节奏、结构功能、人物原型、
冲突模式、母题），重新生成书名、世界、人物、事件与正文；默认目标 10 万字以上。
生成后会做来源专名命中与长片段 n-gram 重合检查，并把结果写入 generation_meta。
"""
from __future__ import annotations

import json
import math
import re
from pathlib import Path
from typing import Any, Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from .chunker import chunk_text, clean_text
from .config import get_settings
from .db import SessionLocal
from .ingest import ingest_novel
from .llm import make_script_llm
from .models import Chapter, Chunk, Entity, Novel
from .novel_skills import novel_skill_prompt
from .runtime import get_runtime
from .utils import extract_json, new_id, text_len

DEFAULT_TARGET_CHARS = 100_000
MAX_SOURCE_NOVELS = 5
DEFAULT_CHAPTER_CHARS = 2500
NGram = 32
ProgressCB = Callable[[float, str], Awaitable[None]]

GENERIC_NAMES = {
    "客栈", "药铺", "警局", "医院", "酒店", "学校", "公司", "村庄", "城市", "皇宫", "宗门",
    "学院", "小镇", "森林", "咖啡馆", "城堡", "王宫", "寺庙", "教堂", "掌柜", "父亲", "母亲",
    "师父", "小姐", "公子", "少爷", "夫人", "大人", "老爷", "老太太", "老者", "少年", "少女",
    "男人", "女人", "孩子", "众人", "村民", "百姓", "官府", "朝廷", "江湖", "人间", "仙界",
    # 常见道具/物件不是受版权保护的专名；不把它们当成禁用专名，避免把普通名词当成抄袭
    "木牌", "钥匙", "铁盒", "铁盒子", "照片", "药方", "铜印", "账本", "卷宗", "信封", "信",
    "油灯", "灯", "碗", "茶盏", "茶杯", "围巾", "大衣", "长衫", "帽子", "绳子", "火柴", "蜡烛",
    "马车", "船", "伞", "手机", "刀", "剑", "枪", "钱", "银子", "皮箱", "箱子", "盒子", "瓶子",
    "书", "纸", "笔", "桌子", "椅子", "门", "窗",
}


def _as_bool(value: Any, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() not in {"0", "false", "no", "off", "关闭"}


def _clamp_target(value: Any) -> int:
    """目标字数只做下限保护，不设上限；写多少由用户决定。"""
    try:
        n = int(value)
    except Exception:
        n = DEFAULT_TARGET_CHARS
    return max(1, n)


def _chapter_count_for(target: int, requested: Any = None) -> int:
    """按目标字数推算章数；不设章节数上限，字数越大规划章数越多。"""
    if requested is not None:
        try:
            n = int(requested)
            if n > 0:
                return max(3, n)
        except Exception:
            pass
    return max(6, math.ceil(max(1, target) / DEFAULT_CHAPTER_CHARS))


async def _report(cb: ProgressCB | None, p: float, msg: str) -> None:
    if cb:
        try:
            await cb(max(0.0, min(1.0, p)), msg)
        except Exception:
            pass


async def _json_chat(
    llm: Any,
    messages: list[dict[str, str]],
    *,
    temperature: float,
    max_tokens: int,
    retries: int = 2,
) -> Any:
    last: Exception | None = None
    base = list(messages)
    for _ in range(retries + 1):
        try:
            raw = await llm.chat(
                base,
                temperature=temperature,
                json_mode=True,
                num_ctx=32768,
                num_predict=max_tokens,
                timeout=1800,
            )
            return extract_json(raw)
        except Exception as exc:  # noqa: BLE001
            last = exc
            base = list(messages) + [
                {
                    "role": "user",
                    "content": "上一次输出不是合法 JSON（可能被截断或格式错误）。请重新输出完整、严格的 JSON 对象，不要代码块和解释。",
                }
            ]
    raise RuntimeError(f"模型 JSON 输出解析失败：{last}")


def _read_novel_text(db: Session, novel: Novel) -> str:
    if novel.raw_text_path:
        p = Path(novel.raw_text_path)
        if p.exists():
            return p.read_text(encoding="utf-8", errors="ignore")
    chapters = db.execute(
        select(Chapter).where(Chapter.novel_id == novel.id).order_by(Chapter.index)
    ).scalars().all()
    return "\n\n".join(f"{c.title}\n{c.content}" for c in chapters)


def _sample_source(db: Session, novel: Novel, max_chars: int = 11000) -> str:
    text = _read_novel_text(db, novel)
    chapters = db.execute(
        select(Chapter).where(Chapter.novel_id == novel.id).order_by(Chapter.index)
    ).scalars().all()
    head = [
        f"来源书名：《{novel.title}》",
        f"作者：{novel.author}",
        f"简介：{novel.synopsis}",
        f"总字数：{novel.char_count}；章数：{novel.chapter_count}",
    ]
    if len(text) <= max_chars:
        return "\n".join(head) + "\n【正文抽样】\n" + text
    # 大书：开头、结尾、若干等距章节片段，保留完整故事的抽象节奏
    sample = list(head)
    sample.append("【章节标题】" + "；".join(f"{c.index}.{c.title}" for c in chapters[:60]))
    if chapters:
        idxs = sorted(set(int(i * (len(chapters) - 1) / 15) for i in range(16)))
        for i in idxs:
            c = chapters[i]
            piece = (c.content or "")[:500].replace("\n", " ")
            sample.append(f"【第{c.index}章 {c.title}】{piece}")
    sample.append("【开头片段】" + text[:2200])
    sample.append("【结尾片段】" + text[-2200:])
    body = "\n".join(sample)
    return body[:max_chars]


def _banned_names_for_source(db: Session, novel: Novel, dna: dict[str, Any]) -> set[str]:
    names: set[str] = {novel.title, novel.author}
    for name in dna.get("proper_names_to_avoid") or []:
        if isinstance(name, str):
            names.add(name.strip())
    ent_rows = db.execute(
        select(Entity).where(Entity.novel_id == novel.id).order_by(Entity.importance.desc())
    ).scalars().all()
    for ent in ent_rows:
        if ent.type in {"character", "location", "organization", "item", "faction", "other"}:
            if ent.name:
                names.add(ent.name.strip())
            for alias in ent.aliases or []:
                if alias:
                    names.add(str(alias).strip())
    cleaned = set()
    for name in names:
        name = name.strip()
        if len(name) < 2 or name in GENERIC_NAMES:
            continue
        # 过于泛化的词不当成禁用专名
        if name in {"这里", "那里", "自己", "我们", "他们", "她们", "这个", "那个"}:
            continue
        cleaned.add(name)
    return cleaned


async def _analyze_source(llm: Any, novel: Novel, sample: str) -> dict[str, Any]:
    prompt = f"""你是长篇小说编辑，请只提取这本来源小说的“抽象叙事 DNA”，供后续原创融合使用。
不要抄写原句，不要输出长段引用。只保留可以迁移到全新故事的类型、结构、节奏和人物功能。

{novel_skill_prompt("source")}

【来源】《{novel.title}》/ {novel.author}
【抽样正文】
{sample}

只输出合法 JSON，结构如下：
{{
  "genre": "类型/子类型",
  "tone": "情绪与叙述气质",
  "pacing": "节奏特征",
  "pov": "视角与叙述方式",
  "themes": ["主题"],
  "core_premise_pattern": "抽象前提",
  "protagonist_archetype": "主角原型（不写具体人名）",
  "counterforce_archetype": "对抗力量原型（不写具体人名）",
  "relationship_dynamics": ["关系动力"],
  "plot_pattern": "抽象情节模式",
  "escalation_pattern": "纠葛升级方式",
  "resolution_pattern": "结局处理方式",
  "setting_archetype": "世界/场景原型（不写具体地名）",
  "motifs": ["母题/意象"],
  "narrative_devices": ["叙述手法"],
  "distinctive_elements_to_transform": ["必须改造成新设计的标志性元素"],
  "proper_names_to_avoid": ["来源中的书名、人名、地名、组织名、物品名等专名"]
}}
要求：只分析，不评价优劣；没有把握的字段用空字符串或空数组；不要编造来源没有的东西。"""
    data = await _json_chat(
        llm,
        [
            {"role": "system", "content": "你是严谨的小说结构编辑，只输出严格 JSON，不做原文摘录。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.35,
        max_tokens=2200,
    )
    return data if isinstance(data, dict) else {}


def _bible_for_prompt(bible: dict[str, Any]) -> str:
    return json.dumps(bible, ensure_ascii=False)


def _banned_block(names: list[str]) -> str:
    if not names:
        return "（未提取到来源专名；仍禁止复刻来源作品的角色名、地名和独特设定。）"
    return "、".join(names[:260])


async def _make_bible(
    llm: Any,
    source_dna: list[dict[str, Any]],
    banned_names: list[str],
    *,
    target_chars: int,
    chapter_count: int,
    title: str,
    author: str,
    genre: str,
    premise: str,
    extra_prompt: str,
) -> dict[str, Any]:
    prompt = f"""你是资深长篇小说策划与原创作者。请根据若干来源小说的抽象叙事 DNA，融合设计一部全新的长篇小说。
这不是把来源人物改名拼接，也不是复刻来源的情节；只借鉴抽象的结构、类型、节奏、人物功能和冲突模式。

{novel_skill_prompt("outline")}

【硬性原创规则】
- 禁止使用来源作品的书名、作者名、人物名、地名、组织名、物品名、功法/系统名、品牌名和标志性台词；
- 禁止照搬来源的核心事件顺序、独特场景、名场面、人物关系组合和结局；必须设计新的世界、人物、关系、事件链和结局；
- 新书必须能被独立阅读；不要写同人、续写、改写或“如果某角色……”式叙述；
- 多来源融合：从每本来源各取 1-2 个抽象母题/结构功能，重新组合，不得让新书只像其中某一本的换名版。

【禁用专名（包括来源书名、人名、地名、组织名、物品名等）】
{_banned_block(banned_names)}

【本次目标】
- 目标长度：至少 {target_chars} 个非空白字符（中文长篇小说）
- 规划章数：{chapter_count} 章，每章正文约 2800–3500 字
- 用户指定书名：{title or '（留空，由你原创）'}
- 作者署名：{author}
- 类型/题材方向：{genre or '由你根据来源 DNA 融合决定'}
- 用户指定的前提/要求：{premise or '无'}
- 额外要求：{extra_prompt or '无'}

【来源抽象 DNA（只用于结构参考）】
{json.dumps(source_dna, ensure_ascii=False, indent=2)}

只输出合法 JSON，结构如下：
{{
  "title": "全新书名",
  "genre": "类型",
  "logline": "一句 30-50 字的高概念故事钩子",
  "synopsis": "全新故事梗概 150-250 字（不剧透最终结局可以）",
  "themes": ["主题1", "主题2"],
  "world": {{"setting": "世界/时代/地点原型", "rules": "世界或社会规则", "atmosphere": "整体氛围"}},
  "cast": [
    {{"name": "全新人物名", "role": "主角/对手/盟友/关键配角", "identity": "身份", "desire": "想要什么", "fear": "害怕什么", "contradiction": "内在矛盾", "secret": "秘密或信息差", "arc": "从……到……的变化"}}
  ],
  "factions": ["组织/势力（全新命名）"],
  "main_plot": "主线冲突与推进（150字内）",
  "subplots": ["支线1", "支线2", "支线3"],
  "ending": "结局/代价/最后局面（可以写结局，但不要在正文前泄露）",
  "volume_plan": ["第一部分：……", "第二部分：……", "第三部分：……"]
}}
要求：
- 人物名、地名、组织名、物品名必须全新；
- 至少 1 个主角、1 个强对抗力量、3-5 个重要配角；
- 主线和至少 2 条支线都要能在 {chapter_count} 章内收束；
- 只能输出合法 JSON，不要代码块或解释。"""
    data = await _json_chat(
        llm,
        [
            {"role": "system", "content": "你是原创长篇小说策划；严格避免复用来源专名与具体桥段，只输出 JSON。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.75,
        max_tokens=4000,
    )
    if not isinstance(data, dict):
        raise RuntimeError("故事圣经没有返回有效 JSON")
    if title:
        data["title"] = title
    data["author"] = author
    return data


async def _plan_chapters(
    llm: Any,
    bible: dict[str, Any],
    *,
    start: int,
    end: int,
    chapter_count: int,
    per_chapter_target: int,
    previous_plans: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    prev_text = "\n".join(
        f"第{p.get('no')}章 {p.get('title', '')}：{p.get('summary', '')}" for p in previous_plans[-30:]
    )
    prompt = f"""你是长篇小说结构编辑。基于以下全书设定，规划第 {start} 到第 {end} 章（共 {end - start + 1} 章）的章节大纲。
全书共 {chapter_count} 章；必须从第 {start} 章持续推进主线、2 条以上支线和人物弧光，避免 filler。
每章要有自己的目标、冲突、转折、结尾钩子；前后章必须有因果联系。

{novel_skill_prompt("outline")}

【全书设定】
{_bible_for_prompt(bible)}

【前面章节】
{prev_text or '这是开篇。'}

只输出合法 JSON：
{{"chapters": [
  {{"no": {start}, "title": "章节名（不含第N章）", "pov": "视角人物", "time_place": "时间地点", "summary": "80-140 字本章核心事件", "goal": "本章主角目标", "conflict": "本章冲突", "turn": "本章转折/价值变化", "cliffhanger": "章末钩子"}}
]}}
要求：
- 恰好 {end - start + 1} 章，no 从 {start} 连续到 {end}；
- 每章的事件必须由前文触发，并留下后果；
- 不要写成流水账；不要提前写完全部高潮；
- 不能复用来源作品专名（使用上面的新世界人物和地点）；
- 每章正文目标约 {per_chapter_target} 个非空白字符；
- 只能输出合法 JSON，不要解释或代码块。"""
    data = await _json_chat(
        llm,
        [
            {"role": "system", "content": "你是长篇小说结构编辑，只输出严格 JSON。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.6,
        max_tokens=4000,
    )
    chapters = data.get("chapters") if isinstance(data, dict) else None
    out: list[dict[str, Any]] = []
    if isinstance(chapters, list):
        for i, ch in enumerate(chapters):
            if not isinstance(ch, dict):
                continue
            out.append(
                {
                    "no": start + i,
                    "title": str(ch.get("title") or f"第{start + i}章").strip()[:80],
                    "pov": str(ch.get("pov") or "").strip()[:60],
                    "time_place": str(ch.get("time_place") or "").strip()[:120],
                    "summary": str(ch.get("summary") or "").strip()[:300],
                    "goal": str(ch.get("goal") or "").strip()[:200],
                    "conflict": str(ch.get("conflict") or "").strip()[:300],
                    "turn": str(ch.get("turn") or "").strip()[:300],
                    "cliffhanger": str(ch.get("cliffhanger") or "").strip()[:200],
                    "target_chars": per_chapter_target,
                }
            )
    # 若模型少给/乱给，补足到正确数量，保证后续写作不会因缺章崩溃
    while len(out) < end - start + 1:
        n = start + len(out)
        out.append(
            {
                "no": n,
                "title": f"第{n}章",
                "pov": "",
                "time_place": "",
                "summary": "",
                "goal": "",
                "conflict": "",
                "turn": "",
                "cliffhanger": "",
                "target_chars": per_chapter_target,
            }
        )
    return out[: end - start + 1]


def _clean_chapter_content(raw: str) -> str:
    text = clean_text(str(raw or ""))
    # 去除模型把章节标题又写进正文的情况
    lines = text.splitlines()
    if lines and re.match(r"^\s*第\s*[零一二三四五六七八九十百千万0-9]+\s*章", lines[0]):
        lines = lines[1:]
    return clean_text("\n".join(lines))


async def _write_chapter(
    llm: Any,
    bible: dict[str, Any],
    plan: list[dict[str, Any]],
    chapter: dict[str, Any],
    *,
    total_chapters: int,
    per_chapter_target: int,
    banned_names: list[str],
    previous_synopsis: str,
    previous_ending: str,
) -> dict[str, Any]:
    outline_lines = []
    for p in plan:
        outline_lines.append(
            f"- 第{p['no']}章《{p['title']}》：{p['summary']}（目标：{p['goal']}；冲突：{p['conflict']}；转折：{p['turn']}；章末钩子：{p['cliffhanger']}）"
        )
    prompt = f"""你是优秀的长篇小说作者。请写第 {chapter['no']} 章，直接写小说正文，不要写提纲、解释、总结或 meta 说明。
必须保持与全书设定、前情、人物名字、世界规则和章节大纲一致；一章只推进本章大纲的事件，但要写出完整场景。

{novel_skill_prompt("chapter")}

【原创红线】
- 禁止使用以下来源专名：{_banned_block(banned_names)}
- 不得复刻任何来源作品的句子、名场面、人物关系组合或核心情节；如发现相似，改成新的原创设计。
- 不要提及“来源小说/改写/融合/参考”等字样；这是一部独立原创长篇。

【全书设定】
{_bible_for_prompt(bible)}

【章节规划摘要】
{chr(10).join(outline_lines)}

【前情】
{previous_synopsis or '这是开篇。'}

【上一章结尾】
{previous_ending or '无'}

【本章大纲】
第{chapter['no']}章《{chapter['title']}》
视角：{chapter.get('pov') or '按全书设定'}
时间地点：{chapter.get('time_place') or '按全书设定'}
本章目标：{chapter.get('goal') or ''}
本章冲突：{chapter.get('conflict') or ''}
本章转折：{chapter.get('turn') or ''}
章末钩子：{chapter.get('cliffhanger') or ''}

【写作要求】
1. 正文目标约 {per_chapter_target} 个非空白汉字（至少 {max(1800, int(per_chapter_target * 0.8))} 字）；不要用短摘要交差。
2. 用场景而不是概述：具体动作、对话、感官、人物反应；展现而非告知。
3. 保持人物名字、身份、世界规则、时间线和前文事实一致；不新增未设定且无作用的重要人物。
4. 章节结束要留下明确的事件后果、选择、问题或钩子，不要总结“这一章讲述了……”。
5. 内容只写本章正文；章节标题、摘要和全书进度放在 JSON 的其他字段。

只输出合法 JSON：
{{
  "title": "章节名（不含第N章）",
  "summary": "80-160 字本章摘要",
  "story_so_far": "200-350 字，概括从第1章到本章结束的完整主线进展（供下一章续写）",
  "content": "本章正文，纯叙事文本，不要 Markdown 标题"
}}
要求：只能输出合法 JSON；content 不能为空；不要输出 JSON 之外的文字。"""
    data = await _json_chat(
        llm,
        [
            {"role": "system", "content": "你是原创长篇作者；严格避免来源专名和具体桥段；只输出合法 JSON。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.82,
        max_tokens=6500,
    )
    if not isinstance(data, dict):
        raise RuntimeError("章节没有返回有效 JSON")
    content = _clean_chapter_content(data.get("content") or "")
    if not content:
        raise RuntimeError(f"第{chapter['no']}章正文为空")
    summary = str(data.get("summary") or "").strip()[:400]
    story_so_far = str(data.get("story_so_far") or "").strip()[:1000]
    if not story_so_far:
        story_so_far = (previous_synopsis + "\n" + summary).strip()[:1000]
    title = str(data.get("title") or chapter.get("title") or f"第{chapter['no']}章").strip()[:100]
    return {
        "title": title,
        "summary": summary,
        "story_so_far": story_so_far,
        "content": content,
    }


def _normalize_ngram(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", text or "", flags=re.UNICODE)


def _originality_report(generated: str, sources: list[tuple[str, str]], banned_names: list[str]) -> dict[str, Any]:
    gen_norm = _normalize_ngram(generated)
    grams = {gen_norm[i : i + NGram] for i in range(max(0, len(gen_norm) - NGram + 1))}
    source_grams: set[str] = set()
    for _title, text in sources:
        s = _normalize_ngram(text)
        source_grams.update(s[i : i + NGram] for i in range(max(0, len(s) - NGram + 1)))
    overlaps = grams & source_grams
    overlap_ratio = (len(overlaps) / len(grams)) if grams else 0.0
    hits: dict[str, int] = {}
    for name in banned_names:
        if name and name in generated:
            hits[name] = generated.count(name)
    return {
        "ngram_size": NGram,
        "ngram_overlap_ratio": round(overlap_ratio, 6),
        "overlap_examples": list(sorted(overlaps))[:5],
        "banned_name_hits": hits,
        "banned_name_hit_count": sum(hits.values()),
        "source_count": len(sources),
    }


def _compile_text(chapters: list[dict[str, Any]]) -> str:
    parts = []
    for i, ch in enumerate(chapters, 1):
        title = str(ch.get("title") or f"第{i}章").strip()
        heading = title if re.match(r"^第\s*[零一二三四五六七八九十百千万0-9]+\s*章", title) else f"第{i}章 {title}"
        parts.append(f"{heading}\n\n{ch['content'].strip()}")
    return clean_text("\n\n".join(parts))


def _save_generated_novel(
    db: Session,
    *,
    title: str,
    author: str,
    synopsis: str,
    chapters: list[dict[str, Any]],
    source_ids: list[str],
    meta: dict[str, Any],
    text: str,
) -> Novel:
    settings = get_settings()
    settings.ensure_dirs()
    novel = Novel(
        id=new_id("nov"),
        title=title[:300],
        author=author[:200],
        synopsis=synopsis[:1000],
        source_filename="原创融合生成",
        char_count=text_len(text),
        chapter_count=len(chapters),
        status="uploaded",
        source_novel_ids=source_ids,
        generation_meta=meta,
    )
    db.add(novel)
    db.flush()
    raw_path = settings.uploads_path / f"{novel.id}.txt"
    raw_path.write_text(text, encoding="utf-8")
    novel.raw_text_path = str(raw_path)
    for i, ch in enumerate(chapters, 1):
        title_i = str(ch.get("title") or f"第{i}章").strip()
        heading = title_i if re.match(r"^第\s*[零一二三四五六七八九十百千万0-9]+\s*章", title_i) else f"第{i}章 {title_i}"
        chapter = Chapter(
            id=new_id("chp"),
            novel_id=novel.id,
            index=i,
            title=heading[:200],
            content=ch["content"],
            char_count=text_len(ch["content"]),
        )
        db.add(chapter)
        db.flush()
        for j, ct in enumerate(chunk_text(ch["content"], size=900, overlap=120)):
            db.add(
                Chunk(
                    id=new_id("chk"),
                    novel_id=novel.id,
                    chapter_id=chapter.id,
                    chapter_index=i,
                    index=j,
                    content=ct,
                    char_count=text_len(ct),
                )
            )
    db.commit()
    db.refresh(novel)
    return novel


def _checkpoint_path(payload: dict[str, Any]) -> Path | None:
    """断点根 ID：首次执行用当前 job id；继续执行沿用原断点根。"""
    root = str(payload.get("_resume_checkpoint_job_id") or payload.get("_job_id") or "").strip()
    if not root:
        return None
    return get_settings().tmp_path / "novel_jobs" / f"{root}.json"


def _write_checkpoint(path: Path | None, data: dict[str, Any]) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    except Exception:
        # 断点写失败不应打断小说生成；只是失去续跑能力
        pass


def _read_checkpoint(path: Path | None) -> dict[str, Any]:
    if path is None or not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


async def _ingest_and_result(
    novel_id: str,
    auto_analyze: bool,
    progress_cb: ProgressCB | None,
    *,
    originality: dict[str, Any],
    target_chars: int,
    source_ids: list[str],
) -> dict[str, Any]:
    """小说正文已落库后的索引/图谱与最终返回。"""
    await _report(progress_cb, 0.94, "构建检索索引" + ("与世界观图谱" if auto_analyze else "（快速向量化）"))

    async def ingest_progress(p: float, msg: str) -> None:
        await _report(progress_cb, 0.94 + 0.06 * p, f"检索索引：{msg}")

    ingest_stats = await ingest_novel(
        novel_id,
        options={"skip_extract": not auto_analyze},
        progress_cb=ingest_progress,
    )
    await _report(progress_cb, 1.0, "原创小说生成完成")
    db = SessionLocal()
    try:
        final = db.get(Novel, novel_id)
        title = final.title if final else ""
        char_count = final.char_count if final else 0
        chapter_count_final = final.chapter_count if final else 0
    finally:
        db.close()
    return {
        "novel_id": novel_id,
        "title": title,
        "char_count": char_count,
        "chapter_count": chapter_count_final,
        "target_chars": target_chars,
        "source_novel_ids": source_ids,
        "originality": originality,
        "ingest": ingest_stats,
        "auto_analyze": auto_analyze,
    }


async def generate_novel(payload: dict[str, Any], progress_cb: ProgressCB | None = None) -> dict[str, Any]:
    source_ids: list[str] = []
    for x in payload.get("source_novel_ids") or []:
        if x and x not in source_ids:
            source_ids.append(str(x))
    if not source_ids:
        raise ValueError("至少选择一本来源小说")
    if len(source_ids) > MAX_SOURCE_NOVELS:
        raise ValueError(f"最多同时参考 {MAX_SOURCE_NOVELS} 本来源小说")
    target_chars = _clamp_target(payload.get("target_chars", DEFAULT_TARGET_CHARS))
    chapter_count = _chapter_count_for(target_chars, payload.get("chapter_count"))
    per_chapter_target = max(1600, int(math.ceil(target_chars / chapter_count * 1.2)))
    user_title = str(payload.get("title") or "").strip()
    author = str(payload.get("author") or "").strip() or "幕间原创"
    genre = str(payload.get("genre") or "").strip()
    premise = str(payload.get("premise") or "").strip()
    extra_prompt = str(payload.get("extra_prompt") or "").strip()
    auto_analyze = _as_bool(payload.get("auto_analyze"), False)

    # 长任务断点：每个已完成章节落一次盘；任务被取消/服务重启后可从该处续写。
    ckpt_path = _checkpoint_path(payload)
    ckpt = _read_checkpoint(ckpt_path)
    resume_ok = bool(
        ckpt
        and ckpt.get("source_ids") == source_ids
        and int(ckpt.get("target_chars") or -1) == target_chars
        and int(ckpt.get("chapter_count") or -1) == chapter_count
    )
    if not resume_ok:
        ckpt = {}

    db = SessionLocal()
    try:
        runtime = get_runtime(db)
        llm = make_script_llm(runtime)
        source_novels: list[Novel] = []
        for sid in source_ids:
            n = db.get(Novel, sid)
            if n is None:
                raise ValueError(f"来源小说不存在：{sid}")
            source_novels.append(n)

        # 若上次卡在索引/图谱阶段：正文已保存，直接从该小说继续 ingest。
        if ckpt.get("novel_id"):
            existing = db.get(Novel, str(ckpt["novel_id"]))
            if existing is not None:
                await _report(progress_cb, 0.94, "从断点恢复：正文已落库，继续构建索引")
                result = await _ingest_and_result(
                    existing.id,
                    auto_analyze,
                    progress_cb,
                    originality=ckpt.get("originality") or {},
                    target_chars=target_chars,
                    source_ids=source_ids,
                )
                if ckpt_path is not None:
                    ckpt_path.unlink(missing_ok=True)
                return result

        if ckpt.get("bible") and ckpt.get("chapter_plan"):
            bible = ckpt["bible"]
            bible_title = str(ckpt.get("bible_title") or bible.get("title") or user_title or "未命名原创小说")
            bible_author = str(ckpt.get("bible_author") or bible.get("author") or author)
            synopsis = str(ckpt.get("synopsis") or bible.get("synopsis") or bible.get("logline") or "").strip()
            source_dna = ckpt.get("source_dna") or []
            banned_names = ckpt.get("banned_names") or []
            chapter_plan = ckpt.get("chapter_plan") or []
            written = ckpt.get("written") or []
            previous_synopsis = str(ckpt.get("previous_synopsis") or bible.get("synopsis") or "")
            previous_ending = str(ckpt.get("previous_ending") or "")
            source_texts = [(n.title, _read_novel_text(db, n)) for n in source_novels]
            await _report(
                progress_cb,
                0.35 + 0.50 * len(written) / max(1, chapter_count),
                f"从断点恢复：已完成 {len(written)}/{chapter_count} 章《{bible_title}》",
            )
        else:
            await _report(progress_cb, 0.02, "读取来源小说并抽取抽象叙事 DNA")
            source_dna = []
            banned: set[str] = set()
            source_texts = []
            for i, novel in enumerate(source_novels):
                sample = _sample_source(db, novel)
                dna = await _analyze_source(llm, novel, sample)
                source_dna.append({"source_title": novel.title, "source_author": novel.author, **dna})
                banned |= _banned_names_for_source(db, novel, dna)
                source_texts.append((novel.title, _read_novel_text(db, novel)))
                await _report(progress_cb, 0.04 + 0.10 * (i + 1) / len(source_novels), f"已分析来源 {i + 1}/{len(source_novels)}：《{novel.title}》")
            banned_names = sorted(banned, key=lambda x: (-len(x), x))

            await _report(progress_cb, 0.17, "融合生成全新的世界、人物与全书结构")
            bible = await _make_bible(
                llm,
                source_dna,
                banned_names,
                target_chars=target_chars,
                chapter_count=chapter_count,
                title=user_title,
                author=author,
                genre=genre,
                premise=premise,
                extra_prompt=extra_prompt,
            )
            bible_title = str(bible.get("title") or "").strip() or (user_title or "未命名原创小说")
            bible_author = str(bible.get("author") or author).strip() or author
            synopsis = str(bible.get("synopsis") or bible.get("logline") or "").strip()
            await _report(progress_cb, 0.23, f"已设计新作《{bible_title}》")

            await _report(progress_cb, 0.25, f"规划 {chapter_count} 章大纲")
            chapter_plan = []
            batch_size = 8
            for start in range(1, chapter_count + 1, batch_size):
                end = min(chapter_count, start + batch_size - 1)
                chunk = await _plan_chapters(
                    llm,
                    bible,
                    start=start,
                    end=end,
                    chapter_count=chapter_count,
                    per_chapter_target=per_chapter_target,
                    previous_plans=chapter_plan,
                )
                chapter_plan.extend(chunk)
                await _report(
                    progress_cb,
                    0.25 + 0.10 * (end / chapter_count),
                    f"已规划 {end}/{chapter_count} 章",
                )
            written = []
            previous_synopsis = str(bible.get("synopsis") or "")
            previous_ending = ""
            _write_checkpoint(
                ckpt_path,
                {
                    "source_ids": source_ids,
                    "target_chars": target_chars,
                    "chapter_count": chapter_count,
                    "per_chapter_target": per_chapter_target,
                    "bible": bible,
                    "bible_title": bible_title,
                    "bible_author": bible_author,
                    "synopsis": synopsis,
                    "source_dna": source_dna,
                    "banned_names": banned_names,
                    "chapter_plan": chapter_plan,
                    "written": written,
                    "previous_synopsis": previous_synopsis,
                    "previous_ending": previous_ending,
                },
            )

        await _report(progress_cb, 0.35, f"开始写作正文（已有 {len(written)}/{chapter_count} 章）")
        for idx, plan in enumerate(chapter_plan, 1):
            if idx <= len(written):
                continue
            await _report(
                progress_cb,
                0.35 + 0.50 * (idx - 1) / max(1, chapter_count),
                f"写作第 {idx}/{chapter_count} 章《{plan.get('title', '')}》",
            )
            chapter = await _write_chapter(
                llm,
                bible,
                chapter_plan,
                plan,
                total_chapters=chapter_count,
                per_chapter_target=per_chapter_target,
                banned_names=banned_names,
                previous_synopsis=previous_synopsis,
                previous_ending=previous_ending,
            )
            written.append(chapter)
            previous_synopsis = chapter["story_so_far"] or chapter["summary"] or previous_synopsis
            previous_ending = chapter["content"][-1200:]
            _write_checkpoint(
                ckpt_path,
                {
                    "source_ids": source_ids,
                    "target_chars": target_chars,
                    "chapter_count": chapter_count,
                    "per_chapter_target": per_chapter_target,
                    "bible": bible,
                    "bible_title": bible_title,
                    "bible_author": bible_author,
                    "synopsis": synopsis,
                    "source_dna": source_dna,
                    "banned_names": banned_names,
                    "chapter_plan": chapter_plan,
                    "written": written,
                    "previous_synopsis": previous_synopsis,
                    "previous_ending": previous_ending,
                },
            )
            await _report(
                progress_cb,
                0.35 + 0.50 * idx / max(1, chapter_count),
                f"已完成第 {idx}/{chapter_count} 章，约 {text_len(chapter['content'])} 字",
            )

        await _report(progress_cb, 0.87, "检查原创度并汇编全书")
        text = _compile_text(written)
        originality = _originality_report(text, source_texts, banned_names)
        meta = {
            "generator": "novel_generator_v1",
            "target_chars": target_chars,
            "planned_chapters": chapter_count,
            "actual_chars": text_len(text),
            "per_chapter_target": per_chapter_target,
            "source_titles": [n.title for n in source_novels],
            "source_dna": source_dna,
            "skill_source": "小说写作：叙事技巧指南（第十版）",
            "originality": originality,
            "banned_names_count": len(banned_names),
            "auto_analyze": auto_analyze,
            "bible": bible,
            "chapter_plan": [
                {k: p.get(k) for k in ("no", "title", "pov", "time_place", "summary", "goal", "conflict", "turn", "cliffhanger")}
                for p in chapter_plan
            ],
        }
        novel = _save_generated_novel(
            db,
            title=bible_title,
            author=bible_author,
            synopsis=synopsis,
            chapters=written,
            source_ids=source_ids,
            meta=meta,
            text=text,
        )
        novel_id = novel.id
        _write_checkpoint(
            ckpt_path,
            {
                "source_ids": source_ids,
                "target_chars": target_chars,
                "chapter_count": chapter_count,
                "bible_title": bible_title,
                "bible_author": bible_author,
                "novel_id": novel_id,
                "originality": originality,
                "source_dna": source_dna,
                "banned_names": banned_names,
                "chapter_plan": chapter_plan,
                "written": written,
            },
        )
        await _report(progress_cb, 0.92, f"已生成 {len(written)} 章，正文约 {text_len(text)} 字")
    finally:
        db.close()

    result = await _ingest_and_result(
        novel_id,
        auto_analyze,
        progress_cb,
        originality=originality,
        target_chars=target_chars,
        source_ids=source_ids,
    )
    if ckpt_path is not None:
        ckpt_path.unlink(missing_ok=True)
    return result
