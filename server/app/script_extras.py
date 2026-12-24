"""按创作技能为本集自动综合“额外要求”。

额外要求不是通用技能清单；它要针对当前项目、本集自动分集计划、上一集
结尾钩子，产出可以直接附加到剧本提示词里的执行指令。
"""
from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .llm import make_script_llm
from .models import Episode, Novel, Project
from .opening_hooks import get_opening_hook
from .story_skills import SKILLS, skill_prompt


def _plan_item(project: Project, episode_number: int) -> dict[str, Any] | None:
    for item in project.episode_plan or []:
        if isinstance(item, dict) and int(item.get("number") or 0) == int(episode_number):
            return item
    return None


def _previous_context(db: Session, project_id: str, episode_number: int) -> str:
    previous = db.execute(
        select(Episode)
        .where(Episode.project_id == project_id, Episode.number < episode_number)
        .order_by(Episode.number.desc())
        .limit(2)
    ).scalars().all()
    if not previous:
        return "这是第 1 集，没有前集；用最强开场直接建立主角目标、冲突和利害。"
    parts: list[str] = []
    for ep in sorted(previous, key=lambda e: e.number):
        label = f"第{ep.number}集《{ep.title}》"
        bits = [f"{label}梗概：{str(ep.summary or '')[:260]}"]
        if str(ep.duration_sec or 0) and ep.scenes:
            bits.append(f"上一集时长约 {ep.duration_sec} 秒")
        if ep.cliffhanger:
            bits.append(f"上一集结尾钩子：{ep.cliffhanger}")
        parts.append("；".join(bits))
    return "\n".join(parts)


def _fallback_extra(
    project: Project,
    plan_item: dict[str, Any] | None,
    previous: str,
    hook: dict[str, Any] | None = None,
) -> str:
    lines = ["【本集技能综合执行要求】"]
    if hook and hook.get("value"):
        lines.append(f"开场钩子方式：{hook.get('label')}——{hook.get('description')}")
    if plan_item:
        chapters = "、".join(str(c) for c in (plan_item.get("chapters") or []))
        lines.append(f"本集压缩章节：{chapters}；目标时长 {plan_item.get('duration_sec')} 秒（可变时长）。")
        beats = [
            f"第{b.get('chapter')}章《{b.get('title')}》（{b.get('satisfaction_tag')}，权重{b.get('conflict_weight')}）"
            for b in (plan_item.get("beats") or [])
            if isinstance(b, dict)
        ]
        if beats:
            lines.append("本集只围绕这些高冲突节拍重构：" + "；".join(beats) + "。")
    lines.extend(
        [
            "1. 前 3 秒给强视觉/强动作/强台词钩子，不做空镜和背景铺垫。",
            "2. 单一主线：主角本集要得到什么、失败会失去什么，必须具体；每场都让目标受阻。",
            "3. 每场至少一次价值转折或预期落空；冲突连续升级，不重复同一障碍。",
            "4. 信息通过冲突和行动揭示，不用人物互相科普；台词有潜台词、试探、施压或交易，删掉解释性长台词。",
            "5. 用可拍的动作、表情、道具和空间关系代替心理描写；关键道具先铺垫后回收。",
            "6. 强化短剧情绪引擎：羞辱/误解/护亲/复仇/悬疑等情绪必须打在明确人物和利害上，让观众期待下一集。",
            "7. 对话必须有来有回：每场 4–6 句、至少两轮交手（A→B→A→B），每个镜头最多 2 句；55 秒集约 24 句；不能一人一句就切场。",
            "8. 结尾停在新的危机、选择或未说完的话上，不总结、不解释、不缓收。",
            "9. 不新增原著没有的人物、地点、设定和关键道具；违反则本集作废。",
            f"与上一集衔接：{previous}",
        ]
    )
    return "\n".join(lines)


def _clean_text(text: str) -> str:
    out = str(text or "").strip()
    out = re.sub(r"^```(?:markdown|text)?\s*", "", out, flags=re.I)
    out = re.sub(r"\s*```$", "", out)
    out = re.sub(r"^#+\s*.*\n?", "", out)
    out = out.strip()
    # 模型有时会把字段名再输出一遍，去掉重复标签
    out = re.sub(r"^(?:额外要求|本集额外要求|技能综合执行要求)[：:\s]*", "", out)
    return out.strip()[:3000]


def _skill_synthesis_block() -> str:
    summary = "\n".join(
        f"- {s['name']}：{s['summary']}" for s in SKILLS
    )
    return f"{skill_prompt('script')}\n\n【全部技能卡摘要（综合时不要漏掉短剧情绪与改编原则）】\n{summary}"


