"""幕间 · 开源短剧创作平台 后端 API。"""
from __future__ import annotations

import asyncio
import mimetypes
import re
import shutil
from contextlib import asynccontextmanager
from urllib.parse import quote
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.orm import Session

from . import graph, storage, vector
from .assets_service import link_assets_to_stores, list_assets, serialize_asset, sync_episode_assets
from .bgm import load_library as load_bgm_library, track_audio_path as bgm_track_audio_path, track_by_id as bgm_track_by_id
from .chunker import extract_text_from_file
from .comfy import ComfyClient
from .config import get_settings
from .db import Base, SessionLocal, engine, ensure_schema, get_db
from .drama_tags import classify_event, classify_relation
from .episode_plan import build_episode_plan
from .script_extras import synthesize_script_extra
from .ingest import create_novel
from .jobs import cancel_job, create_job, is_resumable, recover_stale_jobs, spawn_job
from .llm import OllamaClient
from .models import (
    Chapter,
    Chunk,
    Entity,
    Episode,
    Event,
    Fact,
    Job,
    MediaAsset,
    Novel,
    Project,
    Scene,
    Shot,
    StoryAsset,
)
from .runtime import default_runtime, get_runtime, update_runtime
from .utils import new_id

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_dirs()
    last_err: Exception | None = None
    for _ in range(40):
        try:
            Base.metadata.create_all(engine)
            ensure_schema()
            last_err = None
            break
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            await asyncio.sleep(2)
    if last_err is not None:
        raise RuntimeError(f"数据库初始化失败: {last_err}")
    try:
        recover_stale_jobs()
    except Exception:
        pass
    # MinIO 可能比 API 晚几秒启动；创建 bucket 失败不影响 API 启动
    for _ in range(12):
        try:
            await asyncio.to_thread(storage.ensure_bucket)
            break
        except Exception:
            await asyncio.sleep(2)
    yield


