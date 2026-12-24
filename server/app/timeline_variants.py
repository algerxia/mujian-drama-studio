"""按小说/知识图谱时间线识别并生成素材的时间阶段变体。

- 人物：童年、少年、青年、中年、老年等，只对时间线确实跨越多个年龄的角色生成；
- 场景/道具：火灾前后、拆迁前后、新旧、损坏/修复等持久状态，不因昼夜/天气/镜头角度生成；
- 变体存放在 StoryAsset.details["timeline"]，主图仍是当前形象。
"""
from __future__ import annotations

import copy
import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .llm import make_script_llm
from .models import Event, Project, StoryAsset
from .utils import extract_json
from .workflows import NEGATIVE

TYPE_LABEL = {"character": "人物", "location": "场景", "prop": "道具"}


def _asset_ref_path(url: str) -> Path | None:
    if not url:
        return None
    try:
        from .media_service import _abs_from_url

        p = _abs_from_url(url)
        return p if p.exists() else None
    except Exception:
        return None


def _timeline_digest(events: list[Event]) -> str:
    lines = []
    for ev in events:
        parts = "、".join(str(x) for x in (ev.participants or []) if x)
        lines.append(
            f"第{ev.chapter_index}章｜{ev.time_label or '时间未标注'}｜{ev.title}｜"
            f"{ev.summary}｜参与人:{parts or '无'}｜地点:{ev.location or '未标注'}"
        )
    return "\n".join(lines)


def _safe_key(raw: Any, used: set[str], idx: int) -> str:
    key = re.sub(r"[^a-z0-9_]+", "_", str(raw or "").strip().lower()).strip("_")
    if not key:
        key = f"v{idx}"
    key = key[:40]
    if key in used:
        n = 2
        while f"{key}_{n}" in used:
            n += 1
        key = f"{key}_{n}"
    return key


async def _json_call(llm: Any, messages: list[dict[str, str]], *, num_predict: int = 4096) -> Any:
    last: Exception | None = None
    msgs = list(messages)
    for _ in range(2):
        try:
            raw = await llm.chat(
                msgs,
                temperature=0.15,
                json_mode=True,
                num_ctx=16000,
                num_predict=num_predict,
                timeout=360.0,
            )
            return extract_json(raw)
        except Exception as exc:  # noqa: BLE001
            last = exc
            msgs.append(
                {
                    "role": "user",
                    "content": "上一次不是合法 JSON。请严格只输出合法 JSON，不要解释或代码块。",
                }
            )
    raise RuntimeError(f"时间线分析 JSON 解析失败: {last}")


