"""后台任务：创建、执行、进度更新与启动恢复。"""
from __future__ import annotations

import asyncio
import traceback
from typing import Any, Awaitable, Callable

from sqlalchemy import select

from .db import SessionLocal
from .models import Job, Project, StoryAsset

# 可继续执行的任务类型；未列出的新类型默认也支持，仅用于显式排除。
NON_RESUMABLE_KINDS: set[str] = set()
RESUMABLE_STATUSES = {"failed", "cancelled"}
from .runtime import get_runtime
from .utils import new_id

_tasks: set[asyncio.Task] = set()
_task_by_job: dict[str, asyncio.Task] = {}

ProgressCB = Callable[[float, str], Awaitable[None]]


async def _set_progress(job_id: str, progress: float, message: str) -> None:
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if job is None:
            return
        job.progress = max(0.0, min(1.0, float(progress)))
        job.message = str(message)[:500]
        if job.status == "queued":
            job.status = "running"
        db.commit()
    finally:
        db.close()


async def _dispatch(kind: str, payload: dict[str, Any], progress_cb: ProgressCB) -> dict[str, Any]:
    if kind == "ingest":
        from .ingest import ingest_novel

        return await ingest_novel(
            payload["novel_id"],
            payload.get("options") or {},
            progress_cb=progress_cb,
        )
    if kind == "appearance_backfill":
        from .appearance_backfill import backfill_novel_appearance

        return await backfill_novel_appearance(payload["novel_id"], progress_cb=progress_cb)
    if kind == "generate_novel":
        from .novel_generator import generate_novel

        return await generate_novel(payload, progress_cb=progress_cb)
    if kind == "cinematic_prompts":
        from .cinematic_prompts import generate_cinematic_prompts, review_cinematic_prompts
        from .models import Episode

        db = SessionLocal()
        try:
            runtime = get_runtime(db)
        finally:
            db.close()
        result = await generate_cinematic_prompts(
            payload["project_id"],
            int(payload.get("episode_number", 1)),
            runtime,
            progress_cb=progress_cb,
            review_feedback=payload.get("review_feedback") or "",
        )
        # 按审查意见重写后自动再审查一次；只重写/审查文本，不触发视频生成。
        if payload.get("review_feedback"):
            db = SessionLocal()
            try:
                project = db.get(Project, payload["project_id"])
                episode = db.execute(
                    select(Episode).where(
                        Episode.project_id == payload["project_id"],
                        Episode.number == int(payload.get("episode_number", 1)),
                    )
                ).scalars().first()
                if project is not None and episode is not None and episode.cinematic_prompts:
                    try:
                        reviewed = await review_cinematic_prompts(db, project, episode, runtime)
                        result["cinematic_review"] = reviewed.get("review") or {}
                        result["review_score"] = (reviewed.get("review") or {}).get("overall_score")
                    except Exception as exc:  # noqa: BLE001
                        # 文本重写已经成功；自动复审失败不应把已经生成的新提示词任务判失败
                        db.rollback()
                        result["review_error"] = str(exc)[:400]
            finally:
                db.close()
        return result
    if kind == "script":
        from .script_gen import generate_episode_script

        db = SessionLocal()
        try:
            project = db.get(Project, payload["project_id"])
            if project is None:
                raise ValueError("项目不存在")
            runtime = get_runtime(db)
            return await generate_episode_script(
                db,
                project,
                int(payload.get("episode_number", 1)),
                runtime,
                extra_prompt=payload.get("extra_prompt") or "",
                opening_hook=payload.get("opening_hook") or "",
                progress_cb=progress_cb,
            )
        finally:
            db.close()
    if kind == "script_react":
        from .script_react import react_episode_script

        db = SessionLocal()
        try:
            project = db.get(Project, payload["project_id"])
            if project is None:
                raise ValueError("项目不存在")
            runtime = get_runtime(db)
            return await react_episode_script(
                db,
                project,
                int(payload.get("episode_number", 1)),
                runtime,
                extra_prompt=payload.get("extra_prompt") or "",
                opening_hook=payload.get("opening_hook") or "",
                max_iterations=int(payload.get("max_iterations") or 5),
                start_from_existing=bool(payload.get("start_from_existing")),
                initial_review=payload.get("initial_review"),
                progress_cb=progress_cb,
            )
        finally:
            db.close()
    if kind in ("voice_design", "voice_design_all"):
        from .voice import design_asset_voice, design_project_voices

        db = SessionLocal()
        try:
            runtime = get_runtime(db)
        finally:
            db.close()
        if kind == "voice_design":
            db = SessionLocal()
            try:
                asset = db.get(StoryAsset, payload["asset_id"])
                if asset is None:
                    raise ValueError("素材不存在")
                return await design_asset_voice(
                    db,
                    asset,
                    runtime,
                    force=bool(payload.get("force", True)),
                )
            finally:
                db.close()
        return await design_project_voices(
            payload["project_id"],
            runtime,
            force=bool(payload.get("force", False)),
            progress_cb=progress_cb,
        )

    if kind == "timeline_generate":
        from .timeline_variants import analyze_timeline_variants, generate_timeline_variants

        db = SessionLocal()
        try:
            project = db.get(Project, payload["project_id"])
            if project is None:
                raise ValueError("项目不存在")
            runtime = get_runtime(db)
            assets = db.execute(
                select(StoryAsset).where(StoryAsset.project_id == project.id)
            ).scalars().all()
            analyzed = any(
                isinstance((a.details or {}).get("timeline"), dict)
                and ((a.details or {}).get("timeline") or {}).get("analyzed_at")
                for a in assets
            )
            if not analyzed:
                await analyze_timeline_variants(db, project, runtime)
        finally:
            db.close()
        return await generate_timeline_variants(
            payload["project_id"],
            runtime,
            payload.get("options") or {},
            progress_cb=progress_cb,
        )
    if kind in ("generate_asset", "generate_assets"):
        from .media_service import generate_asset_sheet, generate_project_assets

        db = SessionLocal()
        try:
            runtime = get_runtime(db)
        finally:
            db.close()
        if kind == "generate_asset":
            return await generate_asset_sheet(
                payload["asset_id"],
                runtime,
                progress_cb=progress_cb,
                force=bool(payload.get("force", True)),
            )
        return await generate_project_assets(
            payload["project_id"],
            runtime,
            payload.get("options") or {},
            progress_cb=progress_cb,
        )
    if kind == "render_episode":
        from .media_service import render_episode

        db = SessionLocal()
        try:
            runtime = get_runtime(db)
        finally:
            db.close()
        return await render_episode(
            payload["episode_id"],
            runtime,
            payload.get("options") or {},
            progress_cb=progress_cb,
        )
    if kind == "assemble":
        from .media_service import assemble_episode

        return await assemble_episode(payload["episode_id"], None, progress_cb=progress_cb)
    if kind == "generate_course_videos":
        from .course_video import generate_course_videos

        db = SessionLocal()
        try:
            runtime = get_runtime(db)
        finally:
            db.close()
        return await generate_course_videos(
            payload["episode_id"],
            runtime,
            payload.get("options") or {},
            progress_cb=progress_cb,
        )
    if kind == "generate_videos":
        from .media_service import generate_episode_videos

        db = SessionLocal()
        try:
            runtime = get_runtime(db)
        finally:
            db.close()
        return await generate_episode_videos(
            payload["episode_id"],
            runtime,
            payload.get("options") or {},
            progress_cb=progress_cb,
        )
    if kind in ("generate_image", "generate_end_frame", "generate_video", "generate_audio"):
        from . import media_service

        db = SessionLocal()
        try:
            runtime = get_runtime(db)
        finally:
            db.close()
        fn = {
            "generate_image": media_service.generate_shot_image,
            "generate_end_frame": media_service.generate_shot_end_frame,
            "generate_video": media_service.generate_shot_video,
            "generate_audio": media_service.generate_shot_audio,
        }[kind]
        return await fn(payload["shot_id"], runtime, progress_cb=progress_cb)
    raise ValueError(f"未知任务类型: {kind}")


