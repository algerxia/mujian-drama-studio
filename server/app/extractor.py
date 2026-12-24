"""从章节文本中抽取世界观要素（人物/地点/时间/组织/物品/关系/事件）。"""
from __future__ import annotations

from typing import Any

from .appearance import merge_novel_appearance, normalize_novel_appearance
from .pronouns import is_pronoun_name
from .chunker import split_for_extraction
from .llm import OllamaClient
from .utils import extract_json

TYPE_ALIASES = {
    "character": "character",
    "characters": "character",
    "人物": "character",
    "角色": "character",
    "location": "location",
    "locations": "location",
    "地点": "location",
    "场景": "location",
    "time": "time",
    "times": "time",
    "时间": "time",
    "时代": "time",
    "organization": "organization",
    "organizations": "organization",
    "组织": "organization",
    "势力": "organization",
    "门派": "organization",
    "家族": "organization",
    "item": "item",
    "items": "item",
    "物品": "item",
    "道具": "item",
    "faction": "faction",
    "factions": "faction",
    "other": "other",
    "其他": "other",
}

PLACEHOLDER_NAMES = {"", "未知", "未提及", "不详", "无", "none", "null", "n/a", "不明"}

IMPORTANCE_WORDS = {
    "主角": 5,
    "男主": 5,
    "女主": 5,
    "主要": 4,
    "重要": 4,
    "配角": 3,
    "次要": 2,
    "龙套": 1,
    "路人": 1,
}


def _clean_name(name: Any) -> str | None:
    if name is None:
        return None
    s = str(name).strip().strip("「」\"'“”")
    s = s[:100]
    if not s or s.lower() in PLACEHOLDER_NAMES:
        return None
    return s


def _importance(value: Any, default: int = 3) -> int:
    if isinstance(value, (int, float)):
        return max(1, min(5, int(value)))
    if isinstance(value, str):
        v = value.strip()
        if v in IMPORTANCE_WORDS:
            return IMPORTANCE_WORDS[v]
        try:
            return max(1, min(5, int(float(v))))
        except Exception:
            pass
    return default


def _as_list(value: Any) -> list:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        return [x.strip() for x in value.replace("，", ",").split(",") if x.strip()]
    return [value]