async def analyze_timeline_variants(db: Session, project: Any, runtime: dict[str, Any]) -> dict[str, Any]:
    """分析项目素材：哪些人物需要年龄阶段、哪些场景/道具需要时间状态。不生成图片。"""
    events = db.execute(
        select(Event).where(Event.novel_id == project.novel_id).order_by(Event.chapter_index, Event.order_index)
    ).scalars().all()
    assets = db.execute(select(StoryAsset).where(StoryAsset.project_id == project.id)).scalars().all()
    if not assets:
        return {"assets_analyzed": 0, "variants": 0, "by_type": {}}
    timeline = _timeline_digest(events)
    llm = make_script_llm(runtime)
    variants_total = 0
    by_type: dict[str, int] = {}
    processed_ids: set[str] = set()
    now = datetime.now(timezone.utc).isoformat()

    for type_ in ("character", "location", "prop"):
        group = [a for a in assets if a.type == type_]
        if not group:
            continue
        def _asset_line(a: Any) -> str:
            app = a.appearance if isinstance(a.appearance, dict) else {}
            novel = app.get("novel") if isinstance(app.get("novel"), dict) else {}
            age = str(novel.get("age") or "").strip()
            gender = str(novel.get("gender") or "").strip()
            extra = f" | 已知年龄：{age}" if age else " | 已知年龄：未提供"
            extra += f" | 性别：{gender}" if gender else ""
            return f"- id={a.id} | name={a.name}{extra} | 当前描述：{(a.description or '')[:300]}"

        assets_text = "\n".join(_asset_line(a) for a in group)
        if type_ == "character":
            rule = (
                "人物规则：只有时间线确实跨越多个年龄（如小时候/少年/几年前/年轻时/中年/老年，且事件有时间证据）才输出；"
                "当前主图是主线当前年龄，不重复输出当前年龄；每个角色最多 1-3 个额外年龄阶段。"
                "严禁编造年龄：原文没有明确写具体岁数时，age_range 只能写相对时间（如 三年前 / 更年轻）或留空；"
                "不能因为事件写着“三年前”就擅自换算成“约5-7岁/幼年”，除非原文明确写了小时候/童年/幼年。"
                "如果只有时间线相对时间而没有明确的年龄阶段证据，label 用“三年前/更年轻”等时间状态，不要用“幼年/童年/老年”。"
                "visual_prompt 必须明确年龄阶段、面部/身体变化、发型、服装；不同年龄必须是同一人，但不要生成裸露/内衣/性感化形象。"
            )
        elif type_ == "location":
            rule = (
                "场景规则：只输出影响空间外观的持久时间状态（火灾前/后、拆迁前/后、翻修/破败/重建/封锁等）；"
                "不要因为白天/夜晚、晴天/下雪、镜头角度或人物站位不同而生成变体；每个场景最多 1-3 个额外状态。"
            )
        else:
            rule = (
                "道具规则：只输出影响物件外观的持久时间状态（新/旧、使用磨损、烧毁、撕毁、修复、丢失后替换等）；"
                "不要因为摆放位置、光线或镜头角度不同而生成变体；每个道具最多 1-3 个额外状态。"
            )
        prompt = f"""你是短剧改编的美术统筹。请依据下面的时间线和素材资料，判断哪些{type_ == 'character' and '人物' or ('场景' if type_ == 'location' else '道具')}需要按时间线制作额外阶段图。
只根据给出的信息判断，不要编造；没有明确时间变化就返回空 variants。

【时间线】
{timeline}

【待分析素材】
{assets_text}

{rule}

输出 JSON：
{{"assets":[{{"id":"素材id","reason":"判断依据","variants":[
  {{"key":"child / teen / young / middle_age / old 或 before_fire / after_fire 等英文短key",
    "label":"中文阶段名，如 童年 / 少年 / 火灾前 / 烧毁后",
    "age_range":"人物年龄或年龄段；场景/道具为空",
    "time_label":"时间线中的时间，如 三年前 / 腊月十七",
    "chapters":[1,2],
    "description":"这个阶段相对当前状态的外观变化（中文，50字内）",
    "visual_prompt":"用于出图的英文视觉描述，具体写年龄/脸部/发型/服装或场景道具变化，不含文字水印"
  }}]}}]}}
要求：
1. 只列出有明确时间证据的素材；没有变化的素材 variants 必须为空数组；
2. 每个变体必须给 chapters 或 time_label 至少一项证据；
3. 不要重复当前主图；不要输出“现在/当前/正常状态”；
4. 只输出合法 JSON。"""
        data = await _json_call(
            llm,
            [
                {"role": "system", "content": "你是严谨的影视美术统筹，只根据时间线和素材资料规划阶段变体，严格输出 JSON。"},
                {"role": "user", "content": prompt},
            ],
        )
        by_id = {a.id: a for a in group}
        by_name = {a.name: a for a in group}
        items = data.get("assets") if isinstance(data, dict) else []
        for item in items if isinstance(items, list) else []:
            if not isinstance(item, dict):
                continue
            asset = by_id.get(str(item.get("id") or "")) or by_name.get(str(item.get("name") or ""))
            if asset is None:
                continue
            raw_variants = item.get("variants") if isinstance(item.get("variants"), list) else []
            old_timeline = (asset.details or {}).get("timeline") if isinstance((asset.details or {}).get("timeline"), dict) else {}
            old_by_key = {
                str(v.get("key")): v
                for v in (old_timeline.get("variants") or [])
                if isinstance(v, dict) and v.get("key")
            }
            variants: list[dict[str, Any]] = []
            used: set[str] = set()
            for idx, raw in enumerate(raw_variants[:3], start=1):
                if not isinstance(raw, dict):
                    continue
                key = _safe_key(raw.get("key"), used, idx)
                used.add(key)
                label = str(raw.get("label") or raw.get("age_range") or f"阶段{idx}").strip()[:40]
                visual = str(raw.get("visual_prompt") or raw.get("description") or "").strip()
                if not visual:
                    continue
                previous = old_by_key.get(key) or {}
                variant = {
                    "key": key,
                    "label": label,
                    "age_range": str(raw.get("age_range") or "").strip()[:60],
                    "time_label": str(raw.get("time_label") or "").strip()[:60],
                    "chapters": raw.get("chapters") if isinstance(raw.get("chapters"), list) else [],
                    "description": str(raw.get("description") or "").strip()[:240],
                    "visual_prompt": visual[:1000],
                    "reason": str(item.get("reason") or "").strip()[:300],
                    "status": previous.get("status") or "pending",
                    "image_url": previous.get("image_url") or "",
                    "sheet": previous.get("sheet") or "",
                    "views": previous.get("views") if isinstance(previous.get("views"), list) else [],
                    "ref": previous.get("ref") or "",
                    "prompt": previous.get("prompt") or "",
                    "generated_at": previous.get("generated_at") or "",
                }
                variants.append(variant)
            old_details = dict(asset.details or {})
            old_details["timeline"] = {
                "analyzed_at": now,
                "type": type_,
                "variants": variants,
                "reason": str(item.get("reason") or "").strip()[:300],
            }
            asset.details = old_details
            processed_ids.add(asset.id)
            variants_total += len(variants)
            by_type[type_] = by_type.get(type_, 0) + len(variants)

    # 模型没返回的素材清空时间线，避免残留已不适用的旧变体
    for asset in assets:
        if asset.id in processed_ids:
            continue
        details = asset.details or {}
        new_details = dict(details)
        new_details["timeline"] = {"analyzed_at": now, "type": asset.type, "variants": [], "reason": ""}
        asset.details = new_details
    db.commit()
    return {"assets_analyzed": len(assets), "variants": variants_total, "by_type": by_type}


