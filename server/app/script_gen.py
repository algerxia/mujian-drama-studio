"""剧本与分镜生成。"""
from __future__ import annotations

import math
import re
from typing import Any, Awaitable, Callable

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .assets_service import sync_episode_assets
from .continuity import season_context
from .dialogue_utils import detect_kind, dialogue_kind_from_scene_item, format_line, parse_dialogue_text
from .llm import OllamaClient, make_script_llm
from .models import Episode, MediaAsset, Project, Scene, Shot, StoryAsset
from .opening_hooks import opening_hook_allows_voiceover, opening_hook_prompt
from .voice import voice_block_text, voice_profiles
from .retrieval import build_context
from .prompt_pack import SCREENWRITER_MASTER, SCREENWRITER_REVIEW
from .story_skills import as_bool, review_prompt, skill_prompt
from .utils import extract_json, new_id

STYLE = "电影感写实短剧，自然光，胶片质感"
EN_STYLE = (
    "cinematic film still, photorealistic, 1930s Republic-era China period drama, "
    "natural light, 35mm film grain, vertical 9:16 composition, no text, no watermark"
)
SHOT_SIZES = ["大全景", "全景", "中景", "中近景", "近景", "特写"]
CAMERA_ANGLES = ["平视", "仰拍", "俯拍", "过肩", "主观视角"]
MOVEMENTS = ["固定", "缓推", "缓拉", "横移", "跟随", "手持轻晃"]


def _clean_char_name(name: Any) -> str:
    s = str(name or "").strip()
    s = re.sub(r"[（(]\s*[）)]", "", s)
    s = re.sub(r"[（(][^）)]*[）)]", "", s).strip()
    return s or "旁白"


def target_lines_for_shots(total_shots: int) -> int:
    """12-18 镜、每镜最多 2 句：保证有来有回，而不是一人一句。"""
    return max(24, int(total_shots) * 2)


def _norm_text(s: Any) -> str:
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", str(s or ""))


def _clean_shot_dialogue(dialogue: Any, scene_dialogue: list[dict[str, str]]) -> str:
    """规范化镜头台词为「角色：台词」，无前缀时尝试用本场对白纠正说话人。"""
    raw = str(dialogue or "").strip()
    if not raw:
        return ""
    parts = [p.strip() for p in re.split(r"\n+|\s/\s", raw) if p.strip()]
    out: list[str] = []
    for part in parts:
        part = part.strip().strip("“”\"'")
        parsed = parse_dialogue_text(part)
        if parsed:
            item = parsed[0]
            out.append(format_line(item["character"], item["text"], item["kind"]))
            continue
        norm = _norm_text(part)
        matched = None
        for sd in scene_dialogue or []:
            st = _norm_text(sd.get("text", ""))
            if st and (st in norm or norm in st):
                matched = sd
                break
        if matched is None and norm:
            best_score, best = 0.0, None
            for sd in scene_dialogue or []:
                st = _norm_text(sd.get("text", ""))
                if not st:
                    continue
                common = len(set(norm) & set(st))
                score = common / max(1, min(len(norm), len(st)))
                if score > best_score:
                    best_score, best = score, sd
            if best is not None and best_score >= 0.55:
                matched = best
        if matched is not None:
            out.append(
                format_line(
                    matched.get("character"),
                    matched.get("text", ""),
                    dialogue_kind_from_scene_item(matched),
                )
            )
        else:
            out.append(part)
    return "\n".join(out)


def _clean_dialogue(raw: Any) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    if not isinstance(raw, list):
        return out
    for item in raw:
        if isinstance(item, str):
            if item.strip():
                out.append(
                    {
                        "id": new_id("dlg"),
                        "character": "画外音",
                        "parenthetical": "",
                        "text": item.strip(),
                        "kind": "voiceover",
                    }
                )
        elif isinstance(item, dict):
            text = str(item.get("text") or item.get("line") or item.get("台词") or "").strip()
            if not text:
                continue
            parenthetical = str(item.get("parenthetical") or item.get("emotion") or item.get("提示") or "").strip()
            parenthetical = parenthetical.strip("（）() ")
            character = _clean_char_name(
                item.get("character") or item.get("speaker") or item.get("人物") or "画外音"
            )
            kind = dialogue_kind_from_scene_item(
                {
                    **item,
                    "character": character,
                    "parenthetical": parenthetical,
                }
            )
            out.append(
                {
                    "id": new_id("dlg"),
                    "character": character,
                    "parenthetical": parenthetical,
                    "text": text,
                    "kind": kind,
                }
            )
    return out


def _dedupe_dialogue_items(items: list[dict[str, str]], limit: int = 3) -> list[dict[str, str]]:
    """去重并截断场次对白，避免同一句在不同镜头里被反复使用。"""
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for d in items:
        norm = _norm_text(d.get("text"))
        if not norm or norm in seen:
            continue
        seen.add(norm)
        out.append(d)
        if len(out) >= limit:
            break
    return out


def _scene_interior_guard(interior: str, scene: dict[str, Any]) -> str:
    """结合场景动作/地点名纠正 LLM 常写错的内外景标记。"""
    text = f"{scene.get('title', '')} {scene.get('action', '')} {scene.get('notes', '')}"
    int_words = ("室内", "内景", "大堂", "后堂", "屋里", "房间", "房内", "客房", "进房", "房中", "店内", "客栈内", "警局内", "药堂内", "药铺内", "库房")
    ext_words = ("外景", "室外", "街头", "街上", "街口", "巷口", "街边", "街对面", "路边", "门前", "门口", "门外", "店外", "客栈外", "屋外", "楼外", "雪地", "广场", "码头", "车站", "城外", "院外")
    loc = str(scene.get("location") or "")
    # 场地名里明确写了“房内/客房/前堂”等内景词的，优先按内景处理，
    # 避免动作里提到“窗外雪地/门外拍门”时被误判成外景。
    if any(k in loc for k in ("客房", "房内", "前堂", "内堂", "客栈内")):
        return "内"
    has_int = any(k in text for k in int_words)
    has_ext = any(k in text for k in ext_words)
    if has_int and not has_ext:
        return "内"
    if has_ext and not has_int:
        return "外"
    # 地点名里的“街道/街口/广场”等强外景词优先于“堂/馆/店”等字面，避免“万堂药铺旧址前街道”被误判成内景
    if any(k in loc for k in ("街道", "街上", "街头", "街口", "街边", "街对面", "巷口", "路边", "门前", "门口", "门外", "店外", "客栈外", "屋外", "楼外", "广场", "码头", "车站", "城外", "山道")):
        return "外"
    if any(k in loc for k in ("客栈", "药堂", "医馆", "仓库", "警局", "堂", "馆", "楼", "府", "宅", "院", "房", "屋", "店")):
        return "内"
    if any(k in loc for k in ("街", "巷", "路", "桥", "广场", "码头", "车站", "山")):
        return "外"
    return "外" if str(interior or "").startswith("外") else "内"


