"""课程模式：分镜组 + 10–13 秒视频节点 + Seedance 2.5 参考生视频。

与当前「逐镜首尾帧 + RunningHub」并存。课程模式复用项目现有角色/场景/道具设定卡
与镜头首帧：把 2–5 个连续镜头拼成一个宽屏分镜组，作为视频节点的顺序参考；
再把节点内每个镜头按精确时间码写进提示词，交给 Seedance 2.5 生成一个连续节点视频，
最后按镜头时长切回 `shot_XX.mp4`，交给现有后期合成。
"""
from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path
from typing import Any, Awaitable, Callable

from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from .cinematic_prompts import STYLE_HEADER
from .config import get_settings
from .db import SessionLocal
from .models import Episode, Project, Scene, Shot, StoryAsset
from .runninghub import generate_video as runninghub_generate_video
from .runtime import get_runtime
from .seedance import SeedanceError, generate_video as seedance_generate_video

ProgressCB = Callable[[float, str], Awaitable[None]] | None

COURSE_SEEDANCE_MODEL = "doubao-seedance-2-5-flash-261115"
COURSE_RESOLUTION = "720p"
NODE_MIN_SECONDS = 10
NODE_MAX_SECONDS = 13


def _abs(url: str) -> Path | None:
    from .media_service import _abs_from_url

    if not url:
        return None
    p = _abs_from_url(url)
    return p if p.exists() else None


def _shot_dir(project_id: str, episode_id: str, shot_id: str) -> Path:
    from .media_service import _shot_dir as sd

    return sd(project_id, episode_id, shot_id)


def _add_asset(db: Session, **kwargs: Any) -> None:
    from .media_service import _add_asset as add

    add(db, **kwargs)


def _media_url(path: Path) -> str:
    from .media_service import _media_url as mu

    return mu(path)


def group_course_nodes(shots: list[Shot]) -> list[list[Shot]]:
    """按顺序把镜头组成 10–13 秒的节点；最后一个节点不足 10 秒也保留。"""
    groups: list[list[Shot]] = []
    current: list[Shot] = []
    total = 0.0
    for shot in shots:
        d = max(1.0, float(shot.duration or 4.0))
        if current and total + d > NODE_MAX_SECONDS:
            groups.append(current)
            current = []
            total = 0.0
        current.append(shot)
        total += d
        if total >= NODE_MIN_SECONDS:
            groups.append(current)
            current = []
            total = 0.0
    if current:
        groups.append(current)
    return groups


def node_plan(shots: list[Shot]) -> list[dict[str, Any]]:
    plan: list[dict[str, Any]] = []
    for i, group in enumerate(group_course_nodes(shots), start=1):
        plan.append(
            {
                "no": i,
                "shot_nos": [s.no for s in group],
                "shots": len(group),
                "duration": round(sum(float(s.duration or 4.0) for s in group), 2),
                "start": round(sum(float(s.duration or 4.0) for g in group_course_nodes(shots)[: i - 1] for s in g), 2),
            }
        )
    return plan