def _variant_prompt(asset: StoryAsset, variant: dict[str, Any]) -> tuple[str, str, str, str | None]:
    label = str(variant.get("label") or "阶段")
    age = str(variant.get("age_range") or variant.get("time_label") or "").strip()
    visual = str(variant.get("visual_prompt") or variant.get("description") or "").strip()
    base = (asset.prompt or asset.description or "").strip()
    if asset.type == "character":
        text = f"{asset.name} {asset.description or ''}"
        female = any(k in text for k in ("女", "她", "姑娘", "母亲", "妹妹", "姐姐", "婶", "嫂", "小姐", "夫人"))
        gender = "Woman" if female else "Man"
        age_part = f"at {label}" + (f" ({age})" if age else "")
        prompt = (
            "Character age-stage reference sheet, one single image in a clean 2x2 grid, four equal panels of the same person "
            f"{age_part}: top-left face close-up, top-right front full-body, bottom-left side full-body, bottom-right back full-body; "
            f"1930s Republic-era China, {gender}, same identity as the reference image but age-appropriate face, body, skin and posture; "
            f"{visual}; fully clothed in modest 1930s Chinese everyday clothing, non-sexualized, no bare shoulders; "
            "same person in all four panels, plain light grey studio background, soft even lighting, realistic photography, "
            "full body head to toe in the three body panels, no text labels, no watermark, no anime, no illustration"
        )
        negative = (
            NEGATIVE
            + ", nude, naked, lingerie, underwear, sexualized, revealing clothes, child sexualization, "
            "different person, different people, missing panel, extra limbs, extra heads, anime, illustration, text labels"
        )
        ref_url = str((asset.details or {}).get("face_ref") or asset.image_url or "")
    elif asset.type == "location":
        prompt = (
            "Location time-state reference sheet, one single image in a clean 2x2 grid, four equal panels of the same location "
            f"at {label}" + (f" ({age})" if age else "") + ": "
            "top-left wide establishing view, top-right reverse/alternate angle, bottom-left entrance or detail view, "
            "bottom-right top-down structure plan; "
            f"1930s Republic-era China; {asset.name}; {visual}; {base}; "
            "same architecture, layout and landmarks across panels; realistic cinematic production design, natural light, "
            "no readable signs, no text labels, no watermark, no people"
        )
        negative = NEGATIVE + ", different location, changing architecture, people, text labels, watermark, anime, illustration"
        ref_url = str(
            ((asset.details or {}).get("scene") or {}).get("master")
            or ((asset.details or {}).get("scene") or {}).get("master_exterior")
            or asset.image_url
            or ""
        )
    else:
        prompt = (
            "Prop time-state reference sheet, one single image in a clean 2x2 grid, four equal panels of the same object "
            f"at {label}" + (f" ({age})" if age else "") + ": "
            f"top-left front view, top-right side view, bottom-left back view, bottom-right detail/material close-up; "
            f"1930s Republic-era China; {asset.name}; {visual}; {base}; "
            "same material, color and key details across panels; plain light grey studio background, soft even lighting, "
            "studio product photography, no text labels, no watermark, no people"
        )
        negative = NEGATIVE + ", different object, different design, multiple objects, people, text labels, watermark, anime, illustration"
        ref_url = str(asset.image_url or "")
    return prompt, negative, ref_url, None