async def synthesize_script_extra(
    db: Session,
    project: Project,
    episode_number: int,
    runtime: dict[str, Any],
    opening_hook: str = "",
) -> dict[str, Any]:
    novel = db.get(Novel, project.novel_id)
    plan_item = _plan_item(project, episode_number)
    previous = _previous_context(db, project.id, episode_number)
    hook = get_opening_hook(opening_hook) if int(episode_number) == 1 else None
    fallback = _fallback_extra(project, plan_item, previous, hook)

    plan_text = "本集未使用自动分集计划；按项目单集时长展开。"
    if plan_item:
        beats = "\n".join(
            f"- 第{b.get('chapter')}章《{b.get('title')}》（{b.get('satisfaction_tag')}，权重 {b.get('conflict_weight')}/10）："
            f"{str(b.get('summary') or '')[:180]}"
            for b in (plan_item.get("beats") or [])
            if isinstance(b, dict)
        )
        plan_text = (
            f"压缩章节：{plan_item.get('chapters') or '见下'}；目标时长：{plan_item.get('duration_sec')} 秒。\n"
            f"{beats}"
        )

    prompt = f"""你是华语竖屏短剧总编剧，也是平台的创作技能教练。请把下面的创作技能综合成一段“本集额外要求”，它会直接追加到第{episode_number}集剧本生成提示词里。

【项目】
- 小说：{novel.title if novel else project.title}
- 项目：{project.title}
- 风格：{project.style or '电影感写实短剧'}
- 画幅：{project.format} {project.aspect_ratio}
- 单集时长：{project.episode_duration} 秒（自动分集时以本集计划为准）
- 小说梗概：{str(novel.synopsis if novel else '')[:500]}

【本集自动分集计划】
{plan_text}

【本集开场钩子方式】
{(f"{hook.get('label')}：{hook.get('description')}" + ("；本集允许有限的第一人称画外音和最多一场前世/身份闪回。" if hook.get('allow_voiceover') else "") if hook and hook.get('value') else "按当前技能与题材自动选择。")}

【前情衔接】
{previous}

【创作技能包】
{_skill_synthesis_block()}

【任务】
把技能转成针对这一集的可执行要求，不要写成通用理论，不要只报技能名，不要分析，不要输出标题或 Markdown 代码块。
要求：
1. 精确结合本集计划中的高冲突节拍，明确本集主线、主角目标/阻碍、升级路径和集尾钩子；
2. 覆盖：前3秒钩子、单一主线、目标与对抗、预期落差、场景价值转折、台词潜台词、信息揭示冲突化、人物压力、短剧情绪引擎、结尾卡点；
3. 把“改编抓核心因果、抽支打主、节奏压缩”落到本集，不要新增原著没有的关键人物/设定；如果本集确定了开场钩子方式，额外要求必须服务于该开场，不要写与该开场冲突的“前3秒必须主角强冲突”等通用要求；
4. 用 7–10 条短句，约 300–600 个中文字符；每条都要能直接拿去写剧本和检查；
5. 不要输出“以下是为您生成的额外要求”之类的前言；
{f"6. 本集开场钩子明确允许最多{'2' if hook.get('value') == 'world_prologue' else '1'}句有限画外音（角色名写“画外音”，不对口型）和最多一场闪回；你的额外要求必须允许并服务于这些画外音/闪回，禁止写“不能用旁白/不要画外音/禁止旁白”等与开场钩子冲突的话。" if hook and hook.get('allow_voiceover') else ""}
7. 对话密度：40–60 秒自动分集每场 4–6 句、至少两轮来回（A→B→A→B），每个镜头最多 2 句（例如 55 秒集约 24 句、约 190 字以上对白）；不要写“少说多做/少写台词/尽量沉默/用停顿撑时长”之类压缩台词量的要求。

直接输出额外要求正文："""

    try:
        llm = make_script_llm(runtime)
        raw = await llm.chat(
            [
                {"role": "system", "content": "你是短剧总编剧和创作技能教练，只输出可直接执行的额外要求。"},
                {"role": "user", "content": prompt},
            ],
            temperature=0.65,
            num_predict=1100,
            timeout=180.0,
        )
        text = _clean_text(raw)
        if len(text) < 80:
            raise ValueError("模型返回的额外要求过短")
        source = "skills_llm"
    except Exception:
        text = fallback
        source = "skills_fallback"
    return {
        "episode_number": int(episode_number),
        "extra_prompt": text,
        "source": source,
    }