async def _run_job(job_id: str) -> None:
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        if job is None:
            return
        kind = job.type
        payload = dict(job.payload or {})
        # 让执行器知道当前 job id，供小说生成等长任务写断点/续跑。
        payload["_job_id"] = job_id
        job.status = "running"
        job.message = "开始执行"
        job.progress = max(0.01, job.progress or 0.01)
        db.commit()
    finally:
        db.close()

    async def progress_cb(p: float, msg: str) -> None:
        await _set_progress(job_id, p, msg)

    db = SessionLocal()
    try:
        result = await _dispatch(kind, payload, progress_cb)
        # 任务产物落盘后自动同步到 MinIO；失败不影响本地任务结果
        storage_warning = ""
        try:
            from . import storage

            sync_result = await asyncio.to_thread(storage.sync_media_tree)
            if sync_result.get("failed_count"):
                storage_warning = (
                    f"MinIO 部分文件同步失败（{sync_result.get('failed_count')} 个）："
                    + "；".join((sync_result.get("failed") or [])[:3])
                )[:500]
        except Exception as exc:  # noqa: BLE001
            storage_warning = f"MinIO 同步失败：{exc}"[:500]
        job = db.get(Job, job_id)
        if job is not None:
            job.status = "succeeded"
            job.progress = 1.0
            job_result = result or {}
            if storage_warning and isinstance(job_result, dict):
                job_result = {**job_result, "storage_warning": storage_warning}
            job.result = job_result
            job.message = "完成"
            job.error = ""
            db.commit()
    except asyncio.CancelledError:
        # 人为停止/服务关闭时任务会被 cancel；明确落成 cancelled，之后才能「继续执行」。
        try:
            db.rollback()
            job = db.get(Job, job_id)
            if job is not None and job.status in ("queued", "running"):
                job.status = "cancelled"
                job.error = "任务已被人为中断，可点击继续执行"
                job.message = "已人为中断"
                db.commit()
        except Exception:
            db.rollback()
        raise
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        try:
            db.rollback()
            job = db.get(Job, job_id)
            if job is not None:
                job.status = "failed"
                job.error = str(exc)[:1500]
                job.message = f"失败：{exc}"[:500]
                db.commit()
        except Exception:
            db.rollback()
    finally:
        db.close()