def _split_action_parts(action: str, target: int = 2) -> list[str]:
    """把一段长动作按句子/逗号拆成若干部分，供兜底分镜使用，避免一个镜头包办整场动作。"""
    text = str(action or "").strip()
    target = max(1, target)
    if not text:
        return [""] * target
    sentences = [p.strip() for p in re.split(r"(?<=[。！？；])", text) if p.strip()]
    if len(sentences) >= target:
        return sentences[: target - 1] + ["".join(sentences[target - 1 :])]
    clauses = [c.strip() for c in re.split(r"[，,]", text) if c.strip()]
    if len(clauses) >= target:
        n = len(clauses)
        out: list[str] = []
        for i in range(target):
            start = i * n // target
            end = (i + 1) * n // target
            out.append("，".join(clauses[start:end]))
        return out
    base = sentences or clauses or [text]
    return base[:target] + [""] * max(0, target - len(base))


def _parse_dialogue_lines(text: Any) -> list[tuple[str, str]]:
    return [(item["character"], item["text"]) for item in parse_dialogue_text(text)]


def _enforce_scene_dialogue(
    scene: dict[str, Any],
    shots: list[dict[str, Any]],
    seen_global: set[str],
) -> None:
    """镜头台词只能使用本场台词原文，且全片每句只使用一次。"""
    allowed = {_norm_text(d.get("text")): d for d in scene.get("dialogue", []) if _norm_text(d.get("text"))}
    for shot in shots:
        kept: list[str] = []
        for _character, content in _parse_dialogue_lines(shot.get("dialogue")):
            norm = _norm_text(content)
            d = allowed.get(norm)
            if d is None:
                for sd in scene.get("dialogue", []):
                    st = _norm_text(sd.get("text"))
                    if st and (st in norm or norm in st):
                        d = sd
                        break
            if d is None:
                continue
            key = _norm_text(d.get("text"))
            if not key or key in seen_global:
                continue
            seen_global.add(key)
            kept.append(
                format_line(
                    d.get("character"),
                    d.get("text", ""),
                    dialogue_kind_from_scene_item(d),
                )
            )
        shot["dialogue"] = "\n".join(kept[:2])


def _append_missing_dialogue(scene: dict[str, Any], shots: list[dict[str, Any]]) -> None:
    """兜底：任何场景对白都不能在拆镜时静默丢失。"""
    if not shots:
        return
    used: set[str] = set()
    for shot in shots:
        for item in parse_dialogue_text(shot.get("dialogue")):
            key = _norm_text(item.get("text"))
            if key:
                used.add(key)
    missing: list[str] = []
    for d in scene.get("dialogue") or []:
        if not isinstance(d, dict):
            continue
        key = _norm_text(d.get("text"))
        if key and key not in used:
            missing.append(
                format_line(d.get("character"), d.get("text", ""), dialogue_kind_from_scene_item(d))
            )
            used.add(key)
    if missing:
        shots[-1]["dialogue"] = "\n".join(
            [x for x in [shots[-1].get("dialogue") or ""] + missing if x]
        )


def _fit_shot_durations(shots: list[dict[str, Any]], target: float) -> None:
    """把一场镜头时长归一到整数秒，并强制每个镜头 3–15 秒。"""
    n = len(shots)
    if n == 0:
        return
    target_int = int(round(target))
    target_int = max(n * 3, min(n * 15, target_int))
    raw = [max(3.0, min(15.0, float(s.get("duration") or 4))) for s in shots]
    remaining = target_int - n * 3
    if remaining <= 0:
        for s in shots:
            s["duration"] = 3.0
        return
    weights = [max(0.0, d - 3.0) for d in raw]
    if sum(weights) <= 0:
        weights = [1.0] * n
    weight_sum = sum(weights)
    raw_add = [remaining * w / weight_sum for w in weights]
    add = [min(int(x), 12) for x in raw_add]
    leftover = remaining - sum(add)
    order = sorted(range(n), key=lambda i: raw_add[i] - int(raw_add[i]), reverse=True)
    while leftover > 0:
        progressed = False
        for i in order:
            if leftover <= 0:
                break
            if 3 + add[i] < 15:
                add[i] += 1
                leftover -= 1
                progressed = True
        if not progressed:
            break
    for i, s in enumerate(shots):
        s["duration"] = float(3 + add[i])


async def _call_json(
    llm: Any,
    messages: list[dict[str, str]],
    *,
    temperature: float,
    num_predict: int,
    retries: int = 1,
) -> Any:
    last: Exception | None = None
    msgs = list(messages)
    for _ in range(retries + 1):
        try:
            raw = await llm.chat(
                msgs,
                temperature=temperature,
                json_mode=True,
                num_ctx=8192,
                num_predict=num_predict,
            )
            return extract_json(raw)
        except Exception as exc:  # noqa: BLE001
            last = exc
            msgs.append(
                {
                    "role": "user",
                    "content": "上一次输出不是合法 JSON。请严格只输出一个合法 JSON 对象，不要任何解释或代码块。",
                }
            )
    raise RuntimeError(f"模型 JSON 输出解析失败: {last}")


