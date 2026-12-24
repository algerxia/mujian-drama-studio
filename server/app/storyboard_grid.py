"""九宫格 / 25 宫格分镜表提示词生成。

接收本集剧本与镜头，拆成 9 或 25 个连续视觉节拍，按用户指定的
Nano Banana 结构生成英文分镜表提示词；不直接调用图像模型。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import SessionLocal
from .llm import make_script_llm
from .models import Episode, Project, Scene, Shot
from .prompt_pack import (
    GRID9_PROMPT_HEADER,
    GRID9_SYSTEM,
    GRID25_PROMPT_HEADER,
    GRID25_SYSTEM,
    GRID_STYLE_OPTIONS,
)
from .runtime import get_runtime
from .utils import extract_json


def _nc(text: Any, limit: int = 300) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def _episode_script_text(episode: Episode, scenes: list[Scene], shots: list[Shot]) -> str:
    lines: list[str] = [
        f"剧名：{episode.title or ''}",
        f"本集梗概：{episode.summary or ''}",
        f"开场钩子：{episode.hook or ''}",
        f"集尾悬念：{episode.cliffhanger or ''}",
    ]
    for sc in scenes:
        lines.append(f"\n第 {sc.no} 场｜{sc.title}｜{sc.interior}景·{sc.location}·{sc.time_of_day}")
        lines.append(f"动作：{sc.action or ''}")
        for d in sc.dialogue or []:
            if isinstance(d, dict):
                lines.append(f"{d.get('character') or ''}：{d.get('text') or ''}")
        scene_shots = [s for s in shots if s.scene_id == sc.id]
        for sh in scene_shots:
            lines.append(
                f"镜头 {sh.no}（{sh.duration}s，{sh.size}/{sh.angle}/{sh.movement}）："
                f"{sh.description or ''}｜台词：{(sh.dialogue or '').replace(chr(10), ' / ')}"
            )
    return "\n".join(lines)[:12000]


def _compose_prompt(
    panels: list[dict[str, Any]],
    count: int,
    style_key: str,
    characters_setting: str,
) -> str:
    style = GRID_STYLE_OPTIONS.get(style_key) or GRID_STYLE_OPTIONS["cinematic"]
    header = GRID9_PROMPT_HEADER if count == 9 else GRID25_PROMPT_HEADER
    rows = [header, f"[Genre/Style Keywords] {style['en']}.", f"[Character/Setting Definition] {characters_setting}"]
    for idx, item in enumerate(panels, start=1):
        camera = _nc(item.get("camera"), 200)
        action = _nc(item.get("action"), 900)
        rows.append(f'Panel {idx} (Text "{idx}"): {camera} - {action}' if camera else f'Panel {idx} (Text "{idx}"): {action}')
    if count == 9:
        rows.append(
            "Technical Parameters: Masterpiece, high fidelity text rendering for the numbers 1 through 9, "
            "ultra-detailed, high contrast, distinct and clean separation between the 9 panels, consistent character design, "
            "masterful cinematic composition, 3:4 aspect ratio."
        )
    else:
        rows.append(
            "Technical Parameters: High contrast, distinct separation between the 25 panels, highly detailed, "
            "consistent character design, masterful cinematic composition, 3:4 aspect ratio, "
            "high fidelity text rendering for the numbers 1 through 25."
        )
    return "\n".join(rows)


async def generate_storyboard_grid_prompt(
    project_id: str,
    episode_number: int,
    panels: int,
    style: str = "cinematic",
) -> dict[str, Any]:
    """拆 9/25 个视觉节拍，保存并返回英文分镜表提示词。"""
    count = 25 if int(panels or 9) == 25 else 9
    style_key = style if style in GRID_STYLE_OPTIONS else "cinematic"
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if project is None:
            raise ValueError("项目不存在")
        episode = db.execute(
            select(Episode).where(Episode.project_id == project_id, Episode.number == episode_number)
        ).scalars().first()
        if episode is None:
            raise ValueError("该集还没有剧本，请先生成剧本")
        scenes = db.execute(select(Scene).where(Scene.episode_id == episode.id).order_by(Scene.no)).scalars().all()
        shots = db.execute(
            select(Shot).where(Shot.episode_id == episode.id).order_by(Shot.no)
        ).scalars().all()
        if not scenes:
            raise ValueError("该集还没有剧本场景")
        script_text = _episode_script_text(episode, scenes, shots)
        runtime = get_runtime(db)
    finally:
        db.close()

    system = GRID9_SYSTEM if count == 9 else GRID25_SYSTEM
    style_en = (GRID_STYLE_OPTIONS.get(style_key) or GRID_STYLE_OPTIONS["cinematic"])["en"]
    user = f"""请基于下面的第 {episode_number} 集剧本，拆成 {count} 个连续视觉节拍。
风格关键词：{style_en}
输出 JSON：{{"characters_setting":"英文的人物/场景/一致性设定","panels":[{{"no":1,"camera":"...","action":"..."}}]}}，panels 必须恰好 {count} 项（编号 1-{count}），不能少、不能多。
动作要完整覆盖本集关键情节与结尾钩子；镜头语言用英文，人物/场景/道具跨节拍一致。

【剧本】
{script_text}"""
    llm = make_script_llm(runtime)
    data: Any = None
    last_error: Exception | None = None
    for attempt in range(2):
        prompt = user if attempt == 0 else user + f"\n\n上次结果节拍数不符合 {count} 项，请严格输出恰好 {count} 个 panels。"
        try:
            raw = await llm.chat(
                [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                temperature=0.55 if attempt == 0 else 0.4,
                json_mode=True,
                num_ctx=24576,
                num_predict=7000,
                timeout=900.0,
            )
            parsed = extract_json(raw)
            if isinstance(parsed, dict) and isinstance(parsed.get("panels"), list):
                data = parsed
                break
        except Exception as exc:  # noqa: BLE001
            last_error = exc
    if not isinstance(data, dict) or not isinstance(data.get("panels"), list):
        raise RuntimeError(f"分镜表提示词生成失败：{last_error or '模型未返回有效 JSON'}")

    raw_panels = [p for p in data["panels"] if isinstance(p, dict)]
    if len(raw_panels) != count:
        raise RuntimeError(f"模型返回了 {len(raw_panels)} 个节拍，要求 {count} 个；请重试")
    normalized: list[dict[str, Any]] = []
    for i, item in enumerate(raw_panels, start=1):
        normalized.append(
            {
                "no": i,
                "camera": _nc(item.get("camera") or item.get("shot") or "", 200),
                "action": _nc(item.get("action") or item.get("description") or "", 900),
            }
        )
    characters_setting = _nc(
        data.get("characters_setting") or "Consistent character design, costumes, locations and props across all panels.",
        2400,
    )
    prompt = _compose_prompt(normalized, count, style_key, characters_setting)

    result = {
        "panels": count,
        "style": style_key,
        "style_label": (GRID_STYLE_OPTIONS.get(style_key) or GRID_STYLE_OPTIONS["cinematic"])["label"],
        "characters_setting": characters_setting,
        "beats": normalized,
        "prompt": prompt,
        "model": runtime.get("script_llm_model") or runtime.get("llm_model") or "",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    db = SessionLocal()
    try:
        episode = db.execute(
            select(Episode).where(Episode.project_id == project_id, Episode.number == episode_number)
        ).scalars().first()
        if episode is not None:
            existing = dict(episode.storyboard_grids or {})
            existing[str(count)] = result
            episode.storyboard_grids = existing
            db.commit()
    finally:
        db.close()
    return result
