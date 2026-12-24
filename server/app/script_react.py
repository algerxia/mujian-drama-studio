"""ReAct 剧本调优：生成/修订 → 技能审查 → 按问题再修订。

最多 5 轮；达到 10/10 立即停止；到第 5 轮时即使只有 9 分也按约定收尾。
"""
from __future__ import annotations

import asyncio
from typing import Any, Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Episode, Project, Scene, Shot
from .script_gen import generate_episode_script, review_episode_script

ProgressCB = Callable[[float, str], Awaitable[None]] | None


def _get_episode(db: Session, project_id: str, number: int) -> Episode | None:
    db.expire_all()
    return db.execute(
        select(Episode).where(Episode.project_id == project_id, Episode.number == number)
    ).scalars().first()


def episode_script_text(db: Session, episode: Episode) -> str:
    scenes = db.execute(
        select(Scene).where(Scene.episode_id == episode.id).order_by(Scene.no)
    ).scalars().all()
    shots = db.execute(select(Shot).where(Shot.episode_id == episode.id).order_by(Shot.no)).scalars().all()
    shots_by_scene: dict[str, list[Shot]] = {}
    for shot in shots:
        shots_by_scene.setdefault(shot.scene_id, []).append(shot)
    lines = [
        f"第{episode.number}集《{episode.title}》",
        f"时长：{episode.duration_sec} 秒",
        f"梗概：{episode.summary}",
        f"开头钩子：{episode.hook}",
        f"结尾悬念：{episode.cliffhanger}",
    ]
    for sc in scenes:
        lines.append("")
        lines.append(
            f"--- 第{sc.no}场《{sc.title}》 {sc.interior}景 / {sc.location} / {sc.time_of_day} ---"
        )
        lines.append(f"场次动作：{sc.action}")
        for d in sc.dialogue or []:
            lines.append(f"{d.get('character', '')}（{d.get('parenthetical', '')}）：{d.get('text', '')}")
        for sh in shots_by_scene.get(sc.id, []):
            lines.append(
                f"镜头{sh.no}：{sh.size}/{sh.angle}/{sh.movement}，{sh.duration:g}s；"
                f"画面：{sh.description}；台词：{sh.dialogue or '无'}；音效：{sh.sfx or '无'}"
            )
    return "\n".join(lines)


def _review_lines(review: dict[str, Any], limit: int = 8) -> list[str]:
    issues_raw = review.get("issues") if isinstance(review.get("issues"), list) else []
    lines: list[str] = []
    for index, item in enumerate(issues_raw[:limit], start=1):
        if not isinstance(item, dict):
            continue
        lines.append(
            f"{index}. [{item.get('severity') or '中'}] {item.get('problem') or ''} "
            f"改法：{item.get('fix') or ''}"
        )
    return lines


def format_history(history: list[dict[str, Any]], *, max_scripts: int = 5, script_limit: int = 5000) -> str:
    """把本集此前每一轮的版本和审查一起交给模型，避免重复犯错、丢失已修复项。"""
    blocks: list[str] = []
    for item in history[-max_scripts:]:
        review = item.get("review") if isinstance(item.get("review"), dict) else {}
        lines = [
            f"--- 第 {item.get('iteration')} 轮 | {item.get('action')} | 评分 {item.get('score')}/10 | pass={item.get('pass')} ---",
            f"优先修改：{item.get('priority_fix') or review.get('priority_fix') or '无'}",
            "上一轮审查问题：",
            *(_review_lines(review) or ["无"]),
        ]
        script = str(item.get("script_text") or "").strip()
        if script:
            if len(script) > script_limit:
                script = script[:script_limit] + "\n...（历史版本截断）"
            lines += ["上一轮剧本（对照用）：", script]
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def build_revision_extra(
    db: Session,
    episode: Episode,
    review: dict[str, Any],
    history: list[dict[str, Any]] | None = None,
    original_extra: str = "",
) -> str:
    issues = _review_lines(review)
    score = review.get("overall_score", "？")
    strengths = review.get("strengths") if isinstance(review.get("strengths"), list) else []
    parts = [
        "根据上一版剧本的技能审查意见修订本集。保留审查中做得好的地方，逐项修复问题；"
        "优先修复高严重度问题。不要换掉故事、人物关系或本集核心冲突，不要降低本集时长、场次、镜头数和对话密度。",
        f"当前评分：{score}/10。",
        f"优先修改：{review.get('priority_fix') or '先修复高严重度问题'}",
    ]
    if original_extra.strip():
        parts += ["【最初要求（继续有效）】", original_extra.strip()]
    if history:
        parts += [
            "【ReAct 历史上下文（此前所有修改轮次，必须参考；不要重复已修复问题，也不要丢掉上一版已通过的改动）】",
            format_history(history),
        ]
    parts += [
        "【做得好的地方】",
        *(f"- {s}" for s in strengths[:3]),
        "【上一版剧本】",
        episode_script_text(db, episode),
        "【上一轮审查意见】",
        *(issues or ["没有列出具体问题；请结合审查标准进一步打磨开场钩子、场景转折与结尾悬念。"]),
        "【修订要求】",
        "- 仍然遵守 6 场、每场 2-3 镜、全集 12-18 镜；每场 4-6 句、至少两轮来回（A→B→A→B），每镜最多 2 句台词。",
        "- 开头 3 秒保留/强化强钩子，结尾必须留明确悬念；每场都有价值转折或局面变化。",
        "- 台词必须有来有回，不能退回一人一句；不要用大量停顿、心理描写或旁白凑时长。",
        "- 对比 ReAct 上下文，明确修掉上一轮指出但尚未解决的问题；不要把已经修好的问题改回去。",
        "- 修订后仍输出合法 JSON 分幕与分镜，不要把审查意见原文写进台词或旁白。",
    ]
    return "\n".join(parts)