async def generate_timeline_variants(
    project_id: str,
    runtime: dict[str, Any],
    options: dict[str, Any] | None = None,
    progress_cb: Any = None,
) -> dict[str, Any]:
    """为已分析出的时间线变体生成 2x2 阶段图。"""
    from .db import SessionLocal
    from .media_service import _crop_grid_panel, _media_url, _sdxl_generate

    options = options or {}
    force = bool(options.get("force"))
    asset_ids = set(options.get("asset_ids") or [])
    settings = get_settings()
    settings.ensure_dirs()
    db = SessionLocal()
    results: list[dict[str, Any]] = []
    try:
        project = db.get(Project, project_id)
        if project is None:
            raise ValueError("项目不存在")
        assets = db.execute(select(StoryAsset).where(StoryAsset.project_id == project_id)).scalars().all()
        todo: list[tuple[StoryAsset, dict[str, Any]]] = []
        for asset in assets:
            if asset_ids and asset.id not in asset_ids:
                continue
            timeline = (asset.details or {}).get("timeline") if isinstance((asset.details or {}).get("timeline"), dict) else {}
            for v in timeline.get("variants") or []:
                if not isinstance(v, dict):
                    continue
                if v.get("status") == "ready" and v.get("image_url") and not force:
                    continue
                todo.append((asset, v))
        total = len(todo)
        ckpt = runtime.get("image_ckpt") or "RealVisXL_V4.0.safetensors"
        for idx, (asset, variant) in enumerate(todo):
            key = str(variant.get("key") or f"v{idx}")
            label = str(variant.get("label") or key)
            # 注意：SessionLocal expire_on_commit=False，JSON 字段必须用深拷贝替换，
            # 否则原地修改嵌套 dict 时 SQLAlchemy 的旧值也变了，检测不到变更、不会写库。
            generating_details = copy.deepcopy(asset.details or {})
            gen_timeline = dict(generating_details.get("timeline") or {})
            gen_variants = [dict(v) for v in (gen_timeline.get("variants") or [])]
            for v in gen_variants:
                if str(v.get("key")) == key:
                    v["status"] = "generating"
            gen_timeline["variants"] = gen_variants
            generating_details["timeline"] = gen_timeline
            asset.details = generating_details
            db.commit()
            try:
                prompt, negative, ref_url, _ = _variant_prompt(asset, variant)
                seed = int(hashlib.md5(f"{asset.name}|{key}".encode("utf-8")).hexdigest()[:8], 16) % (2**31 - 1)
                out_dir = settings.media_path / project.id / "assets" / asset.id / "timeline"
                out_dir.mkdir(parents=True, exist_ok=True)
                sheet_path = out_dir / f"{key}.png"
                ref_path = _asset_ref_path(ref_url)
                if progress_cb:
                    await progress_cb((idx + 0.02) / max(1, total), f"生成时间线变体 {idx + 1}/{total}：{asset.name} · {label}")
                data = await _sdxl_generate(
                    runtime,
                    prompt=prompt[:1800],
                    width=1536,
                    height=1536,
                    seed=seed,
                    ckpt=ckpt,
                    negative=negative,
                    ref_path=ref_path,
                    ark_refs=[ref_path] if ref_path is not None else None,
                    label=f"时间线变体 {asset.name}·{label}",
                    filename_prefix=f"drama/asset_{asset.id}_{key}",
                )
                sheet_path.write_bytes(data)
                view_paths: list[Path] = []
                for panel in range(4):
                    vp = out_dir / f"{key}_panel{panel + 1}.png"
                    _crop_grid_panel(sheet_path, vp, panel)
                    view_paths.append(vp)
                sheet_url = _media_url(sheet_path)
                views_urls = [_media_url(p) for p in view_paths]
                ready_details = copy.deepcopy(asset.details or {})
                ready_timeline = dict(ready_details.get("timeline") or {})
                ready_variants = [dict(v) for v in (ready_timeline.get("variants") or [])]
                for v in ready_variants:
                    if str(v.get("key")) == key:
                        v.update(
                            {
                                "status": "ready",
                                "image_url": sheet_url,
                                "sheet": sheet_url,
                                "views": views_urls,
                                "ref": views_urls[0],
                                "prompt": prompt,
                                "generated_at": datetime.now(timezone.utc).isoformat(),
                                "error": "",
                            }
                        )
                ready_timeline["variants"] = ready_variants
                ready_details["timeline"] = ready_timeline
                asset.details = ready_details
                db.commit()
                results.append({"ok": True, "asset_id": asset.id, "name": asset.name, "key": key, "label": label})
            except Exception as exc:  # noqa: BLE001
                try:
                    failed_details = copy.deepcopy(asset.details or {})
                    failed_timeline = dict(failed_details.get("timeline") or {})
                    failed_variants = [dict(v) for v in (failed_timeline.get("variants") or [])]
                    for v in failed_variants:
                        if str(v.get("key")) == key:
                            v["status"] = "failed"
                            v["error"] = str(exc)[:400]
                    failed_timeline["variants"] = failed_variants
                    failed_details["timeline"] = failed_timeline
                    asset.details = failed_details
                    db.commit()
                except Exception:
                    db.rollback()
                results.append({"ok": False, "asset_id": asset.id, "name": asset.name, "key": key, "error": str(exc)[:300]})
        if progress_cb:
            await progress_cb(1.0, f"时间线变体生成完成：{sum(1 for r in results if r.get('ok'))}/{total}")
        return {
            "total": total,
            "generated": sum(1 for r in results if r.get("ok")),
            "failed": sum(1 for r in results if not r.get("ok")),
            "results": results,
        }
    finally:
        db.close()