def is_resumable(job: Job) -> bool:
    """失败/人为中断，且没有被继续执行过，才显示「继续执行」按钮。"""
    return bool(
        job
        and job.status in RESUMABLE_STATUSES
        and not (job.resumed_by or "")
        and job.type not in NON_RESUMABLE_KINDS
    )


def create_job(
    db,
    *,
    kind: str,
    payload: dict[str, Any] | None = None,
    project_id: str = "",
    novel_id: str = "",
    message: str = "排队中",
    parent_job_id: str = "",
) -> Job:
    job = Job(
        id=new_id("job"),
        type=kind,
        status="queued",
        payload=payload or {},
        project_id=project_id or "",
        novel_id=novel_id or "",
        progress=0.0,
        message=message,
        parent_job_id=parent_job_id or "",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def spawn_job(job_id: str) -> None:
    task = asyncio.create_task(_run_job(job_id))
    _tasks.add(task)
    _task_by_job[job_id] = task

    def _done(t: asyncio.Task) -> None:
        _tasks.discard(t)
        if _task_by_job.get(job_id) is t:
            _task_by_job.pop(job_id, None)

    task.add_done_callback(_done)


async def cancel_job(job_id: str) -> bool:
    """取消当前进程中的后台任务；已结束/不存在的任务返回 False。"""
    task = _task_by_job.get(job_id)
    if task is None or task.done():
        return False
    task.cancel()
    try:
        await task
    except (asyncio.CancelledError, Exception):
        pass
    return True


def recover_stale_jobs() -> int:
    db = SessionLocal()
    try:
        rows = db.execute(select(Job).where(Job.status.in_(["queued", "running"]))).scalars().all()
        for j in rows:
            j.status = "failed"
            j.error = "服务重启，任务被中断；点击「继续执行」可从断点恢复（小说生成会从已写章节继续）"
            j.message = "已中断"
        db.commit()
        return len(rows)
    finally:
        db.close()