async def react_episode_script(
    db: Session,
    project: Project,
    episode_number: int,
    runtime: dict[str, Any],
    *,
    extra_prompt: str = "",
    opening_hook: str = "",
    max_iterations: int = 5,
    start_from_existing: bool = False,
    initial_review: dict[str, Any] | None = None,
    progress_cb: ProgressCB = None,
) -> dict[str, Any]:
    max_iterations = max(1, min(5, int(max_iterations or 5)))
    number = int(episode_number or 1)

    async def report(p: float, msg: str) -> None:
        if progress_cb:
            try:
                await progress_cb(max(0.0, min(1.0, p)), msg)
            except Exception:
                pass

    episode = _get_episode(db, project.id, number)
    if start_from_existing and episode is None:
        raise ValueError("该集还没有剧本，不能从现有剧本开始 ReAct 调优")
    if not start_from_existing:
        episode = None

    current_extra = str(extra_prompt or "")
    original_extra = str(extra_prompt or "")
    previous_history: list[dict[str, Any]] = []
    iterations: list[dict[str, Any]] = []
    final_review: dict[str, Any] | None = None
    final_score = 0.0
    stop_reason = ""

    for n in range(1, max_iterations + 1):
        slot = 1.0 / max_iterations
        base = (n - 1) * slot
        need_generate = (not start_from_existing) or n > 1
        if need_generate:
            action = "generated" if n == 1 else "revised"
            await report(base + slot * 0.05, f"ReAct 第 {n}/{max_iterations} 轮：{'生成' if n == 1 else '按审查意见修订'}剧本")

            async def gen_progress(p: float, msg: str, iteration: int = n, offset: float = base) -> None:
                await report(offset + slot * 0.55 * float(p), f"ReAct 第 {iteration}/{max_iterations} 轮：{msg}")

            await generate_episode_script(
                db,
                project,
                number,
                runtime,
                extra_prompt=current_extra,
                opening_hook=opening_hook,
                revision_mode=bool(n > 1),
                progress_cb=gen_progress,
            )
            episode = _get_episode(db, project.id, number)
            if episode is None:
                raise RuntimeError("生成剧本后没有找到分集记录")
            await report(base + slot * 0.62, f"ReAct 第 {n}/{max_iterations} 轮：技能审查（带此前所有版本上下文）")
            reviewed = await review_episode_script(
                db,
                project,
                episode,
                runtime,
                history_context=(
                    "【ReAct 此前版本上下文（审查时用于比较，不要重复报告已修复问题）】\n"
                    + format_history(previous_history)
                    if previous_history
                    else ""
                ),
            )
            review = reviewed.get("review") if isinstance(reviewed, dict) else None
            if not isinstance(review, dict):
                raise RuntimeError("技能审查没有返回有效报告")
        else:
            if n == 1 and isinstance(initial_review, dict):
                action = "reviewed_existing"
                review = initial_review
            else:
                action = "reviewed_existing"
                await report(base + slot * 0.1, f"ReAct 第 {n}/{max_iterations} 轮：审查现有剧本")
                episode = _get_episode(db, project.id, number)
                if episode is None:
                    raise ValueError("该集还没有剧本，不能开始 ReAct 调优")
                reviewed = await review_episode_script(
                    db,
                    project,
                    episode,
                    runtime,
                    history_context=(
                        "【ReAct 此前版本上下文（审查时用于比较，不要重复报告已修复问题）】\n"
                        + format_history(previous_history)
                        if previous_history
                        else ""
                    ),
                )
                review = reviewed.get("review") if isinstance(reviewed, dict) else None
                if not isinstance(review, dict):
                    raise RuntimeError("技能审查没有返回有效报告")

        try:
            score = float(review.get("overall_score") or 0)
        except (TypeError, ValueError):
            score = 0.0
        final_review = review
        final_score = score
        iterations.append(
            {
                "iteration": n,
                "action": action,
                "score": score,
                "pass": bool(review.get("pass")),
                "priority_fix": str(review.get("priority_fix") or ""),
                "review": review,
            }
        )
        script_text = episode_script_text(db, episode) if episode is not None else ""
        previous_history.append(
            {
                "iteration": n,
                "action": action,
                "score": score,
                "pass": bool(review.get("pass")),
                "priority_fix": str(review.get("priority_fix") or ""),
                "review": review,
                "script_text": script_text,
            }
        )
        await report(base + slot * 0.82, f"ReAct 第 {n}/{max_iterations} 轮：技能审查 {score:g}/10")
        if score >= 10.0:
            stop_reason = "score_10"
            break
        if n >= max_iterations:
            stop_reason = "score_9_at_max_iterations" if score >= 9.0 else "max_iterations"
            break
        episode = _get_episode(db, project.id, number)
        if episode is None:
            raise RuntimeError("该集剧本不存在，无法继续修订")
        current_extra = build_revision_extra(
            db,
            episode,
            review,
            history=previous_history[:-1],
            original_extra=original_extra,
        )
        await report(base + slot * 0.92, f"第 {n} 轮 {score:g}/10，准备带全部上下文修订")

    await report(1.0, f"ReAct 完成：{len(iterations)} 轮，最终 {final_score:g}/10")
    return {
        "episode_id": episode.id if episode is not None else "",
        "episode_number": number,
        "title": episode.title if episode is not None else "",
        "max_iterations": max_iterations,
        "iterations_count": len(iterations),
        "final_score": final_score,
        "final_pass": bool(final_review.get("pass")) if isinstance(final_review, dict) else False,
        "accepted": final_score >= 9.0,
        "stop_reason": stop_reason,
        "iterations": iterations,
        "final_review": final_review or {},
    }