app = FastAPI(title="幕间 · 开源短剧创作平台", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
settings.ensure_dirs()


@app.api_route("/media/{path:path}", methods=["GET", "HEAD"])
def serve_media(path: str, request: Request):
    """媒体访问：优先从 MinIO 读取（支持 Range），MinIO 不可用/没有该对象时退回本地 data/media。"""
    rel = path.lstrip("/")
    if not rel or ".." in Path(rel).parts:
        raise HTTPException(status_code=404, detail="文件不存在")
    stat = storage.stat_object(rel)
    if stat is not None:
        size = int(stat.size or 0)
        ctype = stat.content_type or "application/octet-stream"
        offset = 0
        length = 0
        status_code = 200
        extra_headers: dict[str, str] = {}
        range_header = request.headers.get("range")
        if range_header and range_header.startswith("bytes="):
            try:
                spec = range_header.split("=", 1)[1].split(",")[0].strip()
                start_s, end_s = spec.split("-", 1)
                if start_s == "":
                    suffix = int(end_s)
                    start = max(0, size - suffix)
                    end = size - 1
                else:
                    start = int(start_s)
                    end = int(end_s) if end_s else size - 1
                if size <= 0 or start < 0 or start >= size or end < start:
                    raise ValueError("bad range")
                end = min(end, size - 1)
                offset = start
                length = end - start + 1
                status_code = 206
                extra_headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            except Exception:
                return Response(
                    status_code=416,
                    headers={"Content-Range": f"bytes */{size}", "X-Storage": "minio"},
                )
        headers = {
            "Accept-Ranges": "bytes",
            "Content-Length": str(length or size),
            "Content-Type": ctype,
            "X-Storage": "minio",
            **extra_headers,
        }
        try:
            resp = storage.open_object(rel, offset=offset, length=length)
        except Exception:
            resp = None
        if resp is not None:
            if request.method == "HEAD":
                try:
                    resp.close()
                    resp.release_conn()
                except Exception:
                    pass
                return Response(status_code=status_code, headers=headers)
            def _iter_minio():
                try:
                    while True:
                        chunk = resp.read(64 * 1024)
                        if not chunk:
                            break
                        yield chunk
                finally:
                    try:
                        resp.close()
                        resp.release_conn()
                    except Exception:
                        pass

            return StreamingResponse(_iter_minio(), status_code=status_code, headers=headers, media_type=ctype)
    local_root = settings.media_path.resolve()
    local = (local_root / rel).resolve()
    try:
        local.relative_to(local_root)
    except Exception:
        raise HTTPException(status_code=404, detail="文件不存在")
    if local.is_file():
        if request.method == "HEAD":
            return Response(
                status_code=200,
                headers={
                    "Accept-Ranges": "bytes",
                    "Content-Length": str(local.stat().st_size),
                    "Content-Type": mimetypes.guess_type(local.name)[0] or "application/octet-stream",
                    "X-Storage": "local",
                },
            )
        return FileResponse(local, headers={"X-Storage": "local"})
    raise HTTPException(status_code=404, detail="文件不存在")


# ---------------- Pydantic 请求体 ----------------
class NovelTextBody(BaseModel):
    title: str = ""
    author: str = ""
    text: str


class IngestBody(BaseModel):
    quick: bool = False
    chapter_limit: int | None = None
    skip_extract: bool = False


class EpisodeBgmBody(BaseModel):
    track_id: str | None = None
    volume: float | None = None


class NovelGenerateBody(BaseModel):
    source_novel_ids: list[str]
    target_chars: int = 100000
    chapter_count: int | None = None
    title: str = ""
    author: str = ""
    genre: str = ""
    premise: str = ""
    extra_prompt: str = ""
    auto_analyze: bool = False


class ProjectCreate(BaseModel):
    novel_id: str
    title: str = ""
    style: str = ""
    format: str = "竖屏"
    aspect_ratio: str = ""
    episodes_planned: int = 3
    episode_duration: int = 120
    auto_plan: bool = False


class ProjectUpdate(BaseModel):
    title: str | None = None
    subtitle: str | None = None
    logline: str | None = None
    synopsis: str | None = None
    style: str | None = None
    format: str | None = None
    aspect_ratio: str | None = None
    episodes_planned: int | None = None
    episode_duration: int | None = None
    status: str | None = None


class ScriptBody(BaseModel):
    episode_number: int = 1
    extra_prompt: str = ""
    opening_hook: str = ""


class ReactScriptBody(ScriptBody):
    start_from_existing: bool = False
    max_iterations: int = 5
    initial_review: dict[str, Any] | None = None


class RenderBody(BaseModel):
    with_videos: bool = True
    with_tts: bool = False
    with_assets: bool = True
    force: bool = False
    video_limit: int | None = None


class EpisodeVideosBody(BaseModel):
    force: bool = False
    video_limit: int | None = None


class CourseVideosBody(BaseModel):
    force: bool = False


class AssetsGenerateBody(BaseModel):
    force: bool = False
    types: list[str] | None = None
    asset_ids: list[str] | None = None


class TimelineGenerateBody(BaseModel):
    force: bool = False
    asset_ids: list[str] | None = None


class VoiceDesignBody(BaseModel):
    force: bool = False


class CinematicPromptsBody(BaseModel):
    revise: bool = False


class ShotUpdate(BaseModel):
    description: str | None = None
    dialogue: str | None = None
    image_prompt: str | None = None
    video_prompt: str | None = None
    duration: float | None = None
    size: str | None = None
    angle: str | None = None
    movement: str | None = None
    sfx: str | None = None


class SettingsUpdate(BaseModel):
    values: dict[str, Any]


# ---------------- 序列化 ----------------
def entity_dict(e: Entity) -> dict[str, Any]:
    return {
        "id": e.id,
        "novel_id": e.novel_id,
        "type": e.type,
        "name": e.name,
        "aliases": e.aliases or [],
        "description": e.description or "",
        "attributes": e.attributes or {},
        "appearance": e.appearance or {},
        "first_chapter": e.first_chapter,
        "last_chapter": e.last_chapter,
        "importance": e.importance,
    }


def event_dict(e: Event) -> dict[str, Any]:
    return {
        "id": e.id,
        "novel_id": e.novel_id,
        "chapter_index": e.chapter_index,
        "order_index": e.order_index,
        "title": e.title,
        "summary": e.summary,
        "location": e.location,
        "time_label": e.time_label,
        "participants": e.participants or [],
        **classify_event(e.title, e.summary),
    }


def fact_dict(f: Fact) -> dict[str, Any]:
    return {
        "id": f.id,
        "subject_id": f.subject_id,
        "subject": f.subject,
        "predicate": f.predicate,
        "object_id": f.object_id,
        "object": f.object,
        "chapter": f.chapter,
        "confidence": f.confidence,
        "evidence": f.evidence,
        **classify_relation(f.predicate, f.evidence),
    }


def shot_dict(s: Shot) -> dict[str, Any]:
    return {
        "id": s.id,
        "episode_id": s.episode_id,
        "scene_id": s.scene_id,
        "no": s.no,
        "size": s.size,
        "angle": s.angle,
        "movement": s.movement,
        "duration": s.duration,
        "description": s.description,
        "dialogue": s.dialogue,
        "sfx": s.sfx,
        "image_prompt": s.image_prompt,
        "video_prompt": s.video_prompt,
        "status": s.status,
        "image_url": s.image_url,
        "end_image_url": s.end_image_url,
        "video_url": s.video_url,
        "audio_url": s.audio_url,
    }


def scene_dict(db: Session, sc: Scene) -> dict[str, Any]:
    shots = db.execute(select(Shot).where(Shot.scene_id == sc.id).order_by(Shot.no)).scalars().all()
    return {
        "id": sc.id,
        "no": sc.no,
        "title": sc.title,
        "interior": sc.interior,
        "location": sc.location,
        "time_of_day": sc.time_of_day,
        "action": sc.action,
        "dialogue": sc.dialogue or [],
        "notes": sc.notes,
        "shots": [shot_dict(s) for s in shots],
    }


def episode_dict(db: Session, ep: Episode) -> dict[str, Any]:
    scenes = db.execute(select(Scene).where(Scene.episode_id == ep.id).order_by(Scene.no)).scalars().all()
    final = db.execute(
        select(MediaAsset).where(MediaAsset.episode_id == ep.id, MediaAsset.kind == "final").order_by(MediaAsset.created_at.desc())
    ).scalars().first()
    sub = db.execute(
        select(MediaAsset).where(MediaAsset.episode_id == ep.id, MediaAsset.kind == "subtitle").order_by(MediaAsset.created_at.desc())
    ).scalars().first()
    shots = db.execute(select(Shot).where(Shot.episode_id == ep.id).order_by(Shot.no)).scalars().all()
    shot_by_id = {s.id: s for s in shots}
    shots_count = len(shots)
    video_assets = db.execute(
        select(MediaAsset)
        .where(MediaAsset.episode_id == ep.id, MediaAsset.kind == "video")
        .order_by(MediaAsset.created_at.desc())
    ).scalars().all()
    latest_video: dict[str, MediaAsset] = {}
    for va in video_assets:
        if va.shot_id and va.shot_id not in latest_video:
            latest_video[va.shot_id] = va
    node_assets = db.execute(
        select(MediaAsset)
        .where(MediaAsset.episode_id == ep.id, MediaAsset.kind == "video_node")
        .order_by(MediaAsset.created_at.desc())
    ).scalars().all()
    project_row = db.get(Project, ep.project_id)
    course_node_logs: list[dict[str, Any]] = []
    seen_nodes: set[int] = set()
    for na in node_assets:
        meta = na.meta if isinstance(na.meta, dict) else {}
        node_no = int(meta.get("node_no") or 0)
        if not node_no or node_no in seen_nodes:
            continue
        seen_nodes.add(node_no)
        prompt = str(meta.get("prompt") or "")
        ref_labels = meta.get("reference_labels") or []
        course_node_logs.append(
            {
                "node_no": node_no,
                "shot_nos": meta.get("shot_nos") or [],
                "duration": meta.get("duration") or 0,
                "prompt": prompt,
                "provider": meta.get("provider") or "seedance",
                "model": meta.get("model") or "",
                "request": {
                    "provider": meta.get("provider") or "seedance",
                    "model": meta.get("model") or "",
                    "mode": "reference_to_video",
                    "duration": meta.get("duration") or 0,
                    "resolution": meta.get("resolution") or "",
                    "ratio": meta.get("ratio") or (project_row.aspect_ratio if project_row else ""),
                    "generate_audio": bool(meta.get("generate_audio", True)),
                    "reference_count": meta.get("reference_count") or len(ref_labels),
                    "reference_labels": ref_labels,
                    "prompt": prompt,
                },
                "response": {
                    "task_id": meta.get("task_id") or "",
                    "elapsed_sec": meta.get("elapsed_sec") or 0,
                    "resolution": meta.get("resolution") or "",
                    "provider": meta.get("provider") or "seedance",
                    "usage": meta.get("usage") or {},
                },
                "video_url": na.url,
            }
        )
    course_node_logs.sort(key=lambda n: int(n.get("node_no") or 0))
    course_engine: dict[str, Any] = {}
    try:
        rt = get_runtime(db)
        vp = str(rt.get("video_provider") or "runninghub").strip().lower()
        if vp in ("runninghub", "rh", "happywan", "happywan_standard"):
            course_engine = {
                "provider": "runninghub",
                "model": "HappyWan Standard",
                "label": "RunningHub HappyWan Standard",
                "short": "HappyWan Standard",
                "resolution": str(rt.get("runninghub_resolution") or "480p"),
            }
        elif vp in ("seedance", "ark", "seedance25"):
            course_engine = {
                "provider": "seedance",
                "model": "Seedance 2.5 Flash",
                "label": "Seedance 2.5 Flash",
                "short": "Seedance 2.5",
                "resolution": "720p",
            }
        else:
            course_engine = {"provider": vp, "model": "", "label": vp, "short": vp, "resolution": ""}
    except Exception:  # noqa: BLE001
        course_engine = {}
    bgm_track = bgm_track_by_id(getattr(ep, "bgm_track_id", "") or "")
    bgm_track_view = (
        {
            "id": bgm_track.get("id"),
            "title": bgm_track.get("title"),
            "category": bgm_track.get("category"),
            "duration": bgm_track.get("duration"),
            "url": bgm_track.get("url"),
            "source_url": bgm_track.get("source_url"),
        }
        if bgm_track
        else {}
    )
    video_generations: list[dict[str, Any]] = []
    for va in sorted(latest_video.values(), key=lambda a: (shot_by_id.get(a.shot_id).no if shot_by_id.get(a.shot_id) else 0)):
        meta = va.meta if isinstance(va.meta, dict) else {}
        shot = shot_by_id.get(va.shot_id)
        audio_names = meta.get("reference_audio_names") or []
        video_generations.append(
            {
                "shot_id": va.shot_id,
                "shot_no": shot.no if shot else 0,
                "shot_duration": shot.duration if shot else meta.get("shot_seconds"),
                "video_url": va.url,
                "provider": meta.get("provider") or meta.get("video_provider") or "",
                "model": meta.get("model") or "",
                "endpoint": meta.get("endpoint") or "",
                "task_id": meta.get("task_id") or "",
                "status": meta.get("status") or "",
                "resolution": meta.get("resolution") or "",
                "duration": meta.get("duration") or "",
                "reference_image_count": meta.get("reference_image_count") or meta.get("keyframe_count") or 0,
                "reference_image_role": meta.get("reference_image_role") or "",
                "reference_audio_names": audio_names if isinstance(audio_names, list) else [],
                "prompt": meta.get("prompt") or (shot.video_prompt if shot else "") or "",
                "request": meta.get("request") or {},
                "response": meta.get("response") or {},
                "log_source": meta.get("log_source") or ("provider_capture" if meta.get("request") else "generation_meta"),
            }
        )
    return {
        "id": ep.id,
        "number": ep.number,
        "title": ep.title,
        "summary": ep.summary,
        "hook": ep.hook,
        "cliffhanger": ep.cliffhanger,
        "status": ep.status,
        "duration_sec": ep.duration_sec,
        "cinematic_prompts": ep.cinematic_prompts or [],
        "cinematic_review": ep.cinematic_review or None,
        "scenes": [scene_dict(db, sc) for sc in scenes],
        "shots_count": shots_count,
        "final_url": final.url if final else "",
        "subtitle_url": sub.url if sub else "",
        "final_meta": final.meta if final else {},
        "video_generations": video_generations,
        "storyboard_grids": ep.storyboard_grids or {},
        "course_nodes": ep.course_nodes or [],
        "course_node_logs": course_node_logs,
        "course_engine": course_engine,
        "bgm_track_id": getattr(ep, "bgm_track_id", "") or "",
        "bgm_volume": float(getattr(ep, "bgm_volume", 0.18) if getattr(ep, "bgm_volume", None) is not None else 0.18),
        "bgm_track": bgm_track_view,
    }


def project_dict(db: Session, p: Project) -> dict[str, Any]:
    novel = db.get(Novel, p.novel_id)
    episodes = db.execute(select(Episode).where(Episode.project_id == p.id).order_by(Episode.number)).scalars().all()
    return {
        "id": p.id,
        "novel_id": p.novel_id,
        "novel_title": novel.title if novel else "",
        "title": p.title,
        "subtitle": p.subtitle,
        "logline": p.logline,
        "synopsis": p.synopsis,
        "style": p.style,
        "format": p.format,
        "aspect_ratio": p.aspect_ratio,
        "status": p.status,
        "episodes_planned": p.episodes_planned,
        "episode_duration": p.episode_duration,
        "episode_plan": p.episode_plan or [],
        "cover": p.cover,
        "created_at": p.created_at.isoformat() if p.created_at else "",
        "updated_at": p.updated_at.isoformat() if p.updated_at else "",
        "episodes": [episode_dict(db, ep) for ep in episodes],
    }


def novel_brief(db: Session, n: Novel) -> dict[str, Any]:
    ent_count = db.query(Entity).filter(Entity.novel_id == n.id).count()
    ev_count = db.query(Event).filter(Event.novel_id == n.id).count()
    chunk_count = db.query(Chunk).filter(Chunk.novel_id == n.id).count()
    return {
        "id": n.id,
        "title": n.title,
        "author": n.author,
        "synopsis": n.synopsis,
        "char_count": n.char_count,
        "chapter_count": n.chapter_count,
        "status": n.status,
        "progress": n.progress,
        "error": n.error,
        "source_filename": n.source_filename,
        "is_generated": bool(n.source_novel_ids),
        "source_novel_ids": n.source_novel_ids or [],
        "generation_meta": {
            k: (n.generation_meta or {}).get(k)
            for k in (
                "generator",
                "target_chars",
                "planned_chapters",
                "actual_chars",
                "source_titles",
                "originality",
                "auto_analyze",
                "banned_names_count",
            )
            if k in (n.generation_meta or {})
        },
        "created_at": n.created_at.isoformat() if n.created_at else "",
        "updated_at": n.updated_at.isoformat() if n.updated_at else "",
        "entity_count": ent_count,
        "event_count": ev_count,
        "chunk_count": chunk_count,
    }


def job_dict(j: Job) -> dict[str, Any]:
    return {
        "id": j.id,
        "type": j.type,
        "status": j.status,
        "progress": j.progress,
        "message": j.message,
        "payload": j.payload or {},
        "result": j.result or {},
        "error": j.error or "",
        "project_id": j.project_id or "",
        "novel_id": j.novel_id or "",
        "parent_job_id": getattr(j, "parent_job_id", "") or "",
        "resumed_by": getattr(j, "resumed_by", "") or "",
        "resumable": is_resumable(j),
        "created_at": j.created_at.isoformat() if j.created_at else "",
        "updated_at": j.updated_at.isoformat() if j.updated_at else "",
    }


# ---------------- 健康检查 & 仪表盘 ----------------
@app.get("/api/skills")
async def skills(db: Session = Depends(get_db)):
    """平台内化的创作技能库：方法论摘要、阶段配置与检查项。"""
    from .story_skills import as_bool, skill_library

    rt = get_runtime(db)
    data = skill_library()
    data["enabled"] = as_bool(rt.get("story_skills_enabled"), True)
    return data


@app.get("/api/isolation/audit")
async def isolation_audit():
    """检查小说/剧本在向量库、图库和关系库中的跨库引用。"""
    from .isolation_audit import audit

    return audit()


@app.get("/api/health")
async def health(db: Session = Depends(get_db)):
    rt = get_runtime(db)
    services: dict[str, Any] = {}
    try:
        db.execute(text("SELECT 1"))
        services["postgres"] = {"ok": True}
    except Exception as exc:  # noqa: BLE001
        services["postgres"] = {"ok": False, "error": str(exc)}
    services["neo4j"] = graph.check_health()
    services["qdrant"] = vector.check_health()
    services["minio"] = storage.check_health()

    llm = OllamaClient(rt["llm_base_url"], rt["llm_model"], rt["embedding_model"], int(rt.get("embedding_dim") or 1024))
    ollama_ok = await llm.available()
    services["ollama"] = {
        "ok": ollama_ok,
        "url": rt["llm_base_url"],
        "models": await llm.models() if ollama_ok else [],
    }
    comfy = ComfyClient(rt.get("comfyui_url") or settings.comfyui_url)
    services["comfyui"] = {"ok": await comfy.available(), "url": rt.get("comfyui_url")}
    await comfy.close()
    from .llm import make_script_llm

    script_llm = make_script_llm(rt)
    script_provider = str(rt.get("script_llm_provider") or "mobook").lower()
    if script_provider in ("ark", "mobook"):
        script_model = rt.get("script_llm_model") or (
            "deepseek-v4-flash" if script_provider == "mobook" else "deepseek-v4-pro-ga-260813"
        )
    else:
        script_model = rt.get("llm_model")
    services["script_llm"] = {
        "ok": await script_llm.available(),
        "provider": rt.get("script_llm_provider") or "mobook",
        "model": script_model,
        "fallback": rt.get("llm_model"),
    }
    from .runninghub import available as runninghub_available

    services["runninghub"] = {
        "ok": runninghub_available(),
        "model": "HappyWan Standard",
        "resolution": rt.get("runninghub_resolution") or "480p",
        **({"error": "未配置 RUNNINGHUB_API_KEY"} if not runninghub_available() else {}),
    }
    from .ark import ark_api_key, seedream_model

    image_provider = str(rt.get("image_provider") or "ark").strip().lower()
    if image_provider in ("midjourney", "mj"):
        from .midjourney import available as midjourney_available, midjourney_model

        services["midjourney"] = {
            "ok": midjourney_available(),
            "model": midjourney_model(rt),
            "provider": "midjourney",
            **({"error": "未配置 DEEPWHITE_API_KEY"} if not midjourney_available() else {}),
        }
    else:
        services["seedream"] = {
            "ok": bool(ark_api_key()),
            "model": seedream_model(rt),
            "provider": image_provider,
            **({"error": "未配置 ARK_API_KEY"} if not ark_api_key() else {}),
        }
    from .seedance import seedance_model as seedance_model_id

    services["seedance"] = {
        "ok": bool(ark_api_key()),
        "model": seedance_model_id(rt),
        "resolution": rt.get("seedance_resolution") or "720p",
        "provider": rt.get("video_provider") or "seedance",
        **({"error": "未配置 ARK_API_KEY"} if not ark_api_key() else {}),
    }
    from .jimeng import available as jimeng_available, req_key as jimeng_req_key

    services["jimeng"] = {
        "ok": jimeng_available(),
        "req_key": jimeng_req_key(rt),
        "provider": rt.get("video_provider") or "jimeng",
        **({"error": "未配置 VOLC_ACCESS_KEY / VOLC_SECRET_KEY"} if not jimeng_available() else {}),
    }
    tts_provider = str(rt.get("tts_provider") or "").strip().lower()
    tts_url = (rt.get("tts_base_url") or settings.tts_base_url).rstrip("/")
    if tts_provider in ("runninghub", "qwen_design") or (not tts_provider and runninghub_available()):
        services["tts"] = {
            "ok": bool(runninghub_available()),
            "provider": tts_provider or "runninghub",
            "model": (
                "qwen3-tts-voice-design"
                if tts_provider == "qwen_design"
                else (rt.get("runninghub_tts_model") or "qwen-audio-3.1-tts-flash")
            ),
            **({"error": "未配置 RUNNINGHUB_API_KEY"} if not runninghub_available() else {}),
        }
    else:
        try:
            import httpx

            async with httpx.AsyncClient(timeout=4.0) as c:
                r = await c.get(f"{tts_url}/health")
                services["tts"] = {"ok": r.status_code == 200, "url": tts_url, "provider": "local"}
        except Exception as exc:  # noqa: BLE001
            services["tts"] = {"ok": False, "url": tts_url, "provider": "local", "error": str(exc)}
    services["ffmpeg"] = {"ok": bool(shutil.which(settings.ffmpeg_bin)), "bin": settings.ffmpeg_bin}
    return {"services": services, "runtime": rt}


@app.post("/api/storage/sync")
def sync_storage(force: bool = False):
    """手动把所有本地媒体文件同步到 MinIO（force=true 时忽略已上传清单全部重传）。"""
    try:
        return storage.sync_media_tree(force=force)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"MinIO 同步失败：{exc}") from exc


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):
    novels = db.execute(select(Novel).order_by(Novel.created_at.desc())).scalars().all()
    projects = db.execute(select(Project).order_by(Project.created_at.desc())).scalars().all()
    jobs = db.execute(select(Job).order_by(Job.created_at.desc()).limit(8)).scalars().all()
    type_rows = db.execute(select(Entity.type, func.count()).group_by(Entity.type)).all()
    shots = db.query(Shot).all()
    return {
        "stats": {
            "novels": len(novels),
            "entities": db.query(Entity).count(),
            "events": db.query(Event).count(),
            "projects": len(projects),
            "episodes": db.query(Episode).count(),
            "shots": len(shots),
            "images": sum(1 for s in shots if s.image_url),
            "videos": sum(1 for s in shots if s.video_url),
            "running_jobs": db.query(Job).filter(Job.status.in_(["queued", "running"])).count(),
        },
        "entity_types": {t: c for t, c in type_rows},
        "recent_novels": [novel_brief(db, n) for n in novels[:5]],
        "recent_projects": [project_dict(db, p) for p in projects[:5]],
        "recent_jobs": [job_dict(j) for j in jobs],
    }