async def generate_episode_script(
    db: Session,
    project: Project,
    episode_number: int,
    runtime: dict[str, Any],
    *,
    extra_prompt: str = "",
    opening_hook: str = "",
    revision_mode: bool = False,
    progress_cb: Callable[[float, str], Awaitable[None]] | None = None,
) -> dict[str, Any]:
    from .models import Novel

    novel = db.get(Novel, project.novel_id)
    if novel is None:
        raise ValueError("项目关联的小说不存在")

    async def report(p: float, msg: str) -> None:
        if progress_cb:
            try:
                await progress_cb(max(0.0, min(1.0, p)), msg)
            except Exception:
                pass

    llm = make_script_llm(runtime)
    style = project.style or runtime.get("default_style") or STYLE
    duration = max(15, int(project.episode_duration or 120))
    plan_item = next(
        (
            item
            for item in (project.episode_plan or [])
            if isinstance(item, dict) and int(item.get("number") or 0) == int(episode_number)
        ),
        None,
    )
    if plan_item:
        duration = max(15, min(60, int(plan_item.get("duration_sec") or duration)))
        plan_beats = plan_item.get("beats") or []
        beat_lines = "\n".join(
            f"- 第{b.get('chapter')}章《{b.get('title')}》（爽点：{b.get('satisfaction_tag')}，权重 {b.get('conflict_weight')}/10）："
            f"{str(b.get('summary') or '')[:160]}"
            for b in plan_beats
            if isinstance(b, dict)
        )
        plan_prompt = (
            "【本集自动分集计划（按知识图谱高冲突节拍压缩；不是按字数分集）】\n"
            f"- 本集目标时长：{duration} 秒（可变时长，不固定；按本集容量铺满核心剧情，不注水）。\n"
            f"- 压缩章节：{plan_item.get('chapters') or '见下'}\n"
            "- 本集只围绕以下高冲突节点重构戏剧，删掉低价值铺垫和心理描写；其他事件仅作必要过场：\n"
            f"{beat_lines}\n"
            "- 必须在本集内完成这些节点的触发/升级/反转，并在结尾留下下一集钩子；不得按原著时间线平铺。"
        )
        extra_prompt = (str(extra_prompt or "").strip() + "\n" + plan_prompt).strip()
    hook_key = str(opening_hook or "").strip() if int(episode_number) == 1 else ""
    allow_voiceover = opening_hook_allows_voiceover(hook_key)
    hook_block = opening_hook_prompt(hook_key, duration)
    if hook_block:
        extra_prompt = (str(extra_prompt or "").strip() + "\n" + hook_block).strip()
    voice_limit = 2 if hook_key == "world_prologue" else 1
    inner_note = (
        "本集允许少量角色本人内心OS：scene.dialogue 的 kind 写 inner，character 仍是本人在场角色名；"
        "内心OS是画外音、不对口型，不得替代现场对白，整集最多2句。"
    )
    if allow_voiceover:
        voice_condition = (
            "角色音色音频会作为后续视频生成的参考输入，视频模型让在场人物真实开口并做口型同步；平台不做成片 TTS 配音。"
            f"本集允许最多 {voice_limit} 句第一人称开场画外音，必须在 scene.dialogue 中把 character 写成“画外音”，kind 写 voiceover，不对口型。"
            + inner_note
            + "不要写其他旁白、对不在场人物说的话。"
        )
        dialogue_rule_main = (
            "6. 台词只由在场人物说出，或标记为角色本人内心OS/开场画外音；同一句话不能在不同场/不同镜头重复；不得改变人物关系，不得编造原著没有的关键事实和人物姓名。"
        )
    else:
        voice_condition = (
            "角色音色音频会作为后续视频生成的参考输入，视频模型让在场人物真实开口并做口型同步；平台不做成片 TTS 配音。"
            + inner_note
            + "不要写画外音、旁白或对不在场人物说的话。"
        )
        dialogue_rule_main = (
            "6. 台词只由在场人物说出，或标记为角色本人内心OS；同一句话不能在不同场/不同镜头重复；不得改变人物关系，不得编造原著没有的关键事实和人物姓名。"
        )
    hidden_info_rule = (
        "8. 主角隐藏信息必须在场外化：如果原著主角带有重生、穿越、预知、隐藏身份、特殊记忆或秘密目标，第一集必须用一个可见动作、道具、反应或一句短台词让观众意识到“她带着什么信息、为什么此刻非做不可”。不能只写在 summary 或场次动作里，也不能只靠其他旁白或内心独白；本集允许的“画外音”可以承担身份自述，但不要写成大段背景解说；不要硬加原著没有的设定。"
        if allow_voiceover
        else "8. 主角隐藏信息必须在场外化：如果原著主角带有重生、穿越、预知、隐藏身份、特殊记忆或秘密目标，第一集必须用一个可见动作、道具、反应或一句短台词让观众意识到“她带着什么信息、为什么此刻非做不可”。不能只写在 summary 或场次动作里，也不能靠旁白或内心独白；不要硬加原著没有的设定。"
    )
    # 通用改编总纲：每集 5-7 场、每场 2-3 镜、全集 12-18 镜。
    # 采用 6 场；短集 2 镜/场（12 镜），长集 3 镜/场（18 镜）。
    num_scenes = 6
    per_scene = max(8.0, duration / num_scenes)
    shots_per_scene = 3 if per_scene >= 8 else 2
    total_shots = num_scenes * shots_per_scene
    # 有来有回的对话：6 场每场 4 句（24 句）或每场 6 句（36 句），
    # 24 句对应 12 镜×2 句，36 句对应 18 镜×2 句。
    target_lines = target_lines_for_shots(total_shots)
    target_dialogue_chars = max(round(duration * 2.2), target_lines * 8)
    season = season_context(db, project)
    season_zh = season["zh"]
    all_voice_profiles = voice_profiles(db, project.id)
    skills_enabled = as_bool(runtime.get("story_skills_enabled"), True)
    script_skill_block = skill_prompt("script") if skills_enabled else ""
    shot_skill_block = skill_prompt("shots") if skills_enabled else ""

    query = f"{novel.title} {novel.synopsis} 第{episode_number}集 主要剧情与人物冲突 {extra_prompt}".strip()
    await report(0.05, "检索世界观与原文资料")
    ctx = await build_context(db, novel, query, runtime, project=project, before_episode=episode_number)
    world_text = ctx["text"]

    await report(0.15, "生成剧本场景与对白")
    schema = (
        '{"title": "本集标题", "summary": "本集剧情梗概60字内", "hook": "开头钩子30字内", '
        '"cliffhanger": "结尾悬念钩子30字内", "scenes": [{"no": 1, "title": "场景标题", '
        '"interior": "内或外", "location": "地点", "time_of_day": "时间", "action": "画面与动作描述100字内", '
        '"dialogue": [{"character": "人物名（内心OS时仍写本人名）", "kind": "spoken 或 inner 或 voiceover", "parenthetical": "情绪或动作提示，可为空", "text": "台词"}], '
        '"notes": "备注"}]}'
    )
    revision_block = (
        "\n【ReAct 定向修订模式】这不是重新创作，而是对上一版剧本的定向修订。"
        "除【额外要求】里列出的问题外，尽量保持原有场景顺序、人物关系、已经通过的台词和动作；"
        "只修改问题涉及的台词、动作、因果或结尾选择，不得把整集换成另一个故事。\n"
        if revision_mode
        else ""
    )
    script_prompt = f"""你是华语竖屏短剧行业最顶级的导演兼编剧：既懂商业类型的钩子与反转，也懂潜台词、动作和沉默的力量。请把下面这部小说改编成第{episode_number}集微短剧剧本。
{SCREENWRITER_MASTER}
{revision_block}

【制作条件】
- 风格：{style}；画幅：{project.format}（{project.aspect_ratio}）；本集约 {duration} 秒；共 {num_scenes} 场戏，每场约 {per_scene:.0f} 秒；文字剧本目标约 300–800 字（以对白和关键动作为主）。
- 本集将拆成每场 {shots_per_scene} 个镜头（每镜 3-15 秒；按本集计划时长拆）。每个镜头会**单独生成一段视频**，并给视频模型提供该镜头的**首帧和尾帧**，镜头之间用硬切剪辑；每个镜头必须能在几秒内完成一个连续动作，并给下一镜留下可承接的尾帧状态。
- {voice_condition}
- 竖屏预算限制：每场最多 2-3 个主要人物；背景人群可以存在但应虚化，避免复杂多人调度；避免必须拍清楚的手部特写（递钥匙、捏印章、写字等）；不要把关键剧情放在需要看清的牌匾、纸条、账本文字上（AI 难以稳定生成中文文字），把信息写进台词、动作和人物反应。
- 季节与服装连续性：{season_zh or '保持人物服装、季节、天气、场景和道具前后一致'}。

【导演/编剧标准（必须达到）】
1. 戏剧结构：每一场都必须有人物欲望、阻碍、行动和局面变化；场末局面或人物关系必须发生变化。整集开头 3 秒要有视觉钩子，结尾必须有一个明确反转或悬念钩子。
2. 少说多做：能用动作、道具、停顿、眼神、沉默完成的，绝不写成台词。禁止用台词解释双方都知道的事，禁止让人物复述刚发生的事，禁止让人物替观众做剧情简介。
3. 潜台词与人物声口：台词要符合人物身份、年龄、性格和关系；每个人说话方式不同；禁止“事情没那么简单”“不是你想的那样”这类空泛套话，改成一个具体动作、物件或信息。
4. 台词量：每场 4–6 句，**必须有来有回**：至少两轮交手（A 说→B 回应→A 再回应→B 再回应），禁止一人一句就切场；全集合计约 {target_lines} 句，对白总字数约 {target_dialogue_chars}–{round(target_dialogue_chars * 1.6)} 字。每句 8–24 个汉字，整集 1–5 字短句占比不超过 30%；台词不能只靠停顿和动作凑时长，每句都要回应上一句、推动关系或暴露意图；没有对白的场次最多 1 场。
5. 一场戏一个时空：每场只用一个地点、一段连续时间；`interior` 必须与场次内容一致；不要把多个地点或多个时间段塞进一场。
6. {dialogue_rule_main[3:]}
7. 动作只写物理上可执行、AI 视频能拍出来的画面；不要依赖“文字清晰可读”来推进剧情；关键信息用台词、表演或道具状态（开盖、递钥匙、烧焦痕迹等）表达。
8. {hidden_info_rule[3:]}
9. 目标与代价：本集前 30 秒让观众明确主角要什么、失败会失去什么；阻力必须给主角造成实际后果或代价（被阻拦、被羞辱、失去物件、被推得踉跄等），不能只是口头劝阻或让主角无障碍走位。结尾悬念之前，主角必须做出本集自己的选择或行动，不能只停在配角提问而主角无回应。
10. **第一集可理解性（硬要求）**：观众在前 30 秒必须能听懂“谁、在哪里、想要什么、谁在阻拦、失败会失去什么、这集结尾要看什么”。允许用 1 句克制的内心 OS 交代最必要的前史（如“三年前我娘被赶出食巷，今晚聚味楼要用她的方子赴灶脉会”），但禁止用整段旁白把剧情讲完。每个场景转换必须有可见因果触发：出门/推门/听见铁器声/追出去，不能上一场还在灶房、下一场人已经站在后巷却没有任何动作或声音过渡；关键人物和物件第一次出现时，要让观众知道他/它和主角的关系。
11. **空间与距离（硬要求）**：每场先想清楚平面图：门、墙、灶台、煤棚、人物站位与距离。人物距离必须符合剧情：说悄悄话/藏身/偷听时，说话人和目标角色之间必须有可信的物理距离（至少数步到十步外）、遮挡（墙、煤堆、门后）或背向；禁止让两个小孩贴着搬锅的梁三斗说“方子”的秘密。需要表现距离时，明确写“躲在矮墙后，离梁三斗约十步/8-10 米”，不要只写“在煤棚外”。

【短剧黄金30秒开场铁律（最高优先级，优先于文学氛围）】
1. **0-3 秒**：冷开场直接给强视觉/强音效/强事件冲击（灾难、火光、尸体、血物、异象、冲突瞬间、危险物件等），**禁止**空镜、雪景/街景铺陈、人物站在原地看着牌匾、人物慢走、汽车缓缓停下、先来一段慢对白。第一镜必须自带信息或情绪钩子；可以无对白，但不能无事件。
2. **3-10 秒**：用 2-3 个快切镜头或高密度对白/字幕抛出“全城/全族/全公司都被卷入的公共事件”和明确利害（生死、赏罚、名额、期限、稀缺物、旧案重查）；观众 10 秒内必须知道“这集要看什么”，不要先做人物小传或世界观讲解。
3. **10-20 秒**：把主角从人群/事件中单独拎出来制造反差：众人都在抢/逃/慌/沉默，只有主角停住、知道内情、或做出反常动作；用一个动作或物件亮出主角的特殊信息差、秘密、身份或“金手指”（按原著来，不要硬加穿越、系统、重生）。
4. **20-30 秒**：再给一次信息升级或危机/小反转，用一句没说完的话、一个被打断的动作或一个意外物件卡住，形成强钩子；不要把核心信息在 30 秒前全部讲完。
5. **前 30 秒信息密度**：至少 2 个新信息点、1 次人物反差、1 次反转/危险升级；台词/字幕每句尽量 ≤18 字；优先快切、近景/特写、局部物件，不要用长段慢对白交代背景。
6. 以上结构要适配本剧题材与原著事实：没有“修仙/穿越/金手指”的题材，就用“公共危机 + 旧案秘密 + 主角身份反差 + 关键物件（铁盒/铜印/账册/照片/尸体）”来达到同等强度，不能生硬照搬仙侠或穿越情节。

【通用改编总纲（最高优先级）】
- 本集 6 场（平台按 5-7 场范围控制）、每场 2-3 镜、全集 12-18 镜；每场必须是一个完整戏剧单元。
- 每集前 3 秒必须给权重 8 分以上的强钩子；若本集计划里没有 8+，优先从全局高冲突池前置/合并一个 8+ 节点；整部小说都没有 8+ 时，用本集最高权重节点的最强事件形态，禁止凭空编造。
- 权重 3 分以下的铺垫冗余内容不进入本集独立节拍；权重 4-7 做升级与揭示，8-10 优先做开场钩子/反转/打脸/护亲/绝境。
- 结尾必须留明确悬念或新问题；全集按指定单集时长和自动分集计划推进，不注水。
- 本集是“有来有回”的对话戏：每场至少 4 句、最多 6 句，不能一人一句就切场；每个镜头最多承载 2 句短台词。

{script_skill_block}

【短剧改编选材规则（必须执行）】
- 世界观资料里的事件/关系带有 `【权重 N/10｜爽点：标签】`；权重 1–2 的铺垫冗余内容不进入本集独立节拍；权重 3 只做过场；权重 4–7 做升级与揭示；权重 8–10 优先做开场钩子、羞辱、打脸、身份曝光、护亲救急或绝境反转，不要平均分配戏份。
- 本集至少有一个核心冲突/反转必须来自【高冲突池】中可用的最高权重节点；优先从全局高冲突池前置/合并一个权重 8+ 节点作为开场或核心反转；只有全篇小说都没有 8+ 时，才使用本集最高权重（≥3）节点。原著早期只有日常铺垫时，可以把后面的高冲突事件前置、合并，或提取其冲突关系改写进本集，不能整集只写低权重日常流水账。
- 必要时可把原著事件提前、合并或重排来形成单集情绪捶打；但主角目标、人物关系和因果必须成立，改编应围绕“爽点标签”重新组织，而不是照时间线做流水账。
- 资料中的【爽点/高冲突池】就是优先候选；选不到足够的高权重节点时，再从原文片段里补冲突。

【世界观与原文资料】
{world_text}
【额外要求】{extra_prompt or '忠实原著精神，节奏紧凑，冲突鲜明，结尾留钩子。'}

只输出一个合法的 JSON 对象，结构如下（不要 markdown 代码块，不要解释）：
{schema}"""

    data = await _call_json(
        llm,
        [
            {
                "role": "system",
                "content": "你是顶级中文短剧导演兼编剧，以罗伯特·麦基《故事》的鸿沟、对抗力量、危机两难和人物真实本性为创作核心；严格只输出合法 JSON。",
            },
            {"role": "user", "content": script_prompt},
        ],
        temperature=0.35 if revision_mode else 0.75,
        num_predict=5600,
        retries=2,
    )
    if not isinstance(data, dict) or not isinstance(data.get("scenes"), list) or not data["scenes"]:
        raise RuntimeError("模型没有返回有效的剧本场景")

    scenes_data: list[dict[str, Any]] = []
    for i, raw_scene in enumerate(data["scenes"][: num_scenes + 2], start=1):
        if not isinstance(raw_scene, dict):
            continue
        dialogue_items = _dedupe_dialogue_items(_clean_dialogue(raw_scene.get("dialogue")), limit=6)
        scene_data = {
            "no": i,
            "title": str(raw_scene.get("title") or f"场景{i}")[:120],
            "interior": "外" if str(raw_scene.get("interior") or "").strip().startswith("外") else "内",
            "location": str(raw_scene.get("location") or "未知地点")[:80],
            "time_of_day": str(raw_scene.get("time_of_day") or "日")[:40],
            "action": str(raw_scene.get("action") or "")[:800],
            "dialogue": dialogue_items,
            "notes": str(raw_scene.get("notes") or "")[:300],
        }
        scene_data["interior"] = _scene_interior_guard(scene_data["interior"], scene_data)
        scenes_data.append(scene_data)
    scenes_data = scenes_data[:num_scenes]

    # 收集人物外形描述，保证镜头提示词里的角色一致
    from .models import Entity

    entities = db.execute(select(Entity).where(Entity.novel_id == novel.id)).scalars().all()
    char_desc = {e.name: (e.description or "")[:100] for e in entities if e.type == "character"}

    shots_by_scene: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    used_dialogue: set[str] = set()
    for idx, sc in enumerate(scenes_data):
        await report(
            0.25 + 0.6 * idx / max(1, len(scenes_data)),
            f"拆解分镜 第{idx + 1}/{len(scenes_data)} 场",
        )
        names = {d["character"] for d in sc["dialogue"] if d["character"]} | set(range(0))
        chars = [f"{n}：{char_desc[n]}" for n in names if n in char_desc]
        scene_voice_block = voice_block_text(
            [p for p in all_voice_profiles if p.get("name") in names]
        )
        scene_shots = await _make_shots(
            llm,
            project,
            sc,
            per_scene,
            style,
            chars,
            season_zh,
            used_dialogue,
            shot_skill_block,
            allow_voiceover=allow_voiceover,
            opening_hook=hook_key,
            voice_profile_block=scene_voice_block,
        )
        shots_by_scene.append((sc, scene_shots))

    await report(0.9, "保存剧本与分镜")
    episode = db.execute(
        select(Episode).where(Episode.project_id == project.id, Episode.number == episode_number)
    ).scalar_one_or_none()
    if episode is None:
        episode = Episode(id=new_id("ep"), project_id=project.id, number=episode_number)
        db.add(episode)
        db.flush()
    else:
        old_scene_ids = [
            sid for sid in db.execute(select(Scene.id).where(Scene.episode_id == episode.id)).scalars().all()
        ]
        if old_scene_ids:
            db.execute(delete(Shot).where(Shot.episode_id == episode.id))
            db.execute(delete(Scene).where(Scene.episode_id == episode.id))
            db.flush()
        # 重新生成剧本后，旧的成片/字幕/镜头素材记录失效
        db.execute(delete(MediaAsset).where(MediaAsset.episode_id == episode.id))
        db.flush()

    episode.title = str(data.get("title") or f"第{episode_number}集")[:120]
    episode.summary = str(data.get("summary") or "")[:600]
    episode.hook = str(data.get("hook") or "")[:300]
    episode.cliffhanger = str(data.get("cliffhanger") or "")[:300]
    episode.status = "分镜"
    episode.duration_sec = duration
    # 剧本/分镜一旦重写，旧的分镜提示词与导演提示词审查即失效
    episode.cinematic_prompts = []
    episode.cinematic_review = {}

    created_scenes: list[Scene] = []
    created_shots: list[Shot] = []
    global_shot_no = 0
    for sc, shot_list in shots_by_scene:
        scene = Scene(
            id=new_id("scn"),
            project_id=project.id,
            episode_id=episode.id,
            no=sc["no"],
            title=sc["title"],
            interior=sc["interior"],
            location=sc["location"],
            time_of_day=sc["time_of_day"],
            action=sc["action"],
            dialogue=sc["dialogue"],
            notes=sc["notes"],
        )
        db.add(scene)
        db.flush()
        created_scenes.append(scene)
        for si, shot in enumerate(shot_list, start=1):
            global_shot_no += 1
            s = Shot(
                id=new_id("sht"),
                project_id=project.id,
                episode_id=episode.id,
                scene_id=scene.id,
                no=global_shot_no,
                size=shot.get("size", "中景"),
                angle=shot.get("angle", "平视"),
                movement=shot.get("movement", "固定"),
                duration=float(shot.get("duration", 4) or 4),
                description=shot.get("description", ""),
                dialogue=shot.get("dialogue", ""),
                sfx=shot.get("sfx", ""),
                image_prompt=shot.get("image_prompt", ""),
                video_prompt=shot.get("video_prompt", ""),
                status="待生成",
            )
            db.add(s)
            created_shots.append(s)
    db.flush()
    asset_stats = sync_episode_assets(db, project, episode)
    project.status = "开发中"
    db.commit()
    await report(1.0, "剧本生成完成")
    return {
        "episode_id": episode.id,
        "title": episode.title,
        "scenes": len(created_scenes),
        "shots": len(created_shots),
        "assets": asset_stats,
        "retrieval": {"stats": ctx["stats"], "warning": ctx["warning"]},
    }


