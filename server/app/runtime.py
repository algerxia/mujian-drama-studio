"""运行时设置：环境变量默认值 + 数据库 Setting 覆盖。"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import get_settings
from .models import Setting

EDITABLE_KEYS = {
    "llm_model",
    "llm_base_url",
    "script_llm_provider",
    "script_llm_model",
    "story_skills_enabled",
    "embedding_model",
    "comfyui_url",
    "tts_base_url",
    "image_provider",
    "seedream_model",
    "midjourney_version",
    "midjourney_speed",
    "image_ckpt",
    "video_provider",
    "seedance_model",
    "seedance_resolution",
    "runninghub_resolution",
    "video_multi_shot",
    "video_audio",
    "jimeng_req_key",
    "jimeng_tail_mode",
    "video_unet",
    "video_clip",
    "video_vae",
    "video_size",
    "video_steps",
    "video_cfg",
    "tts_engine",
    "tts_voice",
    "tts_model",
    "tts_provider",
    "runninghub_tts_model",
    "default_style",
    "bgm_volume",
    "lipsync_enabled",
}


def default_runtime() -> dict:
    s = get_settings()
    return {
        "llm_model": s.llm_model,
        "llm_base_url": s.ollama_base_url,
        "script_llm_provider": getattr(s, "script_llm_provider", "mobook"),
        "script_llm_model": getattr(s, "script_llm_model", "deepseek-v4-flash"),
        "story_skills_enabled": True,
        "embedding_model": s.embedding_model,
        "embedding_dim": s.embedding_dim,
        "comfyui_url": s.comfyui_url,
        "tts_base_url": s.tts_base_url,
        "image_provider": "ark",
        "seedream_model": getattr(s, "seedream_model", "doubao-seedream-5-0-flash-260915"),
        "midjourney_version": getattr(s, "midjourney_version", "6.1"),
        "midjourney_speed": getattr(s, "midjourney_speed", "fast"),
        "video_provider": "runninghub",
        "seedance_model": "doubao-seedance-2-0-mini-260615",
        "seedance_resolution": "480p",
        "runninghub_resolution": "480p",
        "video_multi_shot": False,
        "video_audio": True,
        "jimeng_req_key": "jimeng_i2v_first_tail_v30",
        "jimeng_tail_mode": "generate",
        "image_ckpt": "RealVisXL_V4.0.safetensors",
        "video_unet": "wan2.2_ti2v_5B_fp16.safetensors",
        "video_clip": "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
        "video_vae": "wan2.2_vae.safetensors",
        "video_size": "full",
        "video_steps": 20,
        "video_cfg": 5.0,
        "tts_engine": "qwen3tts",
        "tts_provider": "qwen_design",
        "runninghub_tts_model": "qwen-audio-3.1-tts-flash",
        "tts_voice": "Vivian",
        "tts_model": "Qwen/Qwen3-TTS-12Hz-0.6B-Base",
        "default_style": "民国时期电影感写实短剧，真实电影摄影，自然光，35mm胶片质感，禁止插画与动漫风格",
        "bgm_volume": 0.0,
        "lipsync_enabled": False,
    }


def get_runtime(db: Session) -> dict:
    rt = default_runtime()
    rows = db.execute(select(Setting)).scalars().all()
    for row in rows:
        if row.key in rt and row.value is not None:
            rt[row.key] = row.value
    return rt


def update_runtime(db: Session, updates: dict) -> dict:
    for key, value in updates.items():
        if key not in EDITABLE_KEYS:
            continue
        row = db.get(Setting, key)
        if row is None:
            db.add(Setting(key=key, value=value))
        else:
            row.value = value
    db.commit()
    return get_runtime(db)
