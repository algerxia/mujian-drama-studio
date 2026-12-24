"""导演级多段视频提示词生成。

输出风格参考用户提供的多参考视频提示词：
- 每个「镜头」是一条 2–30 秒、可由多图参考视频模型生成的完整片段；
- 镜头内按时间段拆成分镜，每段含场景环境、镜头设计、可见动作、
  台词与语气/环境声、光影布光；
- 人物/场景/道具使用 @图 N 引用；若本场提供了角色 @音频 音色样本，
  该角色的台词必须使用对应 @音频 音色，并在台词段写清固定音色、语气和语速。

生成结果按「场次」分组、场次内按镜头序号保存到 `episodes.cinematic_prompts`，
不替代平台内部 RunningHub 多关键帧视频提示词。
"""
from __future__ import annotations

import re
from typing import Any, Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import SessionLocal
from .dialogue_utils import parse_dialogue_text
from .llm import make_script_llm
from .models import Episode, Project, Scene, Shot, StoryAsset
from .prompt_pack import DIRECTOR_MASTER, IMAX_STYLE_HEADER, PERFORMANCE_CAMERA_RULES
from .runtime import get_runtime
from .story_skills import as_bool, review_prompt, skill_prompt
from .utils import extract_json

MAX_GROUP_SECONDS = 25.0
ProgressCB = Callable[[float, str], Awaitable[None]]

STYLE_HEADER = (
    IMAX_STYLE_HEADER
    + "不要出现字幕，保持画风高度统一，不要配乐，只出现角色声音和环境音效。"
    "关键眼神和接触动作清楚可读；不要塑料磨皮，不要插画/动漫感。"
)

SYSTEM_PROMPT = """你是电影导演、摄影指导和 AI 视频提示词设计师。请把分镜脚本扩写成可直接交给“逐镜首尾帧视频模型”的导演级视频提示词。每个镜头会单独生成一段视频，并给模型提供该镜头的首帧和尾帧，镜头之间硬切剪辑。不要写成剧情梗概，不要只写一句动作概括。

""" + DIRECTOR_MASTER + "\n\n" + PERFORMANCE_CAMERA_RULES + """

【IMAX 65mm 视觉标准（强制执行）】
- 统一 ARRI 65mm 电影机、IMAX 胶片质感、细腻胶片颗粒与宽动态范围；不要写成普通 35mm 或手机质感。
- 白天/黄昏：黄金时刻暖金逆光 + 强轮廓光 + 太阳光束/丁达尔效应 + 体积光 + 暖橙金光 + 柔和焦外 + 复古暖调。
- 夜晚：清冷月光/烛火/灯火 + 银蓝轮廓光 + 薄雾 + 体积光 + 深阴影 + 明暗对照 + 冷暖对比 + 低饱和蓝绿/银色调。
- 每个镜头必须写清：摄影机起始位置（场景何处/距主体多远/离地高度/朝向/轴线哪侧）、焦段/光圈/景深、前后景层次、构图变化与运镜结束位置。
- 动作不能只写结果：要写准备—启动—发展—关键动作—反馈—结束，以及身体重心、方向、速度、幅度、手部与道具、视线和呼吸；近景写内在动机+眼神+呼吸+面部细节+姿态+声线；全景写目标+站位+动作拆解+重心+手部道具+视线+镜头调度。
- 所有镜头保持人物脸部、发型、服装、体型、道具、场景结构与光线的连续性；禁止换脸、换装、随机新增人物/道具。

只输出本场（当前场次）的分段正文，不要输出“镜头 N”、全局画风头、参考图清单、标题、解释、导演工作流或 Markdown 代码块。

每个时间段严格按以下顺序输出：
{start}-{end} 秒
场景环境：...
镜头设计：...
可见动作：...
台词和语气/环境声：...
光影布光：...

每个时间段都要写满：
- 场景环境：空间、时间、天气、建筑/陈设/材质、人物与道具的站位；不要只复述地点名。
- 镜头设计：景别、焦段（写具体 mm）、机位高度与角度、镜头运动、焦点的落点与转移、首帧与尾帧构图；明确这一镜怎么开始、怎么结束。
- 可见动作：人物走位、手势、表情与视线、接触和物理交互、衣料/风雪/尘土/器物等动态；手指和道具全程完整、不穿模；动作必须能从原分镜合理推导，不能改变剧情。
- 台词和语气/环境声：说话人、声线、语气、语速、停顿；**真实开口对白必须写“开口说出、口型同步”，人物内心OS必须写“内心OS、画外音、嘴唇闭合、不对口型”，画外音写“画外音、不对口型”**；写明环境声和动作声；无台词时写“无台词”并写声音；不要配乐。
- 光影布光：主光/辅光/逆光/实用光源的方向与色温、明暗对比、轮廓光、反射、体积光、胶片颗粒；必须与场景、时间和前后镜头一致。

硬性要求：
1. 使用给出的 @图 编号；如果给出 @音频 编号，对应角色必须使用该音色，并在台词段写明固定音色、语气和语速。真实开口对白口型同步；内心OS/画外音必须明确写“不对口型、嘴唇闭合”，不能被写成角色张嘴说话。没有提供的 @图/@音频 编号不能使用。人物、场景、道具必须与参考图和分镜一致。
2. 不新增主要人物、地点或关键道具；不改台词、剧情、人物关系；可以对动作、摄影、光线和声音做具体化。
3. 禁止出现字幕、水印、画面内可读文字；不要配乐。
4. 时间严格按给出的时间段写，不合并、不省略、不改变顺序。
5. 保持人物服装、道具位置、光线方向和场景结构连续。
6. 用可见、可执行的具体描述，不写“可能”“似乎”“适当”等模糊词。
7. 每个时间段的信息密度要达到专业电影分镜/摄影通告单水平，建议每段 250–600 字，重点写动作、摄影和光影，不要灌水。
8. **逐镜连续性硬规则**：每镜必须明确写出“首帧状态”和“尾帧状态”；下一镜首帧必须严格承接上一镜尾帧，不能重复上一镜已经完成的动作（尤其不能重复关门、递物、收刀、起身）。同一场保持统一轴线和人物左右关系，不得无理由越轴。道具的破损、位置、朝向必须前后一致。
9. 本场最后一句台词和最后一个动作必须完整落在最后一镜里，不得提前收束；结尾要落在明确改变局面的动作、选择或悬念上。
10. 镜头之间是剪辑硬切，不是一条长镜头：每镜要有独立可执行的起幅、落幅和镜头设计；同一动作链必须按“动作—反应—再动作”分镜，不能把多个连续动作塞进一镜。
11. **空间与距离硬规则**：每个镜头必须先写清人物站位与距离（如“矮墙后到梁三斗约十步/8-10米”“两人相距约一步”）、遮挡物（墙、煤堆、门框、灶台）和谁背对谁；再写摄影机在空间中的位置。需要窃窃私语/藏身/偷听时，必须让说话人与目标保持可信距离，并用墙/煤堆/门框遮挡；禁止把说秘密的人放在无关角色伸手可及处。不得为了“好拍”把人挪到一起；镜头用长焦压缩、前景遮挡、门缝/墙缝来实现距离感。
12. **机位规则**：镜头设计必须写清摄影机在场景中的具体位置（门口/墙后/巷口/灶台哪一侧）、距最近人物多远、离地高度、朝向、轴线哪一侧；不得出现“某个角度”“适当机位”等模糊词。每个镜头的首帧构图必须能看出人物前后景和距离关系。"""