def _fallback_shots(
    scene: dict[str, Any],
    per_scene: float,
    style: str,
    seen_dialogue: set[str] | None = None,
) -> list[dict[str, Any]]:
    dialogue = scene.get("dialogue") or []
    shots_wanted = max(2, min(4, math.ceil(len(dialogue) / 2)))
    action_parts = _split_action_parts(
        scene.get("action") or scene.get("title") or "人物对话",
        target=shots_wanted,
    )
    shots: list[dict[str, Any]] = []
    for i in range(shots_wanted):
        part = action_parts[i] if i < len(action_parts) else ""
        pair = dialogue[i * 2:i * 2 + 2]
        dlg = "\n".join(
            format_line(
                d.get("character"),
                d.get("text", ""),
                dialogue_kind_from_scene_item(d),
            )
            for d in pair
            if isinstance(d, dict)
        )
        base = f"{style}，{scene.get('location', '')}，{scene.get('time_of_day', '')}，{part}"
        shots.append(
            {
                "size": "中景" if i == 0 else "近景",
                "angle": "平视" if i == 0 else "过肩",
                "movement": "固定",
                "duration": 4.0,
                "description": part[:180],
                "dialogue": dlg,
                "sfx": "环境声，轻微动作声" if i == 0 else "环境声，轻微呼吸声",
                "image_prompt": base[:800],
                "video_prompt": part[:120],
            }
        )
    _fit_shot_durations(shots, per_scene)
    _enforce_scene_dialogue(scene, shots, seen_dialogue if seen_dialogue is not None else set())
    _append_missing_dialogue(scene, shots)
    # 兜底也要满足“逐镜头五段式提示词”，不能退回一句话动作摘要
    for shot in shots:
        shot["video_prompt"] = "\n".join(
            [
                f"0.0-{shot['duration']:.0f} 秒",
                f"场景环境：{scene.get('location', '')}，{scene.get('time_of_day', '')}；{scene.get('action', '')[:180]}",
                f"镜头设计：{shot['size']}，{shot['angle']}，{shot['movement']}；焦点落在人物动作与表情，首尾帧保持动作连贯。",
                f"可见动作：{shot.get('description', '')}；手指和道具保持完整、不穿模。",
                f"台词和语气/环境声：{shot.get('dialogue') or '无台词'}；环境声与动作声：{shot.get('sfx') or '环境声'}。",
                "光影布光：按本场自然光与项目风格保持主光、轮廓光和暗部层次连续，画面带细腻胶片颗粒。",
            ]
        )
    return shots