# ---------------- 小说 ----------------
@app.get("/api/bgm")
def list_bgm():
    """短剧背景音乐库（本地文件索引；来源见 source.note）。"""
    return load_bgm_library()


@app.get("/api/bgm/{track_id}/audio")
def get_bgm_audio(track_id: str):
    """试听/下载单首 BGM。"""
    track = bgm_track_by_id(track_id)
    path = bgm_track_audio_path(track_id)
    if track is None or path is None:
        raise HTTPException(status_code=404, detail="背景音乐不存在")
    return FileResponse(path, media_type="audio/mpeg", filename=f"{track.get('title') or track_id}.mp3")


@app.post("/api/projects/{project_id}/episodes/{number}/bgm")
def set_episode_bgm(project_id: str, number: int, body: EpisodeBgmBody, db: Session = Depends(get_db)):
    """为某一集选择/清除背景音乐，并保存混音音量（0–1）。"""
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    ep = db.execute(
        select(Episode).where(Episode.project_id == project_id, Episode.number == number)
    ).scalars().first()
    if ep is None:
        raise HTTPException(status_code=404, detail="该集还没有剧本，请先生成剧本")
    track_id = (body.track_id or "").strip()
    if track_id and bgm_track_by_id(track_id) is None:
        raise HTTPException(status_code=400, detail="所选背景音乐不存在")
    if not track_id and body.track_id is not None:
        ep.bgm_track_id = ""
    elif track_id:
        ep.bgm_track_id = track_id
    if body.volume is not None:
        ep.bgm_volume = max(0.0, min(1.0, float(body.volume)))
    db.commit()
    return {
        "ok": True,
        "bgm_track_id": ep.bgm_track_id or "",
        "bgm_volume": float(ep.bgm_volume if ep.bgm_volume is not None else 0.18),
    }