def normalize_extraction(raw: Any) -> dict[str, Any]:
    """把模型输出规整成统一结构，容错处理中文 key 和类型别名。"""
    if not isinstance(raw, dict):
        return {"entities": [], "relations": [], "events": []}
    entities: dict[tuple[str, str], dict[str, Any]] = {}
    relations: list[dict[str, Any]] = []
    events: list[dict[str, Any]] = []

    def add_entity(
        type_: str,
        name: Any,
        desc: Any = "",
        aliases: Any = None,
        importance: Any = None,
        appearance: Any = None,
    ) -> None:
        n = _clean_name(name)
        if not n:
            return
        t = TYPE_ALIASES.get(str(type_).strip().lower(), TYPE_ALIASES.get(str(type_).strip(), "other"))
        if t == "character" and is_pronoun_name(n):
            return
        key = (t, n)
        novel_app = normalize_novel_appearance(appearance) if t == "character" else normalize_novel_appearance({})
        item = entities.get(key)
        if item is None:
            item = {
                "type": t,
                "name": n,
                "description": str(desc or "").strip(),
                "aliases": [],
                "importance": _importance(importance, 5 if t == "character" else 3),
                "appearance": {
                    "novel": novel_app,
                    "inferred": {},
                    "source": "novel" if novel_app.get("has_description") else "none",
                    "updated_at": "",
                },
            }
            entities[key] = item
        else:
            if desc and str(desc).strip() and str(desc).strip() not in item["description"]:
                item["description"] = (item["description"] + " " + str(desc).strip()).strip()[:500]
            if t == "character" and novel_app.get("has_description"):
                item["appearance"]["novel"] = merge_novel_appearance(item["appearance"].get("novel"), novel_app)
                item["appearance"]["source"] = "novel"
            item["importance"] = max(item["importance"], _importance(importance, item["importance"]))
        for a in _as_list(aliases):
            an = _clean_name(a)
            if an and an != n and an not in item["aliases"]:
                item["aliases"].append(an)

    # 结构化分区
    section_types = {
        "characters": "character",
        "locations": "location",
        "times": "time",
        "organizations": "organization",
        "items": "item",
        "factions": "faction",
    }
    for key, t in section_types.items():
        for item in _as_list(raw.get(key)):
            if isinstance(item, str):
                add_entity(t, item)
            elif isinstance(item, dict):
                add_entity(
                    t,
                    item.get("name") or item.get("名称") or item.get("title"),
                    item.get("description") or item.get("描述") or item.get("desc") or "",
                    item.get("aliases") or item.get("别名"),
                    item.get("importance") or item.get("重要度"),
                    item.get("appearance") or item.get("外貌") or item.get("样貌") or item.get("外貌描写"),
                )
    # 通用 entities 数组
    for item in _as_list(raw.get("entities") or raw.get("实体")):
        if isinstance(item, dict):
            add_entity(
                item.get("type") or item.get("类型") or "other",
                item.get("name") or item.get("名称"),
                item.get("description") or item.get("描述") or "",
                item.get("aliases") or item.get("别名"),
                item.get("importance") or item.get("重要度"),
                item.get("appearance") or item.get("外貌") or item.get("样貌") or item.get("外貌描写"),
            )

    for r in _as_list(raw.get("relations") or raw.get("relationships") or raw.get("关系")):
        if not isinstance(r, dict):
            continue
        src = _clean_name(r.get("source") or r.get("from") or r.get("主体") or r.get("source_name"))
        tgt = _clean_name(r.get("target") or r.get("to") or r.get("客体") or r.get("target_name"))
        if not src or not tgt or is_pronoun_name(src) or is_pronoun_name(tgt):
            continue
        relations.append(
            {
                "source": src,
                "target": tgt,
                "type": str(r.get("type") or r.get("relation") or r.get("predicate") or r.get("关系") or "相关").strip()[:40],
                "description": str(r.get("description") or r.get("说明") or "").strip()[:300],
            }
        )

    for ev in _as_list(raw.get("events") or raw.get("事件")):
        if not isinstance(ev, dict):
            continue
        title = str(ev.get("title") or ev.get("name") or ev.get("标题") or "").strip()[:200]
        if not title:
            continue
        participants = []
        for p in _as_list(ev.get("participants") or ev.get("参与人物") or ev.get("characters")):
            pn = _clean_name(p)
            if pn and not is_pronoun_name(pn):
                participants.append(pn)
        events.append(
            {
                "title": title,
                "summary": str(ev.get("summary") or ev.get("description") or ev.get("描述") or "").strip()[:600],
                "location": _clean_name(ev.get("location") or ev.get("地点")) or "",
                "time": _clean_name(ev.get("time") or ev.get("time_label") or ev.get("时间")) or "",
                "participants": participants,
            }
        )

    return {"entities": list(entities.values()), "relations": relations, "events": events}


EXTRACTION_PROMPT = """你是一个专业的小说信息抽取引擎，负责为短剧改编建立"世界观知识图谱"。
请阅读下面的章节文本（第{idx}章《{title}》），只抽取文中明确出现或强烈暗示的信息，不要编造。

输出一个 JSON 对象，字段如下：
{{
  "characters": [{{
    "name": "人物姓名",
    "aliases": ["别名或称呼"],
    "description": "身份、性格、动机等50字内概括（不要把外貌混进这里）",
    "importance": 1到5的整数,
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
      "evidence": ["逐字引用原文中描写该人物外貌的原句，没有就空数组"]
    }}
  }}],
  "locations": [{{"name": "地点名", "description": "地点描述"}}],
  "times": [{{"name": "时间、时代、季节或时段，如'民国二十年冬'、'深夜'", "description": "说明"}}],
  "organizations": [{{"name": "组织、门派、公司或家族", "description": "说明"}}],
  "items": [{{"name": "关键物品", "description": "说明"}}],
  "relations": [{{"source": "人物或组织名", "target": "人物或组织名", "type": "关系类型，如 亲情/爱情/敌对/师徒/主仆/朋友/上下级/其他", "description": "关系说明"}}],
  "events": [{{"title": "事件标题", "summary": "发生了什么，50字内", "location": "地点名", "time": "时间", "participants": ["参与者姓名"]}}]
}}
要求：
1. 人物使用文中最常用的称呼作为 name，不要重复列出同一个人；同一人物有全名、小名、昵称或多个写法时只建一个人物，其余称呼放进 aliases；例如“小满”和“闻小满”是同一个人的小名/全名，不能拆成两个人物；
2. 只提取重要信息，每个列表最多 10 项；
3. 人物外貌只填 appearance，必须严格来自原文，原文没写就留空/空数组，严禁按身份或性格推测；evidence 必须逐字引用原文；
4. 严格输出 JSON，不要 markdown 代码块，不要任何解释；
5. 严禁把“他、她、它、他们、她们、男人、女人、男子、女子、少年、少女”等指代词/泛称当作独立人物、关系端点或事件参与者；原文只有代词时，请结合上下文还原成前文最近的有名角色，无法判断就不要写入参与者/关系。

章节文本：
{text}"""