async def _report(cb: ProgressCB | None, p: float, msg: str) -> None:
    if cb:
        try:
            await cb(max(0.0, min(1.0, p)), msg)
        except Exception:
            pass


def _norm(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", str(text or "").lower())


def _prop_keys(name: str) -> set[str]:
    raw = _norm(name)
    keys: set[str] = set()
    if len(raw) >= 2:
        keys.add(raw)
        keys.add(raw[:2])
        keys.add(raw[-2:])
    for part in re.split(r"的|与|和|、|，|,", str(name or "")):
        p = _norm(part)
        if len(p) >= 2:
            keys.add(p)
    return {k for k in keys if len(k) >= 2}


def _shot_groups(shots: list[Shot], max_total: float = MAX_GROUP_SECONDS) -> list[list[Shot]]:
    """导演提示词按场次分组；同一场内严格按镜头序号，不再按 25 秒跨场拆分。"""
    groups: list[list[Shot]] = []
    cur: list[Shot] = []
    current_scene = ""
    for shot in shots:
        if cur and shot.scene_id != current_scene:
            groups.append(cur)
            cur = []
        cur.append(shot)
        current_scene = shot.scene_id
    if cur:
        groups.append(cur)
    return groups


def _ordered_shots(db: Session, episode: Episode) -> tuple[list[Shot], dict[str, Scene]]:
    scenes = db.execute(select(Scene).where(Scene.episode_id == episode.id).order_by(Scene.no, Scene.id)).scalars().all()
    scene_map = {sc.id: sc for sc in scenes}
    shots: list[Shot] = []
    for sc in scenes:
        rows = db.execute(select(Shot).where(Shot.scene_id == sc.id).order_by(Shot.no, Shot.id)).scalars().all()
        shots.extend(rows)
    return shots, scene_map


def _without_quoted_dialogue(text: str) -> str:
    """去掉描述里引用的台词，避免把只被提到但未出场的人物算进参考图。"""
    text = str(text or "")
    text = re.sub(r"[“\"「『][^”\"」』]{0,500}[”\"」』]", " ", text)
    return text


def _present_visual_text(shots: list[Shot], scene_map: dict[str, Scene]) -> str:
    parts: list[str] = []
    for s in shots:
        sc = scene_map.get(s.scene_id)
        if sc is not None:
            parts += [
                sc.title or "",
                sc.location or "",
                _without_quoted_dialogue(sc.action or ""),
            ]
        parts += [
            _without_quoted_dialogue(s.description or ""),
            s.image_prompt or "",
            _without_quoted_dialogue(s.video_prompt or ""),
        ]
    return " ".join(parts)


def _speaker_names(shots: list[Shot], scene_map: dict[str, Scene]) -> set[str]:
    names: set[str] = set()
    for s in shots:
        for item in parse_dialogue_text(s.dialogue):
            if item.get("kind") != "voiceover" and item.get("character"):
                names.add(_norm(item["character"]))
        sc = scene_map.get(s.scene_id)
        if sc is not None:
            for d in sc.dialogue or []:
                if isinstance(d, dict) and d.get("character"):
                    names.add(_norm(str(d.get("character"))))
    return {x for x in names if x and x not in ("画外音", "旁白", "解说")}


def _shot_dialogue_speakers(shot: Shot) -> set[str]:
    return {
        _norm(item["character"])
        for item in parse_dialogue_text(shot.dialogue)
        if item.get("kind") != "voiceover" and item.get("character")
    }


def _canonicalize_speaker_names(text: str, speakers: set[str], character_names: list[str]) -> str:
    """同一人物有简称/全名时，把本场说话人的简称统一成台词里的全名，避免 @音频 对错人。"""
    if not text:
        return text
    speaker_names = [n for n in character_names if n and _norm(n) in speakers]
    other_names = [n for n in character_names if n and _norm(n) not in speakers]
    if not speaker_names:
        return text
    protected: dict[str, str] = {}
    for i, name in enumerate(sorted(speaker_names, key=len, reverse=True)):
        marker = f"\ue000{i}\ue001"
        if name in text:
            text = text.replace(name, marker)
            protected[marker] = name
    for other in sorted(other_names, key=len, reverse=True):
        target = next((s for s in sorted(speaker_names, key=len, reverse=True) if other in s and other != s), None)
        if target:
            text = text.replace(other, target)
    for marker, name in protected.items():
        text = text.replace(marker, name)
    return text


def _fix_audio_refs(text: str, voice_refs: list[dict[str, Any]]) -> str:
    """把 LLM 可能写反的 @音频 编号纠正为参考清单里的角色映射。"""
    mapping = [
        (str(r.get("name") or "").strip(), str(r.get("label") or "").strip())
        for r in (voice_refs or [])
        if r.get("name") and r.get("label")
    ]
    out = str(text or "")
    for name, label in mapping:
        if not name or not label:
            continue
        # 角色名后 0~18 字内出现 @音频N，统一改成该角色在参考清单中的编号。
        pattern = re.compile(rf"({re.escape(name)})([^。；\n]{{0,18}}?)@音频\s*\d+")
        out = pattern.sub(lambda m: f"{m.group(1)}{m.group(2)}{label}", out)
    return out


def _relevant_assets(
    assets: list[StoryAsset],
    shots: list[Shot],
    scene_map: dict[str, Scene],
    visual_text: str,
    speakers: set[str],
) -> list[StoryAsset]:
    """按当前镜头组中真正出现/说话的人、场景、道具筛参考素材。

    只被台词提到但不在场的人物（比如“我哥顾言川”）不会被塞进 @图 参考列表。
    """
    text_norm = _norm(visual_text)
    locs = [str(scene_map.get(s.scene_id).location or "") if scene_map.get(s.scene_id) else "" for s in shots]
    loc_norms = [_norm(x) for x in locs if x]
    scored: list[tuple[int, int, str, StoryAsset]] = []
    for a in assets:
        if a.type not in ("character", "location", "prop"):
            continue
        nm = _norm(a.name)
        if not nm:
            continue
        if a.type == "character":
            if nm not in text_norm and nm not in speakers:
                continue
            rank = 0
            pos = text_norm.find(nm)
        elif a.type == "location":
            matched = any(nm in ln or ln in nm for ln in loc_norms) or nm in text_norm
            if not matched:
                continue
            rank = 1
            pos = min([i for i, ln in enumerate(loc_norms) if nm in ln or ln in nm] or [text_norm.find(nm)])
        else:
            keys = _prop_keys(a.name)
            hits = [text_norm.find(k) for k in keys if k in text_norm]
            if not hits:
                continue
            rank = 2
            pos = min(hits)
        scored.append((rank, pos if pos >= 0 else 10**6, a.name, a))
    scored.sort(key=lambda x: (x[0], x[1], x[2]))
    selected = [x[3] for x in scored]
    # 去掉“小满/闻小满”这类同一人物的简称重复形象：本场说话人用全名时，不把简称也塞进 @图。
    filtered: list[StoryAsset] = []
    for a in selected:
        if a.type == "character" and _norm(a.name) not in speakers:
            if any(
                b.type == "character"
                and b.name != a.name
                and _norm(a.name)
                and _norm(a.name) in _norm(b.name)
                for b in selected
            ):
                continue
        filtered.append(a)
    return filtered


def _reference_map(assets: list[StoryAsset]) -> list[dict[str, Any]]:
    out = []
    for i, a in enumerate(assets, start=1):
        out.append(
            {
                "label": f"@图 {i}",
                "type": a.type,
                "name": a.name,
                "asset_id": a.id,
                "image_url": a.image_url or "",
                "image_path": a.image_url or "",
            }
        )
    return out


def _voice_reference_map(voice_assets: list[StoryAsset], speakers: set[str]) -> list[dict[str, Any]]:
    """给本场真正说话且有试听样本的角色分配独立的 @音频 编号。"""
    out: list[dict[str, Any]] = []
    n = 1
    for a in voice_assets:
        if _norm(a.name) not in speakers:
            continue
        voice = (a.details or {}).get("voice") if isinstance((a.details or {}).get("voice"), dict) else {}
        if voice.get("status") != "ready" or not voice.get("sample_url"):
            continue
        out.append(
            {
                "label": f"@音频 {n}",
                "type": "audio",
                "name": a.name,
                "asset_id": a.id,
                "image_url": "",
                "image_path": "",
                "audio_url": voice.get("sample_url") or "",
                "voice": voice.get("voice") or "",
                "display_name": voice.get("display_name") or "",
                "instruct": voice.get("instruct") or "",
            }
        )
        n += 1
    return out


def _chapter_refs_text(refs: list[dict[str, Any]]) -> str:
    if not refs:
        return "（本场未提供参考图；只按分镜文本生成。）"
    lines = []
    for r in refs:
        if r.get("type") == "audio":
            lines.append(f"{r['name']}音色参考{r['label']}。")
        else:
            lines.append(f"{r['name']}形象参考{r['label']}。")
    return "\n".join(lines)


def _global_header(project: Project) -> str:
    style = (project.style or "").strip()
    ratio = project.aspect_ratio or "9:16"
    fmt = project.format or "竖屏"
    tail = f"画幅 {fmt} {ratio}。"
    if style:
        tail += f"风格补充：{style}。"
    return STYLE_HEADER + tail


def _episode_context(episode: Episode, project: Project) -> str:
    lines = [
        f"项目：{project.title or '未命名项目'}",
        f"单集：第{episode.number}集《{episode.title or ''}》",
    ]
    if project.logline:
        lines.append(f"故事钩子：{project.logline}")
    if episode.summary:
        lines.append(f"本集梗概：{episode.summary}")
    if episode.hook:
        lines.append(f"开场钩子：{episode.hook}")
    if episode.cliffhanger:
        lines.append(f"集尾悬念：{episode.cliffhanger}")
    return "\n".join(lines)


def _segment_line(i: int, shot: Shot, start: float, end: float, scene: Scene | None) -> str:
    loc = scene.location if scene else "未知地点"
    interior = ("内" if scene and (scene.interior or "").startswith("内") else "外") if scene else ""
    tod = scene.time_of_day if scene else ""
    parts = [
        f"时间段 {i}：{start:.1f}-{end:.1f} 秒（源分镜 {shot.no}，{shot.duration} 秒）",
        f"场景：{loc}，{tod}，{interior}景。",
        f"镜头设计参考：{shot.size or '中景'} / {shot.angle or '平视'} / {shot.movement or '固定'}。",
        f"分镜描述（本镜只执行这里的动作）：{shot.description or ''}",
        f"台词：{shot.dialogue or '无台词'}",
        f"音效：{shot.sfx or '无'}",
    ]
    if shot.image_prompt:
        parts.append(f"已有画面提示（仅用于理解视觉，不要照抄英文）：{shot.image_prompt[:500]}")
    return "\n".join(parts)


def _shot_context(shot: Shot, scene: Scene | None) -> str:
    if scene is None:
        return f"分镜{shot.no}：{shot.description}"
    return (
        f"分镜{shot.no}｜{scene.location}，{scene.time_of_day}｜"
        f"{shot.size}/{shot.angle}/{shot.movement}｜{shot.description}"
    )


def _build_user_prompt(
    project: Project,
    episode: Episode,
    shots: list[Shot],
    scene_map: dict[str, Scene],
    group: list[Shot],
    *,
    group_no: int,
    group_count: int,
    references: list[dict[str, Any]],
    prev_shot: Shot | None,
    next_shot: Shot | None,
) -> tuple[str, list[tuple[float, float]]]:
    t = 0.0
    segments: list[str] = []
    expected: list[tuple[float, float]] = []
    for i, shot in enumerate(group, start=1):
        d = max(1.0, float(shot.duration or 4.0))
        start, end = t, t + d
        t = end
        expected.append((start, end))
        segments.append(_segment_line(i, shot, start, end, scene_map.get(shot.scene_id)))
    refs_text = "\n".join(
        f"{r['label']} = {r['name']}（"
        + (
            f"音色，TTS={r.get('voice')}，{r.get('display_name')}，{r.get('instruct')}"
            if r.get("type") == "audio"
            else {'character': '角色', 'location': '场景', 'prop': '道具'}.get(r.get('type'), r.get('type'))
        )
        + "）"
        for r in references
    ) or "（无）"
    prev_text = _shot_context(prev_shot, scene_map.get(prev_shot.scene_id)) if prev_shot else "（本组是开篇）"
    next_text = _shot_context(next_shot, scene_map.get(next_shot.scene_id)) if next_shot else "（本组是结尾）"
    prompt = f"""请写第 {group_no}/{group_count} 个场次（本场）的导演级视频提示词。下面是本项目/本集的背景和本场的全部时间段。

{ _episode_context(episode, project) }

【参考图与编号】
{refs_text}
说明：正文中涉及这些人物、地点、道具时，要使用对应的@图编号（如 @图 1）；如果给出了@音频编号，对应角色说话时必须使用该音频音色，并在台词段写明固定音色、语气和语速。真实开口对白要写“开口说出、口型同步”；分镜中标记为“（内心OS）”或“画外音”的台词必须写成画外音，画面人物嘴唇闭合、不对口型，不得改成角色现场开口。没有提供的编号不能使用。说话人必须使用本场台词中的原始角色名；同一人物有简称/全名时，不要改写成另一个名字；@音频编号必须和参考清单里的角色一一对应。

【本场时间】
本场由 {len(group)} 个连续时间段组成，总时长 {t:.1f} 秒；必须按下列顺序全部写出，不能省略或合并：
{chr(10).join(f"{a:.1f}-{b:.1f} 秒" for a, b in expected)}

【本场时间段与分镜】
{chr(10).join(segments)}

【分段边界硬规则】
每个时间段只写它自己的“分镜描述”和“台词”里发生的动作；不得把其他镜头的动作复制到当前镜头，也不得凭场次梗概补动作。
上一镜已经完成的动作（关门、起身、推人、放锅、递物等），下一镜不得再做一遍；下一镜首帧必须直接承接上一镜尾帧状态。

【上一场结尾】
{prev_text}

【下一场开头】
{next_text}

请输出本场（本组）{len(group)} 个分段正文，严格以 0.0-{t:.1f} 秒的时间分段格式写出；每个时间段都要有场景环境、镜头设计、可见动作、台词和语气/环境声、光影布光。
特别注意：每个时间段对应一个独立镜头，会单独生成“首帧+尾帧”视频并硬切剪辑；必须写清本镜首帧状态和尾帧状态；下一镜首帧严格承接上一镜尾帧；不得重复上一镜已经完成的动作；本场最后一句台词/动作必须在最后一镜完整出现。"""
    return prompt, expected


def _clean_body(raw: str) -> str:
    s = str(raw or "").strip()
    s = re.sub(r"^```(?:text|markdown|md)?\s*", "", s, flags=re.I)
    s = re.sub(r"\s*```$", "", s, flags=re.S)
    # 去掉模型自作主张加的“镜头 N”标题
    s = re.sub(r"^\s*镜头\s*\d+\s*[:：]?\s*\n+", "", s)
    # 统一 @图 编号格式，和参考清单一致
    s = re.sub(r"@图\s*(\d+)", r"@图 \1", s)
    return s.strip()


def _time_found(text: str) -> set[tuple[float, float]]:
    out: set[tuple[float, float]] = set()
    for m in re.finditer(
        r"(\d+(?:\.\d+)?)\s*(?:-|–|—|~|至)\s*(\d+(?:\.\d+)?)\s*秒",
        text,
    ):
        out.add((round(float(m.group(1)), 2), round(float(m.group(2)), 2)))
    return out


def _split_segments(body: str, expected: list[tuple[float, float]]) -> list[str]:
    """按时间段标题切出每段正文，用于写入对应 Shot 的逐镜头提示词。"""
    matches = list(
        re.finditer(
            r"(\d+(?:\.\d+)?)\s*(?:-|–|—|~|至)\s*(\d+(?:\.\d+)?)\s*秒",
            body,
        )
    )
    segments: list[str] = []
    for a, b in expected:
        found = -1
        for index, match in enumerate(matches):
            if abs(float(match.group(1)) - a) < 0.11 and abs(float(match.group(2)) - b) < 0.11:
                found = index
                break
        if found < 0:
            segments.append("")
            continue
        start = matches[found].end()
        end = matches[found + 1].start() if found + 1 < len(matches) else len(body)
        segments.append(body[start:end].strip())
    return segments


def _replace_reference_labels(text: str, references: list[dict[str, Any]]) -> str:
    """内部视频模型没有 @图/@音频 编号表；替换成素材名和固定音色描述，保证自解释。"""
    out = str(text or "")
    for ref in references:
        label = str(ref.get("label") or "")
        m = re.match(r"@(图|音频)\s*(\d+)", label)
        if not m:
            continue
        kind, index = m.group(1), m.group(2)
        name = str(ref.get("name") or "").strip()
        if not name:
            continue
        if kind == "音频":
            replacement = f"{name}固定音色（{ref.get('display_name') or ref.get('voice') or ''}）"
        else:
            replacement = name
        out = re.sub(rf"@{kind}\s*{index}(?!\d)", lambda _m, r=replacement: r, out)
    return out


def _missing_segments(body: str, expected: list[tuple[float, float]]) -> list[str]:
    found = _time_found(body)
    missing = []
    for a, b in expected:
        if not any(abs(a - x) < 0.11 and abs(b - y) < 0.11 for x, y in found):
            missing.append(f"{a:.1f}-{b:.1f} 秒")
    labels = [("场景环境", "场景环境"), ("镜头设计", "镜头设计"), ("可见动作", "可见动作"), ("台词和语气", "台词和语气"), ("光影布光", "光影布光")]
    for label, needle in labels:
        if body.count(needle) < len(expected):
            missing.append(label)
    return missing


async def _generate_body(
    llm: Any,
    system_prompt: str,
    user_prompt: str,
    expected: list[tuple[float, float]],
) -> str:
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    last_missing: list[str] = []
    for attempt in range(2):
        raw = await llm.chat(
            messages,
            temperature=0.65 if attempt == 0 else 0.55,
            json_mode=False,
            num_ctx=32768,
            num_predict=7500,
            timeout=1800,
        )
        body = _clean_body(raw)
        missing = _missing_segments(body, expected)
        if not missing:
            return body
        last_missing = missing
        if attempt == 0:
            messages = messages + [
                {
                    "role": "user",
                    "content": (
                        "上一次输出不完整。请重新输出完整正文，必须包含所有时间段，"
                        "每个时间段都必须有“场景环境/镜头设计/可见动作/台词和语气/光影布光”五段。"
                        "缺少：" + "、".join(missing)
                    ),
                }
            ]
    raise RuntimeError("模型没有完整生成所有时间段/段落：" + "、".join(last_missing))


def cinematic_review_feedback(report: dict[str, Any]) -> str:
    """把导演提示词审查结果转成下一轮文本修订任务（不涉及视频生成）。"""
    if not isinstance(report, dict):
        return ""
    issues = report.get("issues") if isinstance(report.get("issues"), list) else []
    lines = [
        "这是对上一版导演提示词的定向修订，不是重新创作；保留已经通过的时间段、镜头和音色，只修复以下审查问题。",
        f"上一版评分：{report.get('overall_score', '?')}/10；优先修改：{report.get('priority_fix') or '先修复高严重度问题'}",
        "【必须修复的审查问题】",
    ]
    for idx, item in enumerate(issues, start=1):
        if not isinstance(item, dict):
            continue
        scene_no = item.get("scene_no")
        shot_no = item.get("shot_no")
        where = ""
        if scene_no:
            where += f"第{scene_no}场"
        if shot_no is not None:
            where += f" 镜头{shot_no}"
        lines.append(
            f"{idx}. {where} [{item.get('severity') or '中'}] {item.get('skill') or ''}："
            f"{item.get('problem') or ''} 改法：{item.get('fix') or ''}"
        )
    strengths = report.get("strengths") if isinstance(report.get("strengths"), list) else []
    if strengths:
        lines.append("【必须保留】")
        lines.extend(f"- {s}" for s in strengths[:4])
    lines.extend(
        [
            "【修订要求】",
            "- 仍按场次分组、场次内按镜头时间段输出；每个时间段保持完整五段式。",
            "- 不改变剧本既有剧情和台词说话人；不要新增未在分镜中的动作、人物或道具。",
            "- 不丢 @图 参考；有 @音频 的角色继续使用固定音色。",
            "- 重点解决动作重复、时间段/分镜不对应、参考编号/音色错配、首尾帧矛盾和连续性断裂。",
            "- 不要输出解释或审查意见原文，只输出正文。",
        ]
    )
    return "\n".join(lines)


async def generate_cinematic_prompts(
    project_id: str,
    episode_number: int,
    runtime: dict[str, Any],
    progress_cb: ProgressCB | None = None,
    review_feedback: str = "",
) -> dict[str, Any]:
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if project is None:
            raise ValueError("项目不存在")
        episode = db.execute(
            select(Episode).where(Episode.project_id == project_id, Episode.number == episode_number)
        ).scalar_one_or_none()
        if episode is None:
            raise ValueError("分集不存在，请先生成剧本")
        shots, scene_map = _ordered_shots(db, episode)
        if not shots:
            raise ValueError("本集没有分镜，请先生成剧本")
        previous_groups = list(episode.cinematic_prompts or [])
        assets = db.execute(
            select(StoryAsset).where(
                StoryAsset.project_id == project_id,
                StoryAsset.type.in_(["character", "location", "prop"]),
                StoryAsset.status == "ready",
            ).order_by(StoryAsset.type, StoryAsset.name)
        ).scalars().all()
        voice_assets = db.execute(
            select(StoryAsset).where(
                StoryAsset.project_id == project_id,
                StoryAsset.type == "character",
            ).order_by(StoryAsset.name)
        ).scalars().all()
        llm = make_script_llm(runtime)
        groups = _shot_groups(shots)
        total = len(groups)
        out_groups: list[dict[str, Any]] = []
        t0 = 0.0
        all_durations = [max(1.0, float(s.duration or 4.0)) for s in shots]
        group_starts: list[float] = []
        acc = 0.0
        for g in groups:
            group_starts.append(acc)
            acc += sum(max(1.0, float(s.duration or 4.0)) for s in g)
        for gi, group in enumerate(groups, start=1):
            await _report(progress_cb, 0.03 + 0.9 * (gi - 1) / max(1, total), f"生成第 {gi}/{total} 场导演提示词")
            group_start = group_starts[gi - 1]
            group_end = group_start + sum(max(1.0, float(s.duration or 4.0)) for s in group)
            scene = scene_map.get(group[0].scene_id)
            scene_label = f"第{scene.no}场 · {scene.title}" if scene is not None else f"第{gi}场"
            prev_prompt = ""
            if review_feedback:
                group_shots = {int(s.no) for s in group}
                for old in previous_groups:
                    old_nums = {int(x) for x in (old.get("shot_numbers") or []) if str(x).isdigit()}
                    if (scene is not None and old.get("scene_no") == scene.no) or (old_nums & group_shots):
                        prev_prompt = str(old.get("prompt") or "")
                        if prev_prompt:
                            break
            visual_text = _present_visual_text(group, scene_map)
            speakers = _speaker_names(group, scene_map)
            rel = _relevant_assets(assets, group, scene_map, visual_text, speakers)
            refs = _reference_map(rel)
            voice_refs = _voice_reference_map(voice_assets, speakers)
            refs = refs + voice_refs
            first_index = shots.index(group[0])
            last_index = shots.index(group[-1])
            prev_shot = shots[first_index - 1] if first_index > 0 else None
            next_shot = shots[last_index + 1] if last_index + 1 < len(shots) else None
            user_prompt, expected = _build_user_prompt(
                project,
                episode,
                shots,
                scene_map,
                group,
                group_no=gi,
                group_count=total,
                references=refs,
                prev_shot=prev_shot,
                next_shot=next_shot,
            )
            if as_bool(runtime.get("story_skills_enabled"), True):
                user_prompt = (
                    user_prompt
                    + "\n\n"
                    + skill_prompt("shots")
                    + "\n\n【输出前自检】逐项确认以上视频/镜头技能已落实到每个时间段，不能只写动作摘要。"
                )
            if review_feedback:
                user_prompt = (
                    user_prompt
                    + "\n\n【上一轮导演提示词审查反馈（本轮修订依据）】\n"
                    + review_feedback
                    + ("\n\n【上一版本场完整提示词（保留其中通过的内容）】\n" + prev_prompt if prev_prompt else "")
                )
            body = await _generate_body(llm, SYSTEM_PROMPT, user_prompt, expected)
            body = _canonicalize_speaker_names(body, speakers, [a.name for a in voice_assets])
            body = _fix_audio_refs(body, voice_refs)
            header = _global_header(project)
            ref_text = _chapter_refs_text(refs)
            prompt_text = (
                f"{scene_label}\n\n{header}\n\n{ref_text}\n\n"
                f"{body}"
            )
            # 每个时间段本身就是该分镜镜头；把详细段落回写到 Shot.video_prompt，
            # 这样实际送图生视频模型时也是逐镜头的五段式导演提示词。
            segments = _split_segments(body, expected)
            ref_names = [str(r.get("name") or "").strip() for r in refs if r.get("name") and r.get("type") != "audio"]
            shot_entries: list[dict[str, Any]] = []
            for shot, segment in zip(group, segments):
                duration = max(1.0, float(shot.duration or 4.0))
                shot_prompt = (
                    "\n\n".join(
                        part
                        for part in (
                            header,
                            ref_text,
                            f"0.0-{duration:.1f} 秒",
                            segment,
                        )
                        if part
                    ).strip()
                    if segment
                    else ""
                )
                shot_entries.append(
                    {
                        "no": int(shot.no),
                        "scene_no": int(scene.no) if scene is not None else 0,
                        "scene_title": scene.title if scene is not None else "",
                        "duration_sec": round(duration, 1),
                        "prompt": shot_prompt,
                    }
                )
                if len(segment) < 160:
                    continue
                segment = _replace_reference_labels(segment, refs)
                shot_parts = [header]
                if ref_names:
                    shot_parts.append("参考素材：" + "、".join(ref_names) + "。")
                shot_speakers = _shot_dialogue_speakers(shot)
                shot_voice_lines = [
                    f"{r['name']}：{r.get('display_name')}（TTS {r.get('voice')}，{r.get('instruct')}）"
                    for r in voice_refs
                    if _norm(r.get("name", "")) in shot_speakers
                ]
                if shot_voice_lines:
                    shot_parts.append("固定音色：" + "；".join(shot_voice_lines))
                shot_parts.append(f"0.0-{duration:.1f} 秒")
                shot_parts.append(segment)
                shot.video_prompt = "\n\n".join(shot_parts)[:6500]
            out_groups.append(
                {
                    "no": gi,
                    "title": scene_label,
                    "scene_id": group[0].scene_id,
                    "scene_no": int(scene.no) if scene is not None else gi,
                    "scene_title": scene.title if scene is not None else "",
                    "location": scene.location if scene is not None else "",
                    "start_sec": round(group_start, 1) if group_start else 0.0,
                    "end_sec": round(group_end, 1),
                    "duration_sec": round(group_end - group_start, 1),
                    "shot_numbers": [int(s.no) for s in group],
                    "references": refs,
                    "segments": segments,
                    "shots": shot_entries,
                    "prompt": prompt_text,
                }
            )
            await _report(progress_cb, 0.03 + 0.9 * gi / max(1, total), f"已完成第 {gi}/{total} 场导演提示词")
        episode.cinematic_prompts = out_groups
        episode.cinematic_review = {}
        db.commit()
        return {
            "episode_id": episode.id,
            "episode_number": episode.number,
            "groups": len(out_groups),
            "chars": sum(len(g["prompt"]) for g in out_groups),
        }
    finally:
        db.close()


async def review_cinematic_prompts(
    db: Session,
    project: Project,
    episode: Episode,
    runtime: dict[str, Any],
) -> dict[str, Any]:
    """在生成视频前，用视频/镜头技能审查导演提示词；只诊断，不改写。"""
    groups = episode.cinematic_prompts or []
    if not groups:
        raise ValueError("该集还没有导演提示词，请先生成")
    blocks = []
    for g in groups:
        refs = g.get("references") if isinstance(g.get("references"), list) else []
        ref_text = "；".join(
            f"{r.get('label')}={r.get('name')}"
            for r in refs
            if isinstance(r, dict) and (r.get("type") != "audio" or r.get("audio_url"))
        )
        blocks.append(
            f"--- {g.get('title') or ('第' + str(g.get('no')) + '场')}｜"
            f"分镜 {g.get('shot_numbers')}｜本集 {g.get('start_sec')}–{g.get('end_sec')} 秒 ---\n"
            f"参考清单：{ref_text or '无'}\n"
            f"{g.get('prompt') or ''}"
        )
    prompt = f"""你是竖屏短剧的视频导演/摄影指导，同时负责在花钱生成视频之前审查导演提示词。
视频生成很贵，不能在生成后再反复 ReAct 重试；请现在用下面的视频/镜头技能把问题查出来。只诊断，不重写全文。

{review_prompt('shots')}

【额外视频检查项】
- 每个时间段是否完整包含：场景环境 / 镜头设计 / 可见动作 / 台词和语气/环境声 / 光影布光；
- 时间段是否从 0.0 开始连续、无缺失、无重复、无合并；是否覆盖本场所有分镜；
- 镜头之间是否有景别/机位/动作延续，是否出现同一动作重复、跳轴或前后光线/服装/道具不连续；
- @图 编号是否与参考清单一致；有 @音频 的角色是否在台词段真正用了固定音色，是否给无音频角色编造 @音频；
- 是否把人物内心OS/画外音误写成真实开口对白（应嘴唇闭合、不对口型），或把真实对白误写成画外音；
- 角色名是否与本集台词/分镜一致（尤其不要混用简称和全名，如“小满/闻小满”）；
- 是否出现字幕、水印、可读文字、配乐、画外音越界、无来源道具、人物凭空出现；
- 是否把关键剧情放在看不清的文字/牌匾/账本上；是否给了视频模型可执行的镜头运动和首尾帧构图。

【待审查导演提示词】
{chr(10).join(blocks)}

严格只输出合法 JSON：
{{
  "overall_score": 0到10的数字,
  "pass": true或false,
  "strengths": ["最多3条具体优点"],
  "issues": [
    {{"scene_no": 场次编号, "shot_no": 镜头编号或null, "skill": "命中的技能名称", "severity": "高/中/低",
      "problem": "具体到哪一场、哪个时间段、哪句提示词", "fix": "视频生成前该如何改"}}
  ],
  "priority_fix": "最多两句话，最该先改的一个问题",
  "reviewer_note": "可选补充"
}}
要求：issues 按严重度排序，最多 8 条；没有问题时为空数组；不要为了凑数挑刺；只输出 JSON。"""
    llm = make_script_llm(runtime)
    messages = [
        {"role": "system", "content": "你是严谨的短剧视频提示词审查导演，只依据给定文本和技能清单诊断，严格输出 JSON。"},
        {"role": "user", "content": prompt},
    ]
    report: Any = None
    last_error: Exception | None = None
    for attempt in range(3):
        try:
            raw = await llm.chat(
                messages,
                temperature=0.2 if attempt == 0 else 0.1,
                json_mode=True,
                num_ctx=16000,
                num_predict=3200,
                timeout=300.0,
            )
            parsed = extract_json(raw)
            if isinstance(parsed, dict):
                report = parsed
                break
        except Exception as exc:  # noqa: BLE001
            last_error = exc
        messages.append(
            {
                "role": "user",
                "content": "上一次输出不是完整合法 JSON。请重新输出：只输出一个完整、闭合、合法的 JSON 对象，issues 最多 8 条，不要解释。",
            }
        )
    if not isinstance(report, dict):
        raise RuntimeError(f"导演提示词审查没有返回有效 JSON: {last_error}")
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
            report["reviewer_note"] = (
                f"{note} 平台质量标准：无高严重度问题且评分≥7 才判定通过。".strip()
            )
    episode.cinematic_review = report
    db.commit()
    return {
        "episode_id": episode.id,
        "episode_number": episode.number,
        "title": episode.title,
        "review": report,
    }