@app.get("/api/novels")
def list_novels(db: Session = Depends(get_db)):
    novels = db.execute(select(Novel).order_by(Novel.created_at.desc())).scalars().all()
    return [novel_brief(db, n) for n in novels]


@app.post("/api/novels/generate")
async def start_novel_generation(body: NovelGenerateBody, db: Session = Depends(get_db)):
    """从一本或多本已有小说生成原创融合长篇（默认 10 万字，目标字数不设上限）。"""
    from .novel_generator import DEFAULT_TARGET_CHARS, MAX_SOURCE_NOVELS

    sources: list[str] = []
    for sid in body.source_novel_ids:
        if sid and sid not in sources:
            sources.append(sid)
    if not sources:
        raise HTTPException(status_code=400, detail="请至少选择一本来源小说")
    if len(sources) > MAX_SOURCE_NOVELS:
        raise HTTPException(status_code=400, detail=f"最多同时参考 {MAX_SOURCE_NOVELS} 本来源小说")
    for sid in sources:
        if db.get(Novel, sid) is None:
            raise HTTPException(status_code=400, detail=f"来源小说不存在：{sid}")
    if body.target_chars < 1:
        raise HTTPException(status_code=400, detail="目标字数必须大于 0")
    active = db.execute(
        select(Job).where(Job.type == "generate_novel", Job.status.in_(["queued", "running"]))
    ).scalars().first()
    if active is not None:
        raise HTTPException(status_code=409, detail="已有原创小说生成任务正在运行，请等待完成或到任务队列查看")
    payload = {
        "source_novel_ids": sources,
        "target_chars": int(body.target_chars or DEFAULT_TARGET_CHARS),
        "chapter_count": body.chapter_count,
        "title": body.title.strip(),
        "author": body.author.strip(),
        "genre": body.genre.strip(),
        "premise": body.premise.strip(),
        "extra_prompt": body.extra_prompt.strip(),
        "auto_analyze": bool(body.auto_analyze),
    }
    job = create_job(
        db,
        kind="generate_novel",
        payload=payload,
        message="等待生成原创小说",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.get("/api/novel-skills")
async def novel_skills():
    from .novel_skills import novel_skill_library

    return novel_skill_library()


@app.post("/api/novels/text")
async def create_novel_text(body: NovelTextBody, db: Session = Depends(get_db)):
    try:
        novel = create_novel(db, title=body.title, author=body.author, text=body.text, filename="")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    job = create_job(
        db,
        kind="ingest",
        novel_id=novel.id,
        payload={"novel_id": novel.id, "options": {}},
        message="等待处理",
    )
    spawn_job(job.id)
    return {"novel": novel_brief(db, novel), "job": job_dict(job)}


@app.post("/api/novels/upload")
async def upload_novel(
    file: UploadFile = File(...),
    title: str = Form(""),
    author: str = Form(""),
    quick: bool = Form(False),
    db: Session = Depends(get_db),
):
    data = await file.read()
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"文件超过 {settings.max_upload_mb}MB 限制")
    filename = file.filename or "novel.txt"
    if not filename.lower().endswith((".txt", ".md", ".pdf")):
        raise HTTPException(status_code=400, detail="目前支持 txt / md / pdf")
    try:
        text = extract_text_from_file(filename, data)
        if not text.strip():
            raise ValueError("未能从文件中提取到文本")
        novel = create_novel(db, title=title, author=author, text=text, filename=filename)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=400, detail=f"解析失败：{exc}")
    job = create_job(
        db,
        kind="ingest",
        novel_id=novel.id,
        payload={"novel_id": novel.id, "options": {"quick": quick}},
        message="等待处理",
    )
    spawn_job(job.id)
    return {"novel": novel_brief(db, novel), "job": job_dict(job)}