async def _extract_segment(
    messages: list[dict[str, str]],
    llm: OllamaClient,
    fallback_llm: Any | None,
    chapter_index: int,
) -> dict[str, Any]:
    """抽取一个文本片段；本地模型失败时用更强的方舟模型兜底。"""
    clients = [llm]
    if fallback_llm is not None:
        clients.append(fallback_llm)
    last_err: Exception | None = None
    for client in clients:
        cur_messages = list(messages)
        for _ in range(2):
            try:
                raw_text = await client.chat(
                    cur_messages,
                    temperature=0.15,
                    json_mode=True,
                    num_ctx=16384,
                    num_predict=4096,
                    timeout=1800,
                )
                raw = extract_json(raw_text)
                return normalize_extraction(raw)
            except Exception as exc:  # noqa: BLE001
                last_err = exc
                cur_messages.append(
                    {
                        "role": "user",
                        "content": "上一次输出不是合法 JSON 或结构不符。请只输出一个合法、完整的 JSON 对象，不要任何额外文字。",
                    }
                )
    raise RuntimeError(f"JSON 抽取失败：{last_err}") from last_err


async def extract_chapter(
    llm: OllamaClient,
    chapter_index: int,
    chapter_title: str,
    chapter_text: str,
    fallback_llm: Any | None = None,
) -> dict[str, Any]:
    """对一章进行抽取（长章节按片段分别抽取并合并）。"""
    segments = split_for_extraction(chapter_text, max_chars=4000)
    merged: dict[str, Any] = {"entities": [], "relations": [], "events": []}
    ent_map: dict[tuple[str, str], dict[str, Any]] = {}
    rel_seen: set[tuple[str, str, str]] = set()
    ev_seen: set[str] = set()
    for seg in segments:
        messages = [
            {"role": "system", "content": "你是严谨的小说信息抽取引擎，只输出合法 JSON。"},
            {"role": "user", "content": EXTRACTION_PROMPT.format(idx=chapter_index, title=chapter_title, text=seg)},
        ]
        data = await _extract_segment(messages, llm, fallback_llm, chapter_index)
        # 合并
        for ent in data["entities"]:
            key = (ent["type"], ent["name"])
            if key in ent_map:
                old = ent_map[key]
                if ent["description"] and ent["description"] not in old["description"]:
                    old["description"] = (old["description"] + " " + ent["description"]).strip()[:500]
                for a in ent["aliases"]:
                    if a != old["name"] and a not in old["aliases"]:
                        old["aliases"].append(a)
                if ent.get("type") == "character":
                    old_app = old.get("appearance") or {}
                    new_app = ent.get("appearance") or {}
                    if (new_app.get("novel") or {}).get("has_description"):
                        old_app["novel"] = merge_novel_appearance(old_app.get("novel"), new_app.get("novel"))
                        old_app["source"] = "novel"
                        old["appearance"] = old_app
                old["importance"] = max(old["importance"], ent["importance"])
            else:
                ent_map[key] = ent
        for r in data["relations"]:
            key = (r["source"], r["target"], r["type"])
            if key not in rel_seen:
                rel_seen.add(key)
                merged["relations"].append(r)
        for ev in data["events"]:
            if ev["title"] not in ev_seen:
                ev_seen.add(ev["title"])
                merged["events"].append(ev)
    merged["entities"] = list(ent_map.values())
    return merged