async def _make_shots(
    llm: Any,
    project: Project,
    scene: dict[str, Any],
    per_scene: float,
    style: str,
    char_desc: list[str],
    season_zh: str = "",
    seen_dialogue: set[str] | None = None,
    skill_block: str = "",
    allow_voiceover: bool = False,
    opening_hook: str = "",
    voice_profile_block: str = "",
) -> list[dict[str, Any]]:
    dialogue_text = "\n".join(
        (
            f"{format_line(d['character'], d['text'], dialogue_kind_from_scene_item(d))}"
            + (f"（{d['parenthetical']}）" if d.get("parenthetical") else "")
        )
        for d in scene.get("dialogue", [])
    )
    target_sec = int(round(per_scene))
    shots_wanted = max(2, min(4, math.ceil(len(scene.get("dialogue") or []) / 2)))
    if target_sec >= 14:
        shots_wanted = max(shots_wanted, 3)
    opening_note = ""
    if scene.get("no") == 1:
        if opening_hook == "world_prologue":
            opening_note = (
                "\n【本集开场钩子：序章式·世界先立】这是全集第 1 场：可以先用世界奇观、天象、御剑、地点或公共事件画面开场；"
                "镜头 1 仍必须在 3 秒内给强视觉+强声音，不得纯空镜拖延；主角本场可以不出场。"
                "本场按“世界奇观/公共事件 → 群众利益与欲望 → 低位主角”的顺序拆，不要提前让主角解决冲突。\n"
            )
        else:
            opening_note = (
                "\n【开场铁律】这是全集第一个镜头：前 3 秒必须直接给强视觉/强音效/强事件冲击，"
                "禁止空镜、看牌匾、人物站立/走路、汽车缓缓停下等慢铺垫；镜头 1 必须立即出现异常、冲突、危险或悬念物件。"
                "本场/前 30 秒按“0-3s 强钩子 → 3-10s 公共事件与明确利害 → 10-20s 主角反差/秘密 → 20-30s 反转断句”拆。\n"
            )
    voice_block = (
        "\n【本集允许画外音与内心OS】本场对白中 character 为“画外音”的句子必须原样保留到镜头 dialogue（可写“画外音：……”），不对口型；"
        "本场 kind=inner 的角色内心OS必须保留“角色名（内心OS）：台词”，写作画外音、不对口型；不要把它们改成现场开口对白。不要新增其他旁白/内心独白。\n"
        if allow_voiceover
        else ""
    )
    dialogue_rule = (
        "台词只能原样使用本场对白（含 kind=inner 的内心OS）；一句话只能出现在一个镜头里，禁止重复、改写、合并或编造；每个镜头最多 2 句（每句一行）；"
        "内心OS必须保留“（内心OS）”标记；本场“画外音”必须保留，不对口型；不在场的人不得说话。"
        if allow_voiceover
        else "台词只能原样使用本场对白（含 kind=inner 的内心OS）；一句话只能出现在一个镜头里，禁止重复、改写、合并或编造；每个镜头最多 2 句（每句一行）；"
        "内心OS必须保留“（内心OS）”标记；不在场的人不得说话，不得编造画外音/旁白。"
    )
    video_voice_rule = (
        "台词和语气/环境声：说话人、固定音色名、声线、语气、语速、停顿、口型同步，环境声与动作声；本镜说话人如在上方【角色固定音色】中有档案，必须沿用其固定音色，不得换声线；"
        "真实开口说话必须写“开口说、口型同步”；内心OS必须写“内心OS、画外音、嘴唇闭合、不对口型”；画外音不对口型；无台词时写“无台词”，不写配乐；"
        if allow_voiceover
        else "台词和语气/环境声：说话人、固定音色名、声线、语气、语速、停顿、口型同步，环境声与动作声；本镜说话人如在上方【角色固定音色】中有档案，必须沿用其固定音色，不得换声线；"
        "真实开口说话必须写“开口说、口型同步”；内心OS必须写“内心OS、画外音、嘴唇闭合、不对口型”；无台词时写“无台词”，不写配乐、旁白；"
    )
    prompt = f"""你是顶级短剧导演兼分镜师。请把这一场戏拆成 {shots_wanted} 个镜头（每个镜头 3-15 秒，本场总时长约 {target_sec} 秒）。
{opening_note}
{voice_block}
{skill_block}

【风格】{style}；画幅 {project.format}（{project.aspect_ratio}）
【场景】{scene.get('interior', '')}景 · {scene.get('location', '')} · {scene.get('time_of_day', '')} · {scene.get('title', '')}
【场次动作】{scene.get('action', '')}
【连续性规则】{season_zh or '人物服装、季节、天气、场景和道具必须在所有镜头中前后一致'}
【本场对白（只能原样使用，说话人不得改）】
{dialogue_text or '（本场无对白）'}
【人物形象（保持一致性）】
{chr(10).join(char_desc) if char_desc else '（按对白人物名保持气质统一）'}
{voice_profile_block}

【制作方式】本场 {shots_wanted} 个镜头会**逐个单独生成视频**：每个镜头都提供首帧和尾帧，镜头之间用硬切剪辑。每一镜必须写清“首帧从什么状态开始、尾帧停在什么状态”，并让下一镜的首帧状态严格承接上一镜尾帧；同一动作不能重复做两遍，同场保持统一的空间轴线和人物左右关系。

【硬性要求】
1. 镜头数量 {shots_wanted} 个；每个镜头 3-15 秒整数秒；合计尽量等于 {target_sec} 秒；绝不写 1-2 秒的闪切镜头。
2. 一个镜头只完成一个连续动作或一个反应。禁止把“推门+迎出+走出+递钥匙”两个以上连续动作塞进同一个镜头；需要多个动作就拆到相邻镜头。
3. 4-6 秒镜头只够一个短动作或一句短台词，不要把大量信息塞进去。
4. {dialogue_rule}
   - 拆分示例：场次动作“她推门进来，他迎上去，接过茶盏，递出钥匙，她转身离开”不能写成一个镜头；应拆成“1 她推门进来”“2 他递出钥匙”“3 她转身离开”三个镜头。禁止用一个镜头覆盖整场动作，再补一个重复反应镜头。
5. 每个镜头必须有 `sfx`（环境声或动作声），声音会随视频同步生成；不要在 sfx 里写 BGM。
6. `image_prompt` 必须用英文写单帧：清楚描述人物、服装、场景、关键道具、构图和光线；**ARRI 65mm IMAX film still，白天黄金时刻/夜晚冷月光，体积光与胶片颗粒**；不能含对白、可读文字、字幕、水印；只能写一个瞬间，不能把多个连续动作写进一张静态图；避免需要精细手指动作的特写。
7. `video_prompt` 是本镜头的逐镜头导演级视频提示词，不是动作摘要。必须用中文严格写成以下五段（按顺序换行；开头用 `0.0-本镜时长 秒`）：
   场景环境：空间、时间、天气、建筑/陈设/材质，人物服装站位与关键道具，前中后景层次；
   镜头设计：景别、具体焦段 mm、机位在场景何处/距主体多远/离地高度/朝向/轴线哪侧、镜头运动及触发节点、焦点落点与转移、首帧与尾帧构图；必须写清摄影机运动如何重新组织构图；
   可见动作：按“准备—启动—发展—关键动作—反馈—结束”写清重心、方向、速度、幅度、手部与道具、视线与呼吸；近景按“内在动机+眼神+呼吸+面部细节+姿态+声线”，全景按“目标+站位+动作拆解+重心+手部道具+视线+镜头调度”；手指和道具全程完整、不穿模；
   {video_voice_rule}
   光影布光：主光/辅光/逆光/实用光的方向、色温、明暗对比、轮廓光、体积光、反射、胶片颗粒；IMAX 65mm 质感，白天黄金时刻/夜晚冷月光，必须与场景时间及前后镜头连续。
   要求：单镜 500–900 字，信息密度达到专业电影分镜/摄影通告单；不得新增人物、地点、关键道具或台词；不得出现字幕、水印、可读文字；不要写 @图 编号（脚本阶段还没有素材编号）。
8. 同一场镜头之间要有明显景别/角度/运镜变化，不要全是固定中景；上一个镜头的动作结果、道具位置、人物情绪要在下一个镜头延续；统一 IMAX 65mm 胶片质感。
9. 道具必须有来源和去向；谁拿着关键道具、放在哪里必须写清楚。
10. **空间与距离（硬要求）**：`description` 必须写清人物站位、人物之间距离（如“两人相距约一步/1米”“矮墙后到梁三斗约十步/8-10米”）、遮挡物（墙、煤堆、门框、灶台）以及目标人物是背对还是面向。需要说秘密/藏身/偷听时，必须让人物处于可信的安全距离和遮挡后；禁止把说秘密的人放在无关角色伸手可及处。若写不出安全距离，就改调度：退到墙后、用长焦/前景遮挡，不要让角色贴近目标。
11. **机位（硬要求）**：`description` 与 `video_prompt` 必须写清摄影机在场景中的具体位置（如“机位在矮墙外侧、距兄妹约1.8米、离地1.2米、朝巷尾”）、景别、焦段、机位高度/角度、镜头运动及触发点；同场保持轴线与左右关系。禁止“某个角度”“适当机位”等模糊写法。

输出 JSON：{{"shots": [{{"no": 1, "size": "全景/中景/近景/特写等", "angle": "平视/俯拍/仰拍/过肩等", "movement": "固定/缓推/缓拉/横移/跟随", "duration": 整数秒, "description": "中文画面与一个连续动作，120字内，含人物站位/距离/遮挡", "dialogue": "角色名[（内心OS）]：台词（可为空；最多2句，2句时换行分隔；内心OS必须保留（内心OS）标记，但不得加普通情绪括号）", "sfx": "环境声/动作声", "image_prompt": "English prompt for a photorealistic 1930s Republic-era China film still, single frozen moment, describe people wardrobe props setting composition and light, no readable text, no watermark", "video_prompt": "中文逐镜头导演级提示词：0.0-本镜时长 秒\\n场景环境：...\\n镜头设计：...\\n可见动作：...\\n台词和语气/环境声：...\\n光影布光：..."}}]}}
要求：
- dialogue 只能使用本场对白里已有的说话人和台词；不得改说话人、不得编造；一句话只能出现一次；
- 只能输出合法 JSON，不要 markdown 代码块或解释。"""

    try:
        data = await _call_json(
            llm,
            [
                {"role": "system", "content": "你是顶级短剧导演兼分镜师，按 IMAX 65mm 电影视听语言与首尾帧连续性设计；只输出合法 JSON。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.65,
            num_ctx=16384,
            num_predict=6500,
            retries=1,
        )
        raw_shots = data.get("shots") if isinstance(data, dict) else None
        shots: list[dict[str, Any]] = []
        if isinstance(raw_shots, list) and raw_shots:
            for s in raw_shots[:shots_wanted]:
                if not isinstance(s, dict):
                    continue
                desc = str(s.get("description") or "").strip()
                if not desc:
                    continue
                dur = float(s.get("duration") or 4)
                dur = max(4.0, min(15.0, dur))
                image_prompt = str(s.get("image_prompt") or "").strip() or (
                    f"{scene.get('location', '')}，{scene.get('time_of_day', '')}，{desc}"
                )
                cleaned_dialogue = _clean_shot_dialogue(s.get("dialogue"), scene.get("dialogue", []))
                shots.append(
                    {
                        "size": str(s.get("size") or "中景")[:20],
                        "angle": str(s.get("angle") or "平视")[:20],
                        "movement": str(s.get("movement") or "固定")[:20],
                        "duration": dur,
                        "description": desc[:400],
                        "dialogue": cleaned_dialogue[:400],
                        "sfx": str(s.get("sfx") or "环境声")[:100],
                        "image_prompt": image_prompt[:900],
                        "video_prompt": (str(s.get("video_prompt") or desc))[:6500],
                    }
                )
        if shots:
            if len(shots) == 1:
                # 只返回一个镜头通常意味着它把整场动作塞进去了，改用按动作句拆分的兜底方案
                return _fallback_shots(scene, per_scene, style, seen_dialogue)
            _fit_shot_durations(shots, per_scene)
            _enforce_scene_dialogue(scene, shots, seen_dialogue if seen_dialogue is not None else set())
            _append_missing_dialogue(scene, shots)
            return shots
    except Exception:
        pass
    return _fallback_shots(scene, per_scene, style, seen_dialogue)


async def review_episode_script(
    db: Session,
    project: Project,
    episode: Episode,
    runtime: dict[str, Any],
    history_context: str = "",
) -> dict[str, Any]:
    """用《故事》技能清单审查当前剧本，只给诊断和修改建议，不改写数据库。"""
    scenes = db.execute(
        select(Scene).where(Scene.episode_id == episode.id).order_by(Scene.no)
    ).scalars().all()
    shots = db.execute(
        select(Shot).where(Shot.episode_id == episode.id).order_by(Shot.no)
    ).scalars().all()
    shots_by_scene: dict[str, list[Shot]] = {}
    for shot in shots:
        shots_by_scene.setdefault(shot.scene_id, []).append(shot)

    from .models import Novel

    novel = db.get(Novel, project.novel_id)
    novel_title = novel.title if novel else ""
    plot_lines = [
        f"项目：{project.title}",
        f"原著：{novel_title}",
        f"第{episode.number}集：{episode.title}",
        f"本集时长：{episode.duration_sec} 秒",
        f"梗概：{episode.summary}",
        f"开头钩子：{episode.hook}",
        f"结尾悬念：{episode.cliffhanger}",
    ]
    for sc in scenes:
        plot_lines.append("")
        plot_lines.append(
            f"--- 第{sc.no}场《{sc.title}》 {sc.interior}景 / {sc.location} / {sc.time_of_day} ---"
        )
        plot_lines.append(f"场次动作：{sc.action}")
        for d in sc.dialogue or []:
            kind_label = "内心OS" if dialogue_kind_from_scene_item(d) == "inner" else ("画外音" if dialogue_kind_from_scene_item(d) == "voiceover" else "")
            prefix = f"{d.get('character', '')}{'（' + kind_label + '）' if kind_label else ''}"
            plot_lines.append(f"{prefix}（{d.get('parenthetical', '')}）：{d.get('text', '')}")
        for sh in shots_by_scene.get(sc.id, []):
            plot_lines.append(
                f"镜头{sh.no}：{sh.size}/{sh.angle}/{sh.movement}，{sh.duration:g}s；画面：{sh.description}；"
                f"台词：{sh.dialogue or '无'}；音效：{sh.sfx or '无'}"
            )

    script_text = "\n".join(plot_lines)
    llm = make_script_llm(runtime)
    prompt = f"""你是中文竖屏短剧的剧本医生，熟读故事结构、场景设计和人物压力理论。请用下面的技能清单审查当前这一集剧本。
不要重写整集，只指出能从文本中具体看到的问题，并给出可执行的修改建议。不要编造不存在的场景或台词。

{SCREENWRITER_MASTER}

{SCREENWRITER_REVIEW}

{review_prompt()}

{history_context}

【待审查剧本与分镜】
{script_text}

严格只输出一个 JSON 对象，结构如下：
{{
  "overall_score": 0到10的数字,
  "pass": true或false,
  "strengths": ["最多3条具体的优点"],
  "issues": [
    {{
      "scene_no": 场景编号,
      "shot_no": 镜头编号（可为null）,
      "skill": "命中的技能名称（从上面的清单中选）",
      "severity": "高/中/低",
      "problem": "具体问题，指出哪句台词、哪个动作或哪个因果断裂",
      "fix": "具体改法，不说空话"
    }}
  ],
  "priority_fix": "最多两句话，指出最该先改的一个问题",
  "reviewer_note": "可选的一句补充"
}}
要求：
- issues 按严重度排序，最多 8 条；没有问题时 issues 为空数组；
- 如果上方给出了 ReAct 历史上下文，请先对照此前版本：上一轮已修复的问题不要重复报告；上一轮未修复的问题要明确指出“仍未修复”；评分必须反映本轮相对上一轮是否真的进步，不能沿用上轮分数；
- 必须区分“文本中确实存在的问题”和“没有足够信息判断”，不要为了凑数挑刺；
- 重点检查：前3秒钩子、价值转折、主角欲望/障碍、鸿沟与递进纠葛、高潮/结尾是否由选择造成、对话潜台词。
- 必须区分真实开口对白与人物内心OS：内心OS必须是角色本人、明确标记、画外音不对口型，不能用内心OS替代现场交锋对白；不要把它误判成真实开口台词。
- 只能输出合法 JSON，不要 markdown 代码块或解释。"""
    report = await _call_json(
        llm,
        [
            {
                "role": "system",
                "content": "你是严谨的剧本医生；只依据提供的剧本和技能清单做诊断，不虚构，严格输出 JSON。",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.25,
        num_predict=2200,
        retries=1,
    )
    if not isinstance(report, dict):
        raise RuntimeError("技能审查没有返回有效的 JSON 对象")
    # 模型有时会给 6.5 分且带着高严重度问题仍判 pass=true；统一由平台质量门槛终裁。
    issues = report.get("issues") if isinstance(report.get("issues"), list) else []
    high_count = sum(
        1 for item in issues if isinstance(item, dict) and str(item.get("severity") or "").strip() == "高"
    )
    try:
        score = float(report.get("overall_score") or 0)
    except (TypeError, ValueError):
        score = 0.0
    if high_count or score < 7.0:
        if report.get("pass"):
            report["pass"] = False
            note = str(report.get("reviewer_note") or "").strip()
            threshold_note = "平台质量标准：无高严重度问题且评分≥7 才判定通过。"
            report["reviewer_note"] = f"{note} {threshold_note}".strip()
    return {
        "episode_id": episode.id,
        "episode_number": episode.number,
        "title": episode.title,
        "review": report,
    }