@app.post("/api/novels/upload-batch")
async def upload_novels_batch(
    files: list[UploadFile] = File(...),
    author: str = Form(""),
    quick: bool = Form(False),
    db: Session = Depends(get_db),
):
    """批次上传多个 txt/md/pdf；每本小说独立建库并各自进入后台处理。"""
    if not files:
        raise HTTPException(status_code=400, detail="请选择至少一个文件")
    if len(files) > 50:
        raise HTTPException(status_code=400, detail="单次最多批量导入 50 个文件")
    imported: list[dict[str, Any]] = []
    failed: list[dict[str, str]] = []
    for upload in files:
        raw_name = upload.filename or "novel.txt"
        filename = Path(raw_name).name
        try:
            data = await upload.read()
            if len(data) > settings.max_upload_mb * 1024 * 1024:
                raise ValueError(f"文件超过 {settings.max_upload_mb}MB 限制")
            if not filename.lower().endswith((".txt", ".md", ".pdf")):
                raise ValueError("目前支持 txt / md / pdf")
            text = extract_text_from_file(filename, data)
            if not text.strip():
                raise ValueError("未能从文件中提取到文本")
            title = Path(filename).stem.strip() or filename
            novel = create_novel(db, title=title, author=author, text=text, filename=filename)
            job = create_job(
                db,
                kind="ingest",
                novel_id=novel.id,
                payload={"novel_id": novel.id, "options": {"quick": quick}},
                message="等待处理",
            )
            spawn_job(job.id)
            imported.append(
                {
                    "filename": filename,
                    "novel": novel_brief(db, novel),
                    "job": job_dict(job),
                }
            )
        except HTTPException:
            db.rollback()
            raise
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            failed.append({"filename": filename, "error": str(exc)})
    return {"imported": imported, "failed": failed, "total": len(files)}


@app.get("/api/novels/{novel_id}/download")
def download_novel(novel_id: str, db: Session = Depends(get_db)):
    """把小说导出为可下载的 TXT（标题、作者、简介、全部章节正文）。"""
    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    chapters = db.execute(select(Chapter).where(Chapter.novel_id == novel_id).order_by(Chapter.index)).scalars().all()
    parts: list[str] = []
    title = (novel.title or "未命名小说").strip()
    parts.append(f"《{title}》")
    if novel.author:
        parts.append(f"作者：{novel.author}")
    if novel.synopsis:
        parts.append(f"\n简介：\n{novel.synopsis.strip()}")
    parts.append(f"\n\n共 {len(chapters)} 章 · {novel.char_count or 0} 字\n")
    for ch in chapters:
        ch_title = (ch.title or "").strip()
        if ch_title and not re.match(r"^第\s*\d+\s*章", ch_title):
            ch_title = f"第{ch.index}章 {ch_title}"
        if not ch_title:
            ch_title = f"第{ch.index}章"
        parts.append(f"\n\n\n{ch_title}\n\n{(ch.content or '').strip()}")
    content = "\ufeff" + "\n".join(parts).rstrip() + "\n"
    safe_name = re.sub(r'[\\/:*?"<>|\r\n]+', "_", f"{title}.txt").strip(" ._") or "novel.txt"
    ascii_name = "novel.txt"
    headers = {
        "Content-Disposition": f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(safe_name)}",
        "Cache-Control": "no-store",
    }
    return Response(content=content.encode("utf-8"), media_type="text/plain; charset=utf-8", headers=headers)


@app.get("/api/novels/{novel_id}")
def get_novel(novel_id: str, db: Session = Depends(get_db)):
    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    chapters = db.execute(select(Chapter).where(Chapter.novel_id == novel_id).order_by(Chapter.index)).scalars().all()
    info = novel_brief(db, novel)
    info["chapters"] = [
        {"id": c.id, "index": c.index, "title": c.title, "char_count": c.char_count} for c in chapters
    ]
    return info


@app.get("/api/novels/{novel_id}/chapters/{index}")
def get_chapter(novel_id: str, index: int, db: Session = Depends(get_db)):
    ch = db.execute(select(Chapter).where(Chapter.novel_id == novel_id, Chapter.index == index)).scalars().first()
    if ch is None:
        raise HTTPException(status_code=404, detail="章节不存在")
    return {"id": ch.id, "index": ch.index, "title": ch.title, "content": ch.content, "char_count": ch.char_count}


@app.delete("/api/novels/{novel_id}")
async def delete_novel(novel_id: str, db: Session = Depends(get_db)):
    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    raw_path = Path(novel.raw_text_path) if novel.raw_text_path else None
    project_ids = db.execute(select(Project.id).where(Project.novel_id == novel_id)).scalars().all()
    # 删除前先取消关联的后台任务（处理中的小说也能删除），避免任务在删除后
    # 继续写入实体/向量，留下孤立 collection 或 FK 报错。
    conds = [Job.novel_id == novel_id]
    if project_ids:
        conds.append(Job.project_id.in_(project_ids))
    active_job_ids = [
        j.id
        for j in db.execute(
            select(Job).where(Job.status.in_(["queued", "running"]), or_(*conds))
        ).scalars().all()
    ]
    db.commit()
    for jid in active_job_ids:
        await cancel_job(jid)
    for jid in active_job_ids:
        j = db.get(Job, jid)
        if j is not None and j.status in ("queued", "running"):
            j.status = "failed"
            j.error = "小说已删除，任务已取消"
            j.message = "已取消（小说已删除）"
    vector.delete_novel(novel_id)
    graph.delete_novel(novel_id)
    if project_ids:
        db.execute(delete(Shot).where(Shot.project_id.in_(project_ids)))
        db.execute(delete(Scene).where(Scene.project_id.in_(project_ids)))
        db.execute(delete(Episode).where(Episode.project_id.in_(project_ids)))
        db.execute(delete(MediaAsset).where(MediaAsset.project_id.in_(project_ids)))
        db.execute(delete(Project).where(Project.id.in_(project_ids)))
    db.delete(novel)
    db.commit()
    if raw_path and raw_path.exists():
        try:
            raw_path.unlink()
        except Exception:
            pass
    return {"ok": True}