def _contact_sheet(group: list[Shot], out_path: Path) -> Path:
    """把节点内各镜头首帧拼成宽屏顺序版分镜组（不写编号，避免被视频模型抄进画面）。"""
    paths = [_abs(s.image_url or "") for s in group]
    if any(p is None for p in paths):
        raise ValueError("课程模式需要所有镜头首帧，请先生成缺失的分镜首帧")
    imgs = [Image.open(p).convert("RGB") for p in paths if p is not None]
    target_h = 720
    panel_w = 405
    gap = 8
    canvas = Image.new("RGB", (panel_w * len(imgs) + gap * (len(imgs) - 1), target_h), (248, 248, 246))
    for i, im in enumerate(imgs):
        im.thumbnail((panel_w, target_h))
        # 等比裁切/居中，避免 9:16 被拉伸
        scale = max(panel_w / im.width, target_h / im.height)
        im = im.resize((int(im.width * scale), int(im.height * scale)), Image.LANCZOS)
        left = max(0, (im.width - panel_w) // 2)
        top = max(0, (im.height - target_h) // 2)
        im = im.crop((left, top, left + panel_w, top + target_h))
        canvas.paste(im, (i * (panel_w + gap), 0))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=92)
    return out_path


def _node_text(group: list[Shot], scenes: dict[str, Scene]) -> str:
    bits: list[str] = []
    for sh in group:
        sc = scenes.get(sh.scene_id)
        bits.append(sh.description or "")
        bits.append(sh.dialogue or "")
        bits.append(_clean_shot_detail(sh))
        if sc:
            bits.append(sc.location or "")
    return "\n".join(bits)


def _asset_refs(db: Session, project: Project, group: list[Shot], scenes: dict[str, Scene]) -> list[dict[str, Any]]:
    """节点相关角色/场景/道具设定卡，按与本场动作/台词的匹配度筛。

    Seedance 2.5 flash 的 content 最多 10 张图；分镜组占 1 张，因此资产图最多 9 张。
    """
    text = _node_text(group, scenes)
    # 角色只按台词说话人和分镜描述匹配，避免“女掌柜”误命中独立的“掌柜”资产。
    desc_text = "\n".join(
        [sh.description or "" for sh in group]
        + [sh.dialogue or "" for sh in group]
        + [(scenes.get(sh.scene_id).location or "") for sh in group if scenes.get(sh.scene_id)]
    )
    speakers: set[str] = set()
    for sh in group:
        for line in (sh.dialogue or "").splitlines():
            if "：" in line:
                speakers.add(line.split("：", 1)[0].replace("（内心OS）", "").strip())
            elif ":" in line:
                speakers.add(line.split(":", 1)[0].strip())
    rows = db.execute(
        select(StoryAsset)
        .where(StoryAsset.project_id == project.id, StoryAsset.status == "ready")
        .order_by(StoryAsset.type, StoryAsset.name)
    ).scalars().all()
    refs: list[dict[str, Any]] = []

    def add(label: str, url: str) -> None:
        p = _abs(url)
        if p is not None and len(refs) < 9:
            refs.append({"label": label, "path": p})

    # 注意：Seedance 2.5 flash 对“疑似真人”的输入图审核非常严；角色三视图/服装设定卡
    # 容易被判为真人（content[N] may contain real person）。人物由分镜组中的首帧承载，
    # 这里只传场景/道具设定卡，避免整节点直接失败。
    locations: list[StoryAsset] = []
    props: list[StoryAsset] = []
    for a in rows:
        name = str(a.name or "").strip()
        if not name:
            continue
        if a.type == "location":
            if name in text:
                locations.append(a)
        elif a.type == "prop":
            if name in text:
                props.append(a)
    for a in locations:
        add(f"场景「{a.name}」", a.image_url or "")
    for a in props:
        add(f"道具「{a.name}」", a.image_url or "")
    return refs


def _clean_shot_detail(shot: Shot) -> str:
    text = (shot.video_prompt or shot.description or "").strip()
    # 去掉导演提示词里的全局风格头/参考素材/固定音色，只保留本镜五段正文；
    # 否则节点提示词会同时出现旧的 ALEXA 风格和新的 IMAX 风格。
    m = re.search(r"场景环境[：:]", text)
    if m:
        text = text[m.start():]
    text = re.sub(r"^\s*\d+(?:\.\d+)?\s*[-–—~至]\s*\d+(?:\.\d+)?\s*秒[ \t]*\n?", "", text)
    text = re.sub(r"@(?:图|音频)\s*\d+", "", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _build_node_prompt(
    project: Project,
    group: list[Shot],
    scenes: dict[str, Scene],
    node_no: int,
    group_path: Path,
    refs: list[dict[str, Any]],
) -> tuple[str, float]:
    total = sum(max(1.0, float(s.duration or 4.0)) for s in group)
    ref_parts = [f"图片1=分镜组（宽屏顺序版：从左到右依次为镜头{'、'.join(str(s.no) for s in group)}，每格只作顺序/构图/动作参考，不要把分格线、编号、白框生成进画面）"]
    for i, ref in enumerate(refs, start=2):
        ref_parts.append(f"图片{i}={ref['label']}")
    style = (project.style or "").strip()
    lines = [
        "课程模式视频节点提示词。",
        f"{STYLE_HEADER}",
        (f"整体风格补充：{style}。" if style else ""),
        f"本节点是第 {node_no} 个视频节点，总时长 {total:.0f} 秒，包含 {len(group)} 个镜头；请严格按时间顺序生成一个连续片段，镜头之间自然硬切，不要添加字幕、文字、编号、分格线、白框、水印。",
        "参考：" + "；".join(ref_parts) + "。人物外貌、服装与站位以分镜组内首帧为准；场景和道具以单独资产图为准；分镜组同时作顺序和构图参考。",
        f"画幅：{project.format or '竖屏'} {project.aspect_ratio or '9:16'}；音频随视频生成；对白用中文现场说出，口型同步；不要背景音乐；不要旁白（除台词标记）。",
        "",
    ]
    cursor = 0.0
    for sh in group:
        end = cursor + max(1.0, float(sh.duration or 4.0))
        sc = scenes.get(sh.scene_id)
        detail = _clean_shot_detail(sh)
        def _tc(t: float) -> str:
            return f"{int(t // 60)}:{t % 60:05.2f}"
        bits = [
            f"{_tc(cursor)}-{_tc(end)} 秒｜镜头 {sh.no}（{sh.size}/{sh.angle}/{sh.movement}）",
            f"场景：{(sc.location if sc else '')}（{sc.time_of_day if sc else ''}）。",
            f"动作与镜头：{detail}",
        ]
        if (sh.dialogue or "").strip():
            bits.append("对白：" + sh.dialogue.strip().replace("\n", " / "))
        if (sh.sfx or "").strip():
            bits.append("环境声/动作声：" + sh.sfx.strip())
        bits.append("镜头结束时为下一镜留出可承接的动作/视线状态。")
        lines.append("\n".join(bits))
        lines.append("")
        cursor = end
    lines.extend(
        [
            f"时长控制：目标精确时长 {total:.0f} 秒；每个镜头在各自时间码内完成动作，最后多出的尾帧只做静止或呼吸式延续，后期会裁回目标时长。",
            "连续性约束：同一人物脸、发型、体型、服装、道具、场景结构与光线全程一致；禁止换脸、换装、凭空新增人物/道具；禁止字幕/水印/编号/分格线。",
        ]
    )
    return "\n".join(lines)[:9000], total


async def _run_ffmpeg(args: list[str]) -> None:
    settings = get_settings()
    proc = await asyncio.create_subprocess_exec(
        settings.ffmpeg_bin,
        *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, err = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg 失败：{err.decode(errors='ignore')[-400:]}")


async def split_node_to_shots(
    node_path: Path,
    group: list[Shot],
    project_id: str,
    episode_id: str,
) -> list[dict[str, Any]]:
    """把节点视频按镜头时间切回 shot_XX.mp4，分别挂回每个镜头。"""
    out: list[dict[str, Any]] = []
    cursor = 0.0
    for sh in group:
        dur = max(1.0, float(sh.duration or 4.0))
        out_path = _shot_dir(project_id, episode_id, sh.id) / f"shot_{sh.no:02d}.mp4"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        await _run_ffmpeg(
            [
                "-y", "-hide_banner", "-loglevel", "error",
                "-ss", f"{cursor:.3f}", "-i", str(node_path), "-t", f"{dur:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart",
                str(out_path),
            ]
        )
        out.append({"shot": sh, "path": out_path, "start": cursor, "duration": dur})
        cursor += dur
    return out


async def generate_course_videos(
    episode_id: str,
    runtime: dict[str, Any],
    options: dict[str, Any] | None = None,
    progress_cb: ProgressCB = None,
) -> dict[str, Any]:
    """生成课程模式视频节点：分镜组 → Seedance 2.5 节点视频 → 切回逐镜。"""
    options = options or {}
    force = bool(options.get("force", True))

    async def report(p: float, msg: str) -> None:
        if progress_cb:
            try:
                await progress_cb(max(0.0, min(1.0, p)), msg)
            except Exception:
                pass

    db = SessionLocal()
    try:
        episode = db.get(Episode, episode_id)
        if episode is None:
            raise ValueError("分集不存在")
        project = db.get(Project, episode.project_id)
        if project is None:
            raise ValueError("项目不存在")
        scenes = db.execute(select(Scene).where(Scene.episode_id == episode.id).order_by(Scene.no)).scalars().all()
        shots: list[Shot] = []
        for sc in scenes:
            shots.extend(db.execute(select(Shot).where(Shot.scene_id == sc.id).order_by(Shot.no)).scalars().all())
        if not shots:
            raise ValueError("该集还没有分镜，请先生成剧本")
        missing_img = [s.no for s in shots if not s.image_url]
        if missing_img:
            raise ValueError(f"镜头 {missing_img} 还没有首帧，请先生成首帧")
        scene_map = {sc.id: sc for sc in scenes}
        groups = group_course_nodes(shots)
        node_limit = int(options.get("node_limit") or 0)
        if node_limit > 0:
            groups = groups[:node_limit]
        existing_nodes = [
            n for n in (episode.course_nodes or []) if isinstance(n, dict) and n.get("no")
        ]
        base = get_settings().data_path / "media" / project.id / episode.id / "course"
        base.mkdir(parents=True, exist_ok=True)
        project_id_val = project.id
        episode_id_val = episode.id
        warnings: list[str] = []
    finally:
        db.close()

    provider = str((options.get("video_provider") or runtime.get("video_provider") or "runninghub")).strip().lower()
    use_runninghub = provider in ("runninghub", "rh", "happywan", "happywan_standard")
    course_res = "480p" if use_runninghub else COURSE_RESOLUTION
    course_model = "HappyWan Standard" if use_runninghub else COURSE_SEEDANCE_MODEL
    numbered = list(enumerate(groups, start=1))
    if not force:
        numbered = [
            (no, group)
            for no, group in numbered
            if not any(int(n.get("no") or 0) == no and n.get("status") == "done" for n in existing_nodes)
        ]
    node_records: list[dict[str, Any]] = [n for n in existing_nodes if isinstance(n, dict) and n.get("no")]
    if not numbered:
        return {"mode": "course", "nodes": sorted(node_records, key=lambda n: int(n.get("no") or 0)), "warnings": [], "skipped": True, "model": COURSE_SEEDANCE_MODEL}

    from .ark import ark_api_key

    if not ark_api_key():
        raise SeedanceError("未配置 ARK_API_KEY，课程模式无法调用 Seedance 2.5")

    total_nodes = len(numbered)

    def _put_record(record: dict[str, Any]) -> None:
        nonlocal node_records
        node_records = [n for n in node_records if int(n.get("no") or 0) != int(record.get("no") or 0)]
        node_records.append(record)
        node_records.sort(key=lambda n: int(n.get("no") or 0))

    for run_idx, (node_no, group) in enumerate(numbered, start=1):
        node_dur = sum(max(1.0, float(s.duration or 4.0)) for s in group)
        await report(0.02 + 0.94 * (run_idx - 1) / total_nodes, f"课程节点 {node_no}/{total_nodes}：拼分镜组（镜头 {group[0].no}-{group[-1].no}，{node_dur:.0f}s）")
        db = SessionLocal()
        try:
            proj = db.get(Project, project_id_val)
            ep_scenes = {sc.id: sc for sc in db.execute(select(Scene).where(Scene.episode_id == episode_id_val)).scalars().all()}
            group_path = base / f"group_{node_no:02d}.png"
            _contact_sheet(group, group_path)
            refs = _asset_refs(db, proj, group, ep_scenes)
            node_prompt, node_dur = _build_node_prompt(proj, group, ep_scenes, node_no, group_path, refs)
            _add_asset(
                db,
                project_id=project_id_val,
                episode_id=episode_id_val,
                kind="storyboard_group",
                path=group_path,
                mime="image/png",
                meta={
                    "node_no": node_no,
                    "shot_nos": [s.no for s in group],
                    "duration": node_dur,
                    "refs": [{"label": r["label"], "path": str(r["path"])} for r in refs],
                },
            )
            db.commit()
            aspect = proj.aspect_ratio or "9:16"
            group_nos = [s.no for s in group]
            group_dur = node_dur
            group_shot_ids = [s.id for s in group]
            node_refs = refs
        finally:
            db.close()

        await report(0.02 + 0.94 * (run_idx - 1) / total_nodes + 0.05 / total_nodes, f"课程节点 {node_no}/{total_nodes}：{course_model} 生成 {group_dur:.0f}s 连续节点…")
        t0 = time.time()
        group_ref_label = "分镜组"
        try:
            if use_runninghub:
                # RunningHub HappyWan 的参考图编号写法是“图1、图2…”，把节点提示词里的“图片N”统一改写。
                rh_prompt = re.sub(r"图片(\d+)", r"图\1", node_prompt)
                node_prompt = rh_prompt
                data, vmeta = await runninghub_generate_video(
                    runtime,
                    image_paths=[group_path] + [r["path"] for r in node_refs],
                    prompt=rh_prompt,
                    duration=int(round(group_dur)),
                    resolution="480p",
                    aspect_ratio=aspect,
                    audio=True,
                    timeout=7200.0,
                    progress_cb=None,
                )
            else:
                data, vmeta = await seedance_generate_video(
                    runtime,
                    reference_paths=[group_path] + [r["path"] for r in node_refs],
                    prompt=node_prompt,
                    duration=int(round(group_dur)),
                    resolution=COURSE_RESOLUTION,
                    model=COURSE_SEEDANCE_MODEL,
                    generate_audio=True,
                    ratio=aspect,
                    prompt_limit=9000,
                    timeout=5400.0,
                    progress_cb=None,
                )
        except Exception as exc:  # noqa: BLE001
            msg = str(exc)
            # 分镜组里若含较近人脸，Seedance 可能整组判“疑似真人”。降级为只用本节点
            # 第一镜的宽景藏身首帧作空间参考，近景改由提示词描述，避免整节点失败。
            if (not use_runninghub) and ("real person" in msg.lower() or "内容审核" in msg) and len(group) > 1:
                fb_path = base / f"group_{node_no:02d}_fallback.png"
                _contact_sheet([group[0]], fb_path)
                fb_prompt = re.sub(
                    r"图片1=分镜组（[^）]*）",
                    f"图片1=镜头{group[0].no}首帧（藏身宽景参考；本节点不提供近景人脸参考，近景按提示词生成）",
                    node_prompt,
                )
                await report(0.02 + 0.94 * (run_idx - 1) / total_nodes + 0.05 / total_nodes, f"课程节点 {node_no}/{total_nodes}：分镜组人脸审核未过，改用镜头{group[0].no}宽景首帧重试…")
                try:
                    data, vmeta = await seedance_generate_video(
                        runtime,
                        reference_paths=[fb_path] + [r["path"] for r in node_refs],
                        prompt=fb_prompt,
                        duration=int(round(group_dur)),
                        resolution=COURSE_RESOLUTION,
                        model=COURSE_SEEDANCE_MODEL,
                        generate_audio=True,
                        ratio=aspect,
                        prompt_limit=9000,
                        timeout=5400.0,
                        progress_cb=None,
                    )
                    group_path = fb_path
                    node_prompt = fb_prompt
                    group_ref_label = f"镜头{group[0].no}宽景首帧（分镜组降级）"
                except Exception as exc2:  # noqa: BLE001
                    exc = exc2
                else:
                    warnings.append(f"课程节点 {node_no} 分镜组因人脸审核降级为镜头{group[0].no}宽景首帧，已重试成功")
                    exc = None  # type: ignore[assignment]
            if exc is not None:
                warnings.append(f"课程节点 {node_no} Seedance 2.5 生成失败：{exc}")
                _put_record(
                    {
                        "no": node_no,
                        "shot_nos": group_nos,
                        "duration": group_dur,
                        "group_url": _media_url(group_path),
                        "status": "failed",
                        "error": str(exc)[:500],
                    }
                )
                db = SessionLocal()
                try:
                    ep = db.get(Episode, episode_id_val)
                    if ep is not None:
                        ep.course_nodes = list(node_records)
                        db.commit()
                finally:
                    db.close()
                continue

        node_path = base / f"node_{node_no:02d}.mp4"
        node_path.write_bytes(data)
        provider_meta = vmeta.get("provider") or ("runninghub" if use_runninghub else "seedance")
        model_meta = vmeta.get("model") or course_model
        resolution_meta = vmeta.get("resolution") or course_res
        await report(0.02 + 0.94 * run_idx / total_nodes, f"课程节点 {node_no}/{total_nodes}：已生成 {len(data)/1024/1024:.1f}MB，切回逐镜…")
        # 重新打开 DB 写回分镜视频
        db = SessionLocal()
        try:
            ep = db.get(Episode, episode_id_val)
            proj = db.get(Project, project_id_val)
            group_shots = [db.get(Shot, sid) for sid in group_shot_ids]
            group_shots = [s for s in group_shots if s is not None]
            split = await split_node_to_shots(node_path, group_shots, project_id_val, episode_id_val)
            for item in split:
                sh = item["shot"]
                sh.video_url = _media_url(item["path"])
                sh.status = "已出片"
                _add_asset(
                    db,
                    project_id=project_id_val,
                    episode_id=episode_id_val,
                    shot_id=sh.id,
                    kind="video",
                    path=item["path"],
                    mime="video/mp4",
                    meta={
                        "provider": provider_meta,
                        "model": model_meta,
                        "video_mode": "course_node",
                        "node_no": node_no,
                        "node_duration": group_dur,
                        "shot_seconds": sh.duration,
                        "task_id": vmeta.get("task_id") or "",
                        "resolution": resolution_meta,
                        "generate_audio": True,
                        "source_node": str(node_path),
                        "group_url": _media_url(group_path),
                    },
                )
            _add_asset(
                db,
                project_id=project_id_val,
                episode_id=episode_id_val,
                kind="video_node",
                path=node_path,
                mime="video/mp4",
                meta={
                    "provider": provider_meta,
                    "model": model_meta,
                    "node_no": node_no,
                    "shot_nos": group_nos,
                    "duration": group_dur,
                    "prompt": node_prompt,
                    "reference_count": 1 + len(node_refs),
                    "reference_labels": [group_ref_label] + [r["label"] for r in node_refs],
                    "task_id": vmeta.get("task_id") or "",
                    "resolution": resolution_meta,
                    "ratio": aspect,
                    "generate_audio": True,
                    "usage": vmeta.get("usage") or {},
                    "elapsed_sec": round(time.time() - t0, 1),
                },
            )
            _put_record(
                {
                    "no": node_no,
                    "shot_nos": group_nos,
                    "duration": group_dur,
                    "group_url": _media_url(group_path),
                    "video_url": _media_url(node_path),
                    "status": "done",
                    "elapsed_sec": round(time.time() - t0, 1),
                    "reference_count": 1 + len(node_refs),
                    "task_id": vmeta.get("task_id") or "",
                }
            )
            if ep is not None:
                ep.course_nodes = list(node_records)
            db.commit()
        finally:
            db.close()

    await report(1.0, "课程节点视频生成完成")
    return {"mode": "course", "nodes": node_records, "warnings": warnings, "model": course_model, "provider": provider}