@app.post("/api/novels/{novel_id}/ingest")
async def start_ingest(novel_id: str, body: IngestBody | None = None, db: Session = Depends(get_db)):
    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    body = body or IngestBody()
    job = create_job(
        db,
        kind="ingest",
        novel_id=novel_id,
        payload={
            "novel_id": novel_id,
            "options": {
                "quick": body.quick,
                "chapter_limit": body.chapter_limit,
                "skip_extract": body.skip_extract,
            },
        },
        message="等待处理",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/novels/{novel_id}/appearance/backfill")
async def start_appearance_backfill(novel_id: str, db: Session = Depends(get_db)):
    """只重读小说原文抽取人物外貌字段，不重建实体/关系/剧本。"""
    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    job = create_job(
        db,
        kind="appearance_backfill",
        novel_id=novel_id,
        payload={"novel_id": novel_id},
        message="等待从小说提取人物样貌",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.get("/api/novels/{novel_id}/world")
def get_world(novel_id: str, db: Session = Depends(get_db)):
    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    entities = db.execute(
        select(Entity).where(Entity.novel_id == novel_id).order_by(Entity.type, Entity.importance.desc(), Entity.first_chapter)
    ).scalars().all()
    events = db.execute(
        select(Event).where(Event.novel_id == novel_id).order_by(Event.chapter_index, Event.order_index)
    ).scalars().all()
    facts = db.execute(select(Fact).where(Fact.novel_id == novel_id)).scalars().all()
    grouped: dict[str, list[dict[str, Any]]] = {}
    for e in entities:
        grouped.setdefault(e.type, []).append(entity_dict(e))
    return {
        "novel": novel_brief(db, novel),
        "entities": [entity_dict(e) for e in entities],
        "grouped": grouped,
        "events": [event_dict(ev) for ev in events],
        "facts": [fact_dict(f) for f in facts],
    }


@app.post("/api/novels/{novel_id}/pronouns/clean")
async def clean_pronouns(novel_id: str, db: Session = Depends(get_db)):
    """把历史抽取中误建的“他/她/他们”等指代实体回填为真实角色并清理素材卡。"""
    from .pronouns import clean_pronoun_entities

    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    runtime = get_runtime(db)
    return await clean_pronoun_entities(db, novel_id, runtime)


@app.get("/api/novels/{novel_id}/auto-plan")
def get_auto_plan(novel_id: str, db: Session = Depends(get_db)):
    """按知识图谱高冲突节点自动切分 40–60 秒单集，供新建项目预览。"""
    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    try:
        return build_episode_plan(db, novel_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/novels/{novel_id}/graph")
def get_novel_graph(novel_id: str, limit: int = 250, db: Session = Depends(get_db)):
    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    try:
        return graph.get_graph(novel_id, limit=limit)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=503, detail=f"Neo4j 不可用：{exc}")


@app.get("/api/novels/{novel_id}/entities/{entity_id}")
def get_entity(novel_id: str, entity_id: str, db: Session = Depends(get_db)):
    try:
        detail = graph.get_entity_detail(novel_id, entity_id)
        if detail:
            return detail
    except Exception:
        pass
    e = db.get(Entity, entity_id)
    if e is None or e.novel_id != novel_id:
        raise HTTPException(status_code=404, detail="实体不存在")
    facts = db.execute(select(Fact).where(Fact.novel_id == novel_id)).scalars().all()
    conns = []
    for f in facts:
        if f.subject_id == entity_id:
            conns.append(
                {
                    "node_id": f.object_id,
                    "name": f.object,
                    "relation": f.predicate,
                    "description": f.evidence,
                    **classify_relation(f.predicate, f.evidence),
                }
            )
        elif f.object_id == entity_id:
            conns.append(
                {
                    "node_id": f.subject_id,
                    "name": f.subject,
                    "relation": f.predicate,
                    "description": f.evidence,
                    **classify_relation(f.predicate, f.evidence),
                }
            )
    return {"entity": entity_dict(e), "connections": conns}


@app.get("/api/novels/{novel_id}/search")
async def search_novel(novel_id: str, q: str, limit: int = 6, db: Session = Depends(get_db)):
    novel = db.get(Novel, novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    rt = get_runtime(db)
    llm = OllamaClient(rt["llm_base_url"], rt["llm_model"], rt["embedding_model"], int(rt.get("embedding_dim") or 1024))
    warning = ""
    results: list[dict[str, Any]] = []
    try:
        vecs = await llm.embed([q[:1000]])
        results = vector.search_chunks(novel_id, vecs[0], limit=max(1, min(limit, 20)))
    except Exception as exc:  # noqa: BLE001
        warning = f"向量检索失败：{exc}"
    return {"query": q, "results": results, "warning": warning}


# ---------------- 项目 / 剧本 ----------------
@app.get("/api/projects")
def list_projects(db: Session = Depends(get_db)):
    projects = db.execute(select(Project).order_by(Project.created_at.desc())).scalars().all()
    out = []
    for p in projects:
        d = project_dict(db, p)
        d["episodes"] = []  # 列表精简
        out.append(d)
    return out


@app.post("/api/projects")
def create_project(body: ProjectCreate, db: Session = Depends(get_db)):
    novel = db.get(Novel, body.novel_id)
    if novel is None:
        raise HTTPException(status_code=404, detail="小说不存在")
    rt = get_runtime(db)
    fmt = body.format if body.format in ("竖屏", "横屏") else "竖屏"
    aspect = body.aspect_ratio or ("9:16" if fmt == "竖屏" else "16:9")
    planned = max(1, min(200, int(body.episodes_planned or 3)))
    duration = max(15, min(300, int(body.episode_duration or 120)))
    plan_episodes: list[dict[str, Any]] = []
    if body.auto_plan:
        try:
            plan = build_episode_plan(db, novel.id)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if not plan.get("episodes"):
            raise HTTPException(status_code=400, detail="知识图谱没有足够的高冲突事件，无法自动分集")
        plan_episodes = plan["episodes"]
        planned = len(plan_episodes)
        duration = int(round(float(plan["meta"].get("average_duration_sec") or 50)))
    p = Project(
        id=new_id("prj"),
        novel_id=novel.id,
        title=(body.title or novel.title)[:120],
        synopsis=novel.synopsis,
        style=body.style or rt.get("default_style") or "电影感写实短剧",
        format=fmt,
        aspect_ratio=aspect,
        episodes_planned=planned,
        episode_duration=duration,
        episode_plan=plan_episodes,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return project_dict(db, p)


@app.get("/api/projects/{project_id}")
def get_project(project_id: str, db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    return project_dict(db, p)


@app.patch("/api/projects/{project_id}")
def patch_project(project_id: str, body: ProjectUpdate, db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    data = body.model_dump(exclude_none=True)
    for k, v in data.items():
        if k in ("format",) and v not in ("竖屏", "横屏"):
            continue
        if k in ("episodes_planned", "episode_duration"):
            v = max(1, int(v)) if k == "episodes_planned" else max(15, int(v))
        setattr(p, k, v)
    if "episodes_planned" in data or "episode_duration" in data:
        p.episode_plan = []
    if "format" in data and not data.get("aspect_ratio"):
        p.aspect_ratio = "9:16" if p.format == "竖屏" else "16:9"
    db.commit()
    return project_dict(db, p)


@app.delete("/api/projects/{project_id}")
def delete_project(project_id: str, db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    db.execute(delete(Shot).where(Shot.project_id == project_id))
    db.execute(delete(Scene).where(Scene.project_id == project_id))
    db.execute(delete(Episode).where(Episode.project_id == project_id))
    db.execute(delete(MediaAsset).where(MediaAsset.project_id == project_id))
    db.delete(p)
    db.commit()
    media_dir = settings.media_path / project_id
    if media_dir.exists():
        shutil.rmtree(media_dir, ignore_errors=True)
    storage.delete_prefix(project_id)
    return {"ok": True}


@app.get("/api/projects/{project_id}/script-extra")
async def get_script_extra(
    project_id: str,
    episode_number: int = 1,
    opening_hook: str = "",
    db: Session = Depends(get_db),
):
    """按创作技能 + 本集自动分集计划 + 前情 + 开场钩子，自动综合“额外要求”。"""
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    number = max(1, int(episode_number or 1))
    runtime = get_runtime(db)
    return await synthesize_script_extra(db, p, number, runtime, opening_hook=opening_hook if number == 1 else "")


@app.post("/api/projects/{project_id}/script")
async def start_script(project_id: str, body: ScriptBody, db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    number = max(1, int(body.episode_number or 1))
    job = create_job(
        db,
        kind="script",
        project_id=project_id,
        payload={
            "project_id": project_id,
            "episode_number": number,
            "extra_prompt": body.extra_prompt,
            "opening_hook": body.opening_hook,
        },
        message=f"等待生成第{number}集剧本",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/projects/{project_id}/script-react")
async def start_script_react(project_id: str, body: ReactScriptBody, db: Session = Depends(get_db)):
    """ReAct 剧本生成/调优：生成→技能审查→按问题修订，最多5轮。"""
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    number = max(1, int(body.episode_number or 1))
    if body.start_from_existing:
        ep = db.execute(
            select(Episode).where(Episode.project_id == project_id, Episode.number == number)
        ).scalars().first()
        if ep is None:
            raise HTTPException(status_code=400, detail="该集还没有剧本，不能从现有剧本开始 ReAct 调优")
    job = create_job(
        db,
        kind="script_react",
        project_id=project_id,
        payload={
            "project_id": project_id,
            "episode_number": number,
            "extra_prompt": body.extra_prompt,
            "opening_hook": body.opening_hook,
            "start_from_existing": bool(body.start_from_existing),
            "max_iterations": max(1, min(5, int(body.max_iterations or 5))),
            "initial_review": body.initial_review,
        },
        message=f"等待 ReAct 第{number}集剧本生成/调优",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/projects/{project_id}/episodes/{number}/review")
async def review_script(project_id: str, number: int, db: Session = Depends(get_db)):
    """用《故事》技能清单审查当前剧本；只返回诊断，不修改剧本。"""
    from .script_gen import review_episode_script

    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    ep = db.execute(select(Episode).where(Episode.project_id == project_id, Episode.number == number)).scalars().first()
    if ep is None:
        raise HTTPException(status_code=404, detail="该集还没有剧本，请先生成剧本")
    runtime = get_runtime(db)
    try:
        return await review_episode_script(db, p, ep, runtime)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"技能审查失败：{exc}") from exc


@app.post("/api/projects/{project_id}/episodes/{number}/cinematic-prompts")
async def start_cinematic_prompts(
    project_id: str,
    number: int,
    body: CinematicPromptsBody | None = None,
    db: Session = Depends(get_db),
):
    """生成多图参考视频导演级提示词；revise=true 时按已保存的导演审查意见修订文本。"""
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    ep = db.execute(
        select(Episode).where(Episode.project_id == project_id, Episode.number == number)
    ).scalars().first()
    if ep is None:
        raise HTTPException(status_code=404, detail="该集还没有剧本，请先生成剧本")
    review_feedback = ""
    if body and body.revise:
        if not ep.cinematic_review:
            raise HTTPException(status_code=400, detail="请先审查导演提示词，再按审查意见修订")
        from .cinematic_prompts import cinematic_review_feedback

        review_feedback = cinematic_review_feedback(ep.cinematic_review)
    active = db.execute(
        select(Job).where(
            Job.project_id == project_id,
            Job.type == "cinematic_prompts",
            Job.status.in_(["queued", "running"]),
        )
    ).scalars().first()
    if active is not None:
        raise HTTPException(status_code=409, detail="该项目的导演提示词正在生成中")
    job = create_job(
        db,
        kind="cinematic_prompts",
        project_id=project_id,
        payload={
            "project_id": project_id,
            "episode_number": number,
            "review_feedback": review_feedback,
        },
        message="等待按审查意见修订导演提示词" if review_feedback else "等待生成导演提示词",
    )
    spawn_job(job.id)
    return job_dict(job)


class StoryboardGridBody(BaseModel):
    panels: int = 9
    style: str = "cinematic"


@app.post("/api/projects/{project_id}/episodes/{number}/storyboard-grid")
async def storyboard_grid(project_id: str, number: int, body: StoryboardGridBody | None = None, db: Session = Depends(get_db)):
    """按本集剧本拆 9/25 个视觉节拍，生成给 Nano Banana 的分镜表英文提示词。"""
    from .storyboard_grid import generate_storyboard_grid_prompt

    body = body or StoryboardGridBody()
    if int(body.panels) not in (9, 25):
        raise HTTPException(status_code=400, detail="panels 只支持 9 或 25")
    return await generate_storyboard_grid_prompt(project_id, number, int(body.panels), body.style)


@app.post("/api/projects/{project_id}/episodes/{number}/cinematic-review")
async def review_cinematic(project_id: str, number: int, db: Session = Depends(get_db)):
    """用视频/镜头技能审查导演提示词（生成视频前），只诊断不改写。"""
    from .cinematic_prompts import review_cinematic_prompts

    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    ep = db.execute(
        select(Episode).where(Episode.project_id == project_id, Episode.number == number)
    ).scalars().first()
    if ep is None or not ep.cinematic_prompts:
        raise HTTPException(status_code=400, detail="该集还没有导演提示词，请先生成")
    runtime = get_runtime(db)
    return await review_cinematic_prompts(db, p, ep, runtime)


@app.post("/api/projects/{project_id}/episodes/{number}/render")
async def start_render(project_id: str, number: int, body: RenderBody | None = None, db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    ep = db.execute(select(Episode).where(Episode.project_id == project_id, Episode.number == number)).scalars().first()
    if ep is None:
        raise HTTPException(status_code=404, detail="该集还没有剧本，请先生成剧本")
    body = body or RenderBody()
    job = create_job(
        db,
        kind="render_episode",
        project_id=project_id,
        payload={
            "episode_id": ep.id,
            "options": {
                "with_videos": body.with_videos,
                "with_tts": body.with_tts,
                "with_assets": body.with_assets,
                "force": body.force,
                "video_limit": body.video_limit,
            },
        },
        message="等待制作短剧",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/projects/{project_id}/episodes/{number}/course-videos")
async def start_course_videos(
    project_id: str,
    number: int,
    body: CourseVideosBody | None = None,
    db: Session = Depends(get_db),
):
    """课程模式：分镜组 + 10–13s 视频节点 + Seedance 2.5。"""
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    ep = db.execute(select(Episode).where(Episode.project_id == project_id, Episode.number == number)).scalars().first()
    if ep is None:
        raise HTTPException(status_code=404, detail="该集还没有剧本，请先生成剧本")
    body = body or CourseVideosBody()
    job = create_job(
        db,
        kind="generate_course_videos",
        project_id=project_id,
        payload={"episode_id": ep.id, "options": {"force": body.force}},
        message="等待生成课程节点视频（Seedance 2.5）",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/projects/{project_id}/episodes/{number}/videos")
async def start_episode_videos(
    project_id: str,
    number: int,
    body: EpisodeVideosBody | None = None,
    db: Session = Depends(get_db),
):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    ep = db.execute(select(Episode).where(Episode.project_id == project_id, Episode.number == number)).scalars().first()
    if ep is None:
        raise HTTPException(status_code=404, detail="该集还没有剧本")
    body = body or EpisodeVideosBody()
    job = create_job(
        db,
        kind="generate_videos",
        project_id=project_id,
        payload={
            "episode_id": ep.id,
            "options": {"force": body.force, "video_limit": body.video_limit},
        },
        message="等待生成视频",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/projects/{project_id}/episodes/{number}/assemble")
async def start_assemble(project_id: str, number: int, db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    ep = db.execute(select(Episode).where(Episode.project_id == project_id, Episode.number == number)).scalars().first()
    if ep is None:
        raise HTTPException(status_code=404, detail="该集还没有剧本")
    job = create_job(
        db,
        kind="assemble",
        project_id=project_id,
        payload={"episode_id": ep.id},
        message="等待后期合成",
    )
    spawn_job(job.id)
    return job_dict(job)


# ---------------- 素材库（角色 / 场景 / 道具设定图） ----------------
@app.get("/api/projects/{project_id}/assets")
def get_project_assets(project_id: str, db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    return list_assets(db, project_id)


@app.post("/api/projects/{project_id}/assets/sync")
def sync_project_assets(project_id: str, number: int | None = None, db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    ep = None
    if number is not None:
        ep = db.execute(select(Episode).where(Episode.project_id == project_id, Episode.number == number)).scalars().first()
    else:
        ep = db.execute(
            select(Episode).where(Episode.project_id == project_id).order_by(Episode.number.desc())
        ).scalars().first()
    counts = sync_episode_assets(db, p, ep)
    data = list_assets(db, project_id)
    data["synced"] = counts
    return data


@app.post("/api/projects/{project_id}/assets/link")
def link_project_assets(project_id: str, db: Session = Depends(get_db)):
    """把素材库中已生成的图片挂到普通数据库（Entity.attributes）和图数据库（Neo4j）。"""
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    result = link_assets_to_stores(db, p)
    data = list_assets(db, project_id)
    data["link"] = result
    return data


@app.post("/api/projects/{project_id}/assets/generate")
async def start_assets_generate(project_id: str, body: AssetsGenerateBody | None = None, db: Session = Depends(get_db)):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    body = body or AssetsGenerateBody()
    job = create_job(
        db,
        kind="generate_assets",
        project_id=project_id,
        payload={
            "project_id": project_id,
            "options": {
                "force": body.force,
                "types": body.types,
                "asset_ids": body.asset_ids,
            },
        },
        message="等待生成素材设定图",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/projects/{project_id}/voices/design")
async def start_project_voice_design(
    project_id: str,
    body: VoiceDesignBody | None = None,
    db: Session = Depends(get_db),
):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    body = body or VoiceDesignBody()
    job = create_job(
        db,
        kind="voice_design_all",
        project_id=project_id,
        payload={"project_id": project_id, "force": body.force},
        message="等待设计角色音色",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/assets/{asset_id}/voice/design")
async def start_asset_voice_design(asset_id: str, force: bool = True, db: Session = Depends(get_db)):
    a = db.get(StoryAsset, asset_id)
    if a is None:
        raise HTTPException(status_code=404, detail="素材不存在")
    if a.type != "character":
        raise HTTPException(status_code=400, detail="只有角色素材可以设计音色")
    job = create_job(
        db,
        kind="voice_design",
        project_id=a.project_id,
        payload={"asset_id": asset_id, "force": force},
        message=f"等待设计角色音色：{a.name}",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/projects/{project_id}/timeline/analyze")
async def analyze_project_timeline(project_id: str, db: Session = Depends(get_db)):
    """按知识图谱时间线分析：哪些人物需要年龄阶段，哪些场景/道具需要时间状态。不生成图片。"""
    from .timeline_variants import analyze_timeline_variants

    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    runtime = get_runtime(db)
    return await analyze_timeline_variants(db, p, runtime)


@app.post("/api/projects/{project_id}/timeline/generate")
async def start_timeline_generate(
    project_id: str,
    body: TimelineGenerateBody | None = None,
    db: Session = Depends(get_db),
):
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(status_code=404, detail="项目不存在")
    body = body or TimelineGenerateBody()
    job = create_job(
        db,
        kind="timeline_generate",
        project_id=project_id,
        payload={
            "project_id": project_id,
            "options": {"force": body.force, "asset_ids": body.asset_ids},
        },
        message="等待生成时间线变体图片",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/assets/{asset_id}/generate")
async def start_asset_generate(asset_id: str, force: bool = True, db: Session = Depends(get_db)):
    a = db.get(StoryAsset, asset_id)
    if a is None:
        raise HTTPException(status_code=404, detail="素材不存在")
    job = create_job(
        db,
        kind="generate_asset",
        project_id=a.project_id,
        payload={"asset_id": asset_id, "force": force},
        message=f"等待生成素材设定图：{a.name}",
    )
    spawn_job(job.id)
    return job_dict(job)


@app.delete("/api/assets/{asset_id}")
def delete_asset(asset_id: str, db: Session = Depends(get_db)):
    a = db.get(StoryAsset, asset_id)
    if a is None:
        raise HTTPException(status_code=404, detail="素材不存在")
    db.delete(a)
    db.commit()
    return {"ok": True}


# ---------------- 镜头 ----------------
def _get_shot(db: Session, shot_id: str) -> Shot:
    shot = db.get(Shot, shot_id)
    if shot is None:
        raise HTTPException(status_code=404, detail="镜头不存在")
    return shot


@app.patch("/api/shots/{shot_id}")
def patch_shot(shot_id: str, body: ShotUpdate, db: Session = Depends(get_db)):
    shot = _get_shot(db, shot_id)
    changed_action = False
    for k, v in body.model_dump(exclude_none=True).items():
        if k == "duration":
            v = max(1.0, min(15.0, float(v)))
        if k in ("description", "dialogue", "video_prompt"):
            changed_action = True
        setattr(shot, k, v)
    if changed_action:
        # 动作/台词改了，旧尾帧不再可信；下次生成视频时自动重做。
        shot.end_image_url = ""
    ep = db.get(Episode, shot.episode_id)
    if ep is not None:
        # 分镜信息或时长改变后，已生成的导演提示词与审查失效
        ep.cinematic_prompts = []
        ep.cinematic_review = {}
    db.commit()
    return shot_dict(shot)


@app.post("/api/shots/{shot_id}/image")
async def start_shot_image(shot_id: str, db: Session = Depends(get_db)):
    shot = _get_shot(db, shot_id)
    job = create_job(db, kind="generate_image", project_id=shot.project_id, payload={"shot_id": shot_id}, message="等待生成分镜图")
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/shots/{shot_id}/end-frame")
async def start_shot_end_frame(shot_id: str, db: Session = Depends(get_db)):
    shot = _get_shot(db, shot_id)
    if not shot.image_url:
        raise HTTPException(status_code=400, detail="请先生成该镜头的首帧")
    job = create_job(db, kind="generate_end_frame", project_id=shot.project_id, payload={"shot_id": shot_id}, message="等待生成镜头尾帧")
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/shots/{shot_id}/video")
async def start_shot_video(shot_id: str, db: Session = Depends(get_db)):
    shot = _get_shot(db, shot_id)
    job = create_job(db, kind="generate_video", project_id=shot.project_id, payload={"shot_id": shot_id}, message="等待生成镜头视频")
    spawn_job(job.id)
    return job_dict(job)


@app.post("/api/shots/{shot_id}/audio")
async def start_shot_audio(shot_id: str, db: Session = Depends(get_db)):
    shot = _get_shot(db, shot_id)
    job = create_job(db, kind="generate_audio", project_id=shot.project_id, payload={"shot_id": shot_id}, message="等待生成配音")
    spawn_job(job.id)
    return job_dict(job)


# ---------------- 任务 ----------------
@app.get("/api/jobs")
def list_jobs(
    project_id: str = "",
    novel_id: str = "",
    status: str = "",
    limit: int = 50,
    db: Session = Depends(get_db),
):
    q = select(Job).order_by(Job.created_at.desc())
    if project_id:
        q = q.where(Job.project_id == project_id)
    if novel_id:
        q = q.where(Job.novel_id == novel_id)
    if status:
        q = q.where(Job.status == status)
    q = q.limit(max(1, min(limit, 200)))
    return [job_dict(j) for j in db.execute(q).scalars().all()]


@app.get("/api/jobs/{job_id}")
def get_job(job_id: str, db: Session = Depends(get_db)):
    j = db.get(Job, job_id)
    if j is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return job_dict(j)


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job_api(job_id: str, db: Session = Depends(get_db)):
    """人为中断正在排队/运行的任务；中断后可通过「继续执行」恢复。"""
    j = db.get(Job, job_id)
    if j is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if j.status not in ("queued", "running"):
        raise HTTPException(status_code=400, detail="任务已结束，不能停止")
    await cancel_job(job_id)
    db.expire_all()
    j = db.get(Job, job_id)
    if j is not None and j.status in ("queued", "running"):
        j.status = "cancelled"
        j.error = "任务已被人为中断，可点击继续执行"
        j.message = "已人为中断"
        db.commit()
    return job_dict(j) if j is not None else {"ok": True}


@app.post("/api/jobs/{job_id}/resume")
async def resume_job_api(job_id: str, db: Session = Depends(get_db)):
    """继续执行失败/被中断的任务：新建一个同类型同参数任务并启动。

    小说生成会带 `_resume_checkpoint_job_id`，从已写章节断点继续；其余任务按原参数重跑
    （大部分链路会跳过已生成的图片/视频/节点），不会重复计费已完成的显式产物。
    """
    old = db.get(Job, job_id)
    if old is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if old.status not in ("failed", "cancelled"):
        raise HTTPException(status_code=400, detail="只有失败或被中断的任务可以继续执行")
    if old.resumed_by:
        raise HTTPException(status_code=409, detail="该任务已经被继续执行过，请操作新任务")
    if old.type in ("", None):
        raise HTTPException(status_code=400, detail="任务类型缺失，无法继续")
    active = db.execute(
        select(Job).where(
            Job.type == old.type,
            Job.status.in_(["queued", "running"]),
            Job.project_id == (old.project_id or ""),
            Job.novel_id == (old.novel_id or ""),
        )
    ).scalars().first()
    if active is not None:
        raise HTTPException(status_code=409, detail="已有同类型任务正在运行，请等待完成或先停止它")
    payload = dict(old.payload or {})
    if old.type == "generate_novel":
        root = str(payload.get("_resume_checkpoint_job_id") or old.id)
        payload["_resume_checkpoint_job_id"] = root
    new = create_job(
        db,
        kind=old.type,
        payload=payload,
        project_id=old.project_id or "",
        novel_id=old.novel_id or "",
        message=f"继续执行（来自 {old.id}）",
        parent_job_id=old.id,
    )
    old.resumed_by = new.id
    db.commit()
    spawn_job(new.id)
    return job_dict(new)


@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str, db: Session = Depends(get_db)):
    j = db.get(Job, job_id)
    if j is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    db.delete(j)
    db.commit()
    return {"ok": True}


# ---------------- 设置 ----------------
@app.get("/api/settings")
def get_settings_api(db: Session = Depends(get_db)):
    return {"defaults": default_runtime(), "runtime": get_runtime(db)}


@app.put("/api/settings")
def put_settings_api(body: SettingsUpdate, db: Session = Depends(get_db)):
    rt = update_runtime(db, body.values)
    return {"runtime": rt}


# ---------------- 前端静态资源 ----------------
static_path = settings.static_path
if static_path.exists() and (static_path / "assets").exists():
    app.mount("/assets", StaticFiles(directory=str(static_path / "assets")), name="assets")


@app.get("/{full_path:path}")
def spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API 不存在")
    base = settings.static_path
    if full_path:
        candidate = (base / full_path).resolve()
        if base.resolve() in candidate.parents and candidate.is_file():
            return FileResponse(candidate)
    index = base / "index.html"
    if index.exists():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="前端尚未构建，请运行 npm run build")
