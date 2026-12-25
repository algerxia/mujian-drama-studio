"""短剧视频制作流水线：出图（SDXL）→ 图生视频（Wan2.2）→ 配音（Qwen3-TTS）→ 后期合成（FFmpeg）。"""
from __future__ import annotations

import asyncio
import hashlib
import os
import random
import re
import shutil
from pathlib import Path
from typing import Any, Awaitable, Callable

import httpx
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select
from sqlalchemy.orm import Session

from .appearance import appearance_base_en, appearance_prompt_en, ensure_appearance, resolve_gender
from .bgm import track_audio_path as bgm_track_audio_path, track_by_id as bgm_track_by_id
from .ark import ArkError, generate_image as seedream_generate
from .midjourney import (
    MidjourneyError,
    available as midjourney_available,
    generate_image as midjourney_generate,
    midjourney_model,
)
from .comfy import ComfyClient, ComfyError
from .config import get_settings
from .continuity import season_context
from .dialogue_utils import parse_dialogue_text
from .cinematic_prompts import STYLE_HEADER
from .db import SessionLocal
from .jimeng import JimengError, available as jimeng_available, generate_video as jimeng_generate_video
from .llm import OllamaClient
from .runninghub import (
    RunningHubError,
    available as runninghub_available,
    generate_video as runninghub_generate_video,
    upload_audio as runninghub_upload_audio,
    upload_image as runninghub_upload_image,
)
from .seedance import SeedanceError, generate_video as seedance_generate_video, seedance_model
from .models import Entity, Episode, MediaAsset, Project, Scene, Shot, StoryAsset
from .story_skills import skill_prompt
from .utils import extract_json, new_id
from .workflows import NEGATIVE, sdxl_t2i_workflow, wan22_i2v_workflow

SILENCE_RATE = 24000
FINAL_AUDIO_RATE = 48000
FEMALE_VOICES = ["Vivian", "Serena"]
MALE_VOICES = ["Uncle_Fu", "Dylan", "Eric"]
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
# 视频生成前一次性注入全部视频/镜头技能，不依赖生成后再 ReAct 重试。
SHOTS_SKILL_BLOCK = skill_prompt("shots")
EN_STYLE = (
    "cinematic film still, photorealistic, 1930s Republic-era China period drama, ARRI 65mm IMAX film texture, "
    "golden hour warm backlight or cool moonlight, strong rim light, volumetric light, 65mm film grain, "
    "vertical 9:16 composition, no text, no watermark"
)

ProgressCB = Callable[[float, str], Awaitable[None]] | None


# ---------------- 路径与媒体工具 ----------------
def _shot_dir(project_id: str, episode_id: str, shot_id: str) -> Path:
    p = get_settings().media_path / project_id / episode_id / shot_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def _episode_dir(project_id: str, episode_id: str) -> Path:
    p = get_settings().media_path / project_id / episode_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def _media_url(abs_path: Path) -> str:
    base = get_settings().media_path.resolve()
    rel = abs_path.resolve().relative_to(base)
    return "/media/" + rel.as_posix()


def _abs_from_url(url: str) -> Path:
    base = get_settings().media_path.resolve()
    rel = url.split("/media/", 1)[1] if "/media/" in url else url.lstrip("/")
    p = (base / rel).resolve()
    if base != p and base not in p.parents:
        raise ValueError("非法的媒体路径")
    return p


def _add_asset(
    db: Session,
    *,
    project_id: str,
    episode_id: str = "",
    shot_id: str = "",
    kind: str,
    path: Path,
    mime: str = "",
    meta: dict[str, Any] | None = None,
) -> MediaAsset:
    asset = MediaAsset(
        id=new_id("ast"),
        project_id=project_id,
        episode_id=episode_id,
        shot_id=shot_id,
        kind=kind,
        filename=path.name,
        url=_media_url(path),
        mime=mime,
        meta=meta or {},
    )
    db.add(asset)
    return asset


def _image_dims(project: Project) -> tuple[int, int]:
    s = get_settings()
    if project.format == "横屏":
        return s.horizontal_width, s.horizontal_height
    return s.vertical_width, s.vertical_height


def _video_dims(project: Project, runtime: dict[str, Any] | None = None) -> tuple[int, int]:
    size = str((runtime or {}).get("video_size") or "full")
    if project.format == "横屏":
        return {"full": (1280, 704), "medium": (1024, 576), "small": (832, 480)}.get(size, (1280, 704))
    return {"full": (704, 1280), "medium": (576, 1024), "small": (480, 832)}.get(size, (704, 1280))


def _frames_for_duration(duration: float, fps: int = 24) -> int:
    frames = int(round(max(1.0, duration) * fps))
    frames = max(17, min(121, frames))
    frames = ((frames - 1) // 4) * 4 + 1
    return frames


async def _run_ffmpeg(cmd: list[str], *, cwd: Path | None = None, timeout: float = 900.0) -> None:
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        cwd=str(cwd) if cwd else None,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        _out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        raise RuntimeError(f"ffmpeg 超时（{timeout:.0f}s）")
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg 失败: {err.decode('utf-8', errors='ignore')[-800:]}")


async def _probe_duration(path: Path) -> float:
    settings = get_settings()
    proc = await asyncio.create_subprocess_exec(
        settings.ffprobe_bin,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=nw=1:nk=1",
        str(path),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, _ = await proc.communicate()
    try:
        return float(out.decode().strip() or 0.0)
    except Exception:
        return 0.0


async def _probe_audio_peak_db(path: Path) -> float:
    """返回音轨峰值音量（dB）；静音音轨约为 -91。"""
    settings = get_settings()
    try:
        proc = await asyncio.create_subprocess_exec(
            settings.ffmpeg_bin,
            "-hide_banner",
            "-i", str(path),
            "-af", "volumedetect",
            "-f", "null", "-",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, err = await proc.communicate()
        m = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", err.decode(errors="ignore"))
        return float(m.group(1)) if m else 0.0
    except Exception:
        return 0.0


async def _probe_has_audio(path: Path) -> bool:
    settings = get_settings()
    try:
        proc = await asyncio.create_subprocess_exec(
            settings.ffprobe_bin,
            "-v", "error",
            "-select_streams", "a:0",
            "-show_entries", "stream=codec_name",
            "-of", "default=nw=1:nk=1",
            str(path),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        out, _ = await proc.communicate()
        return bool(out.decode().strip())
    except Exception:
        return False


# ---------------- 1. SDXL 出图 ----------------
async def _llm_json_text(
    llm: OllamaClient,
    system: str,
    user: str,
    *,
    field: str = "translation",
    num_predict: int = 240,
    timeout: float = 240.0,
) -> str:
    """用 JSON 模式让小模型稳定输出一段英文文本（qwen3 普通模式会先输出思考过程）。"""
    last_err: Exception | None = None
    raw = ""
    data = None
    for attempt in range(2):
        try:
            raw = await llm.chat(
                [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user if attempt == 0 else user + " Reply with JSON only."},
                ],
                temperature=0.1 + 0.1 * attempt,
                json_mode=True,
                num_ctx=2048,
                num_predict=num_predict,
                timeout=timeout,
            )
            data = extract_json(raw)
            last_err = None
            if isinstance(data, dict) and data:
                break
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            data = None
    if data is None:
        raise ValueError(f"LLM JSON 输出解析失败: {last_err}")

    def _find(obj: Any, keys: tuple[str, ...]) -> str | None:
        if isinstance(obj, dict):
            for key in keys:
                v = obj.get(key)
                if isinstance(v, str) and v.strip():
                    return v.strip().strip('"').strip()
            for v in obj.values():
                r = _find(v, keys)
                if r:
                    return r
        elif isinstance(obj, list):
            for v in obj:
                r = _find(v, keys)
                if r:
                    return r
        return None

    keys = (field, "translation", "english", "description", "prompt", "text", "result")
    val = _find(data, keys)
    if not val:
        # 最后兜底：找任意一段较长的英文文本
        def _scan(obj: Any) -> str | None:
            if isinstance(obj, str):
                s = obj.strip()
                if len(s) > 20 and not CJK_RE.search(s):
                    return s
                return None
            if isinstance(obj, dict):
                for v in obj.values():
                    r = _scan(v)
                    if r:
                        return r
            if isinstance(obj, list):
                for v in obj:
                    r = _scan(v)
                    if r:
                        return r
            return None

        val = _scan(data)
    if not val:
        raise ValueError("LLM JSON 输出里没有文本字段")
    return val


def _clean_english(text: str) -> str:
    """去掉混入的中文与错误时代词，保留可用的英文描述。"""
    if not text:
        return ""
    s = re.sub(r"[\u4e00-\u9fff]+", " ", str(text))
    s = s.replace("“", "").replace("”", "").replace("：", ":").replace("，", ",")
    s = re.sub(r"\s+", " ", s).strip(" ,.;:\"'")
    low = s.lower()
    if any(k in low for k in ("translate this", "translate chinese", "output json", "json like", "period drama image prompt")):
        return ""
    s = re.sub(r"\b(Qing dynasty-style|Qing dynasty|Qing-style|imperial palace|imperial|hanfu|ancient Chinese)\b", "", s, flags=re.I)
    s = re.sub(r"\s+", " ", s).strip(" ,;:")
    if len(s) >= 15 and re.search(r"[A-Za-z]{3,}", s):
        return s[:900]
    return ""


def _shot_has_people(shot: Shot) -> bool:
    if (shot.dialogue or "").strip():
        return True
    ip = (shot.image_prompt or "").lower()
    if any(k in ip for k in ("no people", "no hands", "no faces", "extreme close-up", "nobody")):
        return False
    text = f"{shot.description or ''} {shot.image_prompt or ''}"
    kws = (
        "人", "她", "他", "女子", "男子", "掌柜", "巡长", "小姐", "少女", "姑娘", "母亲", "父亲", "妇人", "青年", "老人",
        "手", "脸", "身", "肩", "眼", "背影", "人群", "顾客", "众人",
        "woman", "man", "person", "people", "girl", "boy", "lady", "gentleman", "shopkeeper", "captain",
        "woman's", "man's", "hand", "hands", "face", "shoulder", "wearing", "clothing", "character", "figure",
    )
    low = text.lower()
    return any(k in text or k in low for k in kws)


async def _english_image_prompt(shot: Shot, project: Project, scene: Scene | None, runtime: dict[str, Any]) -> str:
    """把中文/混合提示词改写成写实 SDXL 可用的英文单画面提示词。"""
    base = (shot.image_prompt or shot.description or "人物站在氛围光影中").strip()
    prompt = base
    if CJK_RE.search(base):
        try:
            llm = OllamaClient(
                runtime["llm_base_url"],
                runtime["llm_model"],
                runtime["embedding_model"],
                int(runtime.get("embedding_dim") or 1024),
            )
            user = (
                "Translate this Chinese shot into one English photorealistic SDXL image prompt "
                "(single frozen moment, realistic 1930s Republic-era China, natural light, 35mm film grain, "
                "no dialogue, no signs or readable text, no watermark): "
                + (f"{base}，" if shot.image_prompt else f"{shot.description}，{base}，")
                + f"{scene.location if scene else ''}，{scene.time_of_day if scene else ''}，"
                f"{shot.size}/{shot.angle}"
            )
            out = await _llm_json_text(
                llm,
                "You are a translator. Translate Chinese to English for a 1930s Republic-era China period drama image prompt. "
                'Output JSON like {"translation":"..."} only.',
                user,
                field="translation",
                num_predict=240,
            )
            cleaned = _clean_english(out)
            if cleaned:
                prompt = cleaned
        except Exception:
            pass
    if "no text" not in prompt.lower():
        prompt = f"{prompt}, no readable text, no signboard text, no watermark"
    # 夜景必须压住“自然光/黄金时刻”的默认倾向，否则夜景镜头容易生成白天。
    toc = str(scene.time_of_day or "") if scene else ""
    is_night = any(k in toc for k in ("夜", "晚", "月", "凌晨"))
    if is_night:
        prompt = f"Nighttime, deep blue moonlit winter night, dark sky, no sunlight, no daylight. {prompt}"
    if "1930s republic" not in prompt.lower():
        if is_night:
            prompt = f"{prompt}, 1930s Republic-era China, ARRI 65mm IMAX film texture, cold blue moonlight, 65mm film grain"
        else:
            prompt = f"{prompt}, {EN_STYLE}"
    time_clause = (
        "deep night, dark blue moonlight, cold blue shadows, warm stove/firelight rim, no sunlight, no daylight"
        if is_night
        else "golden hour warm backlight, natural light"
    )
    if _shot_has_people(shot):
        prompt = f"{prompt}, realistic 1930s Republic-era clothing (cotton jacket, changshan, qipao), {time_clause}, 65mm film grain, no readable text, no watermark"
    else:
        prompt = f"{prompt}, {time_clause}, 65mm film grain, no readable text, no watermark"
    if is_night:
        prompt = f"{prompt}, night scene, not daytime, no bright sky, no sunlight"
    return prompt[:1800]


async def _describe_character_in_english(character: Entity, runtime: dict[str, Any]) -> str:
    desc = ((character.description if character else "") or "").strip()
    name = character.name if character else ""
    if CJK_RE.search(desc) or CJK_RE.search(name):
        try:
            llm = OllamaClient(
                runtime["llm_base_url"],
                runtime["llm_model"],
                runtime["embedding_model"],
                int(runtime.get("embedding_dim") or 1024),
            )
            out = await _llm_json_text(
                llm,
                "You are a translator. Translate Chinese to English for a 1930s Republic-era China period drama image prompt. "
                'Output JSON like {"translation":"..."} only.',
                (
                    "Translate this Chinese into English appearance description (gender, age, face, hair, expression; no clothing, "
                    f"no Qing dynasty): {name}，{desc}"
                ),
                field="translation",
                num_predict=200,
            )
            cleaned = _clean_english(out)
            if cleaned:
                return cleaned[:800]
        except Exception:
            pass
    female = any(k in desc for k in ("女", "她", "小姐", "夫人", "姑娘", "姐姐", "母亲", "女儿"))
    who = "Chinese woman" if female else "Chinese man"
    return f"a realistic {who} in 1930s Republic-era China, natural face, dark hair"


async def _sdxl_generate(
    runtime: dict[str, Any],
    *,
    prompt: str,
    width: int,
    height: int,
    seed: int,
    ckpt: str,
    negative: str | None = None,
    ref_path: Path | None = None,
    ref_path_2: Path | None = None,
    ark_refs: list[Path] | None = None,
    label: str = "SDXL 出图",
    filename_prefix: str = "drama/img",
    progress_cb: ProgressCB = None,
    timeout: float = 1800.0,
    ipadapter_model: str = "",
    ipadapter_weight: float = 0.55,
    ipadapter_model_2: str = "ip-adapter-plus_sdxl_vit-h.safetensors",
    ipadapter_weight_2: float = 0.35,
) -> bytes:
    """出图入口：image_provider=ark 走火山方舟 Seedream 5.5，否则走本机 ComfyUI/RealVisXL。

    ark 模式支持多张参考图（ark_refs，按顺序作为图1、图2…），未单独提供时用 ref_path/ref_path_2。
    """
    provider = str(runtime.get("image_provider") or "ark").strip().lower()
    if provider == "ark":
        refs: list[Path] = [p for p in (ark_refs or []) if p is not None]
        if not refs:
            refs = [p for p in (ref_path, ref_path_2) if p is not None]
        return await seedream_generate(
            runtime,
            prompt=prompt,
            width=width,
            height=height,
            refs=refs,
            label=label,
            progress_cb=progress_cb,
            timeout=min(max(timeout, 120.0), 600.0),
        )
    if provider in ("midjourney", "mj"):
        if not midjourney_available():
            raise MidjourneyError("未配置 DeepWhite API Key，无法调用 Midjourney（请设置 DEEPWHITE_API_KEY）")
        refs = [p for p in (ark_refs or []) if p is not None]
        if not refs:
            refs = [p for p in (ref_path, ref_path_2) if p is not None]
        return await midjourney_generate(
            runtime,
            prompt=prompt,
            width=width,
            height=height,
            refs=refs,
            label=label,
            progress_cb=progress_cb,
            timeout=min(max(timeout, 300.0), 1500.0),
        )
    comfy = ComfyClient(runtime.get("comfyui_url") or get_settings().comfyui_url)
    try:
        if not await comfy.available():
            raise ComfyError("ComfyUI 未启动或无法访问")
        reference_image = ""
        if ref_path is not None and ref_path.exists():
            reference_image = await comfy.upload_image(ref_path.read_bytes(), f"ref_{ref_path.stem}.png")
        reference_image_2 = ""
        if ref_path_2 is not None and ref_path_2.exists():
            reference_image_2 = await comfy.upload_image(ref_path_2.read_bytes(), f"ref2_{ref_path_2.stem}.png")

        async def _run(use_ref: bool) -> bytes:
            wf = sdxl_t2i_workflow(
                prompt=prompt[:1800],
                negative=negative or NEGATIVE,
                width=width,
                height=height,
                seed=seed,
                ckpt=ckpt,
                steps=25,
                cfg=6.0,
                filename_prefix=filename_prefix,
                reference_image=reference_image if use_ref else "",
                ipadapter_model=ipadapter_model or "ip-adapter-plus-face_sdxl_vit-h.safetensors",
                ipadapter_weight=ipadapter_weight,
                reference_image_2=reference_image_2 if use_ref else "",
                ipadapter_model_2=ipadapter_model_2,
                ipadapter_weight_2=ipadapter_weight_2,
            )
            pid = await comfy.queue_prompt(wf)

            async def _note(note: str) -> None:
                if progress_cb:
                    await progress_cb(0.45, note)

            outputs = await comfy.wait(pid, timeout=timeout, progress_cb=_note, label=label)
            data, _filename = await comfy.download_output(outputs)
            return data

        try:
            return await _run(bool(reference_image))
        except ComfyError:
            if reference_image or reference_image_2:
                reference_image = ""
                reference_image_2 = ""
                return await _run(False)
            raise
    finally:
        await comfy.close()


FEMALE_CHAR_KW = ("女", "她", "小姐", "夫人", "姑娘", "姐姐", "母亲", "女儿", "娘", "婆", "妈", "妹", "妃", "妻", "姑", "姨", "嫂", "妇")


def _is_female_character(character: Entity) -> bool:
    # 原文明确性别优先，不能用“母亲/妹妹”等亲属词把男角色误判成女性。
    return resolve_gender(character.name or "", character.description or "", character.appearance) == "女"


def _gender_prefix(character: Entity) -> str:
    return "Woman" if _is_female_character(character) else "Man"


def _has_glasses(character: Entity) -> bool:
    app = ensure_appearance(character)
    novel = app.get("novel") if isinstance(app.get("novel"), dict) else {}
    inf = app.get("inferred") if isinstance(app.get("inferred"), dict) else {}
    parts = [
        str(novel.get("clothing") or ""),
        str(novel.get("summary_en") or ""),
        str(inf.get("clothing_winter_en") or ""),
        str(inf.get("clothing_summer_en") or ""),
        str(inf.get("summary_en") or ""),
        " ".join(str(x) for x in (inf.get("features_en") or [])),
    ]
    text = " ".join(parts)
    return bool(re.search(r"glasses|spectacles|eyeglasses|眼镜|圆框|铜边", text, re.I))


def _glasses_clause(character: Entity) -> str:
    """没写戴眼镜的角色，出图提示里明确不要眼镜，避免模型自作主张加。"""
    return "" if _has_glasses(character) else ", no eyeglasses, no spectacles"


def _character_descriptor(character: Entity) -> str:
    """稳定的角色外貌基描述（不依赖小模型的自由翻译，避免性别/服装出错）。"""
    female = _is_female_character(character)
    text = f"{character.name} {character.description or ''}"
    age = ""
    if any(k in text for k in ("年轻", "少女", "小伙", "姑娘", "青年")):
        age = "young "
    elif any(k in text for k in ("中年", "掌柜", "老爷", "老友")):
        age = "middle-aged "
    return f"{age}Chinese {'woman' if female else 'man'}, natural face, dark hair, calm expression"


def _wardrobe_for(character: Entity, season: dict[str, Any]) -> str:
    key = "wardrobe_female_en" if _is_female_character(character) else "wardrobe_male_en"
    return season.get(key) or season.get("wardrobe_en") or "plain 1930s Republic-era Chinese cotton clothing"


def _character_ref_cache_info(
    db: Session,
    project: Project,
    character: Entity,
    runtime: dict[str, Any],
) -> tuple[Path, str, str]:
    """返回角色脸部参考图的缓存路径、外观描述和缓存键；不触发出图。"""
    ref_dir = get_settings().media_path / "refs" / project.novel_id
    ref_dir.mkdir(parents=True, exist_ok=True)
    season = season_context(db, project)
    season_key = season.get("season", "winter")
    look = appearance_base_en(character, season_key)
    if not look:
        look = _character_descriptor(character)
    provider = str(runtime.get("image_provider") or "ark").strip().lower()
    model = str(runtime.get("seedream_model") or "") if provider == "ark" else str(runtime.get("image_ckpt") or "")
    cache_key = f"{character.name}|{look}|g{int(_has_glasses(character))}|{provider}|{model}|neutral-casting"
    key = hashlib.md5(cache_key.encode("utf-8")).hexdigest()[:12]
    return ref_dir / f"ref_{key}.png", look, cache_key


async def _character_ref_path(
    db: Session,
    project: Project,
    character: Entity,
    runtime: dict[str, Any],
) -> Path:
    """角色定妆参考图（同一角色跨镜头复用的脸/服装底图），带缓存。"""
    ref_path, look, cache_key = _character_ref_cache_info(db, project, character, runtime)
    if ref_path.exists():
        return ref_path
    prompt = (
        f"Photorealistic casting portrait, {look}{_glasses_clause(character)}, wearing a plain white sleeveless undershirt, "
        "1930s Republic-era China period drama, head and shoulders, neutral grey studio background, "
        "soft natural light, 35mm film still, natural skin texture, looking at camera, no text, no watermark"
    )
    seed = int(hashlib.md5(cache_key.encode("utf-8")).hexdigest()[:8], 16) % (2**31 - 1)
    negative = (
        NEGATIVE
        + ", different person, wrong age, wrong gender, modern clothes, outerwear, jacket, coat, hat, scarf, "
        "lingerie, revealing clothing"
    )
    data = await _sdxl_generate(
        runtime,
        prompt=prompt,
        width=768,
        height=1344,
        seed=seed,
        ckpt=runtime.get("image_ckpt") or "RealVisXL_V4.0.safetensors",
        negative=negative,
        label=f"角色定妆照 {character.name}",
        filename_prefix=f"drama/{ref_path.stem}",
    )
    ref_path.write_bytes(data)
    return ref_path


def _shot_character_names(db: Session, project: Project, shot: Shot) -> tuple[list[Entity], list[str]]:
    chars = db.execute(
        select(Entity).where(Entity.novel_id == project.novel_id, Entity.type == "character")
    ).scalars().all()
    if not chars:
        return [], []
    text = f"{shot.description or ''} {shot.image_prompt or ''}"
    names_found: list[str] = []
    for c in chars:
        if c.name and c.name in text and c.name not in names_found:
            names_found.append(c.name)
    if shot.dialogue:
        for ch, _t in _split_dialogue(shot.dialogue):
            if any(c.name == ch for c in chars) and ch not in names_found:
                names_found.append(ch)
    return chars, names_found


def _shot_prop_assets(db: Session, project: Project, shot: Shot) -> list[tuple[str, Path]]:
    """按道具名/关键词匹配本镜头用到的道具素材，返回 (名称, 参考图路径)。"""
    rows = db.execute(
        select(StoryAsset).where(
            StoryAsset.project_id == project.id,
            StoryAsset.type == "prop",
            StoryAsset.status == "ready",
        )
    ).scalars().all()
    if not rows:
        return []
    text = f"{shot.description or ''} {shot.image_prompt or ''} {shot.dialogue or ''} {shot.video_prompt or ''}"
    norm_text = _name_norm(text)
    scored: list[tuple[int, StoryAsset]] = []
    for a in rows:
        raw = _name_norm(a.name)
        keys: set[str] = set()
        if raw:
            keys.add(raw)
            keys.add(raw.replace("的", ""))
        if len(raw) >= 2:
            keys.add(raw[:2])
            keys.add(raw[-2:])
        for part in re.split(r"的|与|和", raw.replace("的", "")):
            if len(part) >= 2:
                keys.add(part)
        score = max((len(k) for k in keys if k and k in norm_text), default=0)
        if score:
            scored.append((score, a))
    scored.sort(key=lambda x: (-x[0], x[1].name))
    out: list[tuple[str, Path]] = []
    for _score, a in scored[:2]:
        details = a.details or {}
        views = details.get("views") if isinstance(details.get("views"), list) else []
        url = (views[0] if views else "") or a.image_url
        if not url:
            continue
        try:
            out.append((a.name, _abs_from_url(url)))
        except Exception:
            continue
    return out


def _name_norm(s: Any) -> str:
    return re.sub(r"[^\u4e00-\u9fffA-Za-z0-9]", "", str(s or ""))


def _scene_is_interior(scene: Scene | None) -> bool:
    """Scene.interior 存的是「内/外」字符串，不是布尔值，别直接用 bool()。"""
    if scene is None:
        return False
    v = str(scene.interior or "").strip().lower()
    return v in ("内", "内景", "室内", "interior", "int", "inside", "true", "1")


def _location_is_interior(asset: StoryAsset, related_scenes: list[Scene]) -> bool:
    """药堂/客栈/仓库/警局等默认按内景；街道/车站/广场等按外景；名字看不出来再看描述与剧本场景。"""
    name = asset.name or ""
    interior_kw = ("客栈", "药堂", "药铺", "仓库", "警局", "医院", "堂", "房", "屋", "室", "店", "楼", "厅", "馆", "铺子", "书院", "公馆")
    exterior_kw = ("街", "巷", "广场", "车站", "码头", "桥", "河", "山", "路口", "城外", "院子外", "门口")
    # 名字带“门前/街道/街边/门口”等强外景词时优先外景，避免“万堂药铺旧址前街道”被“堂”字误判
    if any(k in name for k in ("街道", "街上", "街头", "街口", "街边", "街对面", "巷口", "路边", "门前", "门口", "广场", "码头", "车站", "城外", "山道")):
        return False
    # 先看名字：临安城青石板街 → 外景；后巷旧仓库 → 内景（仓库优先于巷）
    if any(k in name for k in ("仓库", "客栈", "药堂", "药铺", "警局", "医院", "堂", "房", "屋", "室", "店", "楼", "厅", "馆")):
        return True
    if any(k in name for k in exterior_kw):
        return False
    text = f"{name} {asset.description or ''}"
    if any(k in text for k in ("仓库", "客栈", "药堂", "药铺", "警局", "医院", "堂", "房", "屋", "室", "店", "楼", "厅", "馆")):
        return True
    if any(k in text for k in exterior_kw):
        return False
    if related_scenes:
        return any(_scene_is_interior(sc) for sc in related_scenes)
    return False


def _extract_main_panel(src: Path, dst: Path) -> Path:
    """从多格拼图中裁出最大的一格（按近白色分隔条切分），避免把拼图当成参考图。"""
    try:
        im = Image.open(src).convert("RGB")
        gray = im.convert("L")
        w, h = im.size

        def white_col(x: int) -> bool:
            hist = gray.crop((x, 0, x + 1, h)).histogram()
            total = sum(hist) or 1
            return sum(hist[236:]) / total > 0.92

        def white_row(y: int) -> bool:
            hist = gray.crop((0, y, w, y + 1)).histogram()
            total = sum(hist) or 1
            return sum(hist[236:]) / total > 0.92

        def segments(flags: list[bool], min_len: int) -> list[tuple[int, int]]:
            segs: list[tuple[int, int]] = []
            start = None
            for i, flag in enumerate(flags):
                if not flag and start is None:
                    start = i
                elif flag and start is not None:
                    if i - start >= min_len:
                        segs.append((start, i))
                    start = None
            if start is not None and len(flags) - start >= min_len:
                segs.append((start, len(flags)))
            return segs

        cols = segments([white_col(x) for x in range(w)], max(40, w // 12))
        rows = segments([white_row(y) for y in range(h)], max(40, h // 12))
        if not cols:
            cols = [(0, w)]
        if not rows:
            rows = [(0, h)]
        bx0, bx1 = max(cols, key=lambda s: s[1] - s[0])
        by0, by1 = max(rows, key=lambda s: s[1] - s[0])
        panel = im.crop((bx0, by0, bx1, by1))
        panel.save(dst, quality=92)
    except Exception:
        try:
            dst.write_bytes(src.read_bytes())
        except Exception:
            pass
    return dst


def _scene_master_path(db: Session, project: Project, scene: Scene | None) -> Path | None:
    """该场景的统一场景母图（由场景结构图生成），同场景所有镜头都用它做环境参考。"""
    if scene is None or not scene.location:
        return None
    target = _name_norm(scene.location).replace("的", "")
    if not target:
        return None
    rows = db.execute(
        select(StoryAsset).where(
            StoryAsset.project_id == project.id,
            StoryAsset.type == "location",
            StoryAsset.status == "ready",
        )
    ).scalars().all()
    chosen: StoryAsset | None = None
    for a in rows:
        an = _name_norm(a.name).replace("的", "")
        if an and (an in target or target in an):
            chosen = a
            break
    if chosen is None:
        return None
    details = chosen.details or {}
    scene_data = details.get("scene") if isinstance(details.get("scene"), dict) else {}
    if _location_is_interior(chosen, [scene]):
        url = scene_data.get("master_interior") or scene_data.get("master") or (scene_data.get("views") or [None])[0] or chosen.image_url
    else:
        url = scene_data.get("master_exterior") or scene_data.get("master") or (scene_data.get("views") or [None])[0] or chosen.image_url
    if not url:
        return None
    try:
        return _abs_from_url(url)
    except Exception:
        return None


def _shot_interior_hint(shot: Shot, scene: Scene | None = None) -> bool | None:
    """从镜头描述里判断该镜头是室内还是室外（同一地点可能既有内景也有外景）。"""
    text = f"{shot.description or ''} {shot.image_prompt or ''}"
    low = text.lower()
    strong_ext = ("外景", "室外", "门外", "警局外", "仓库外", "客栈外", "药堂外", "店外", "屋外", "outside", "exterior")
    strong_int = ("夜间内", "内景", "室内", "警局内", "仓库内", "客栈内", "药堂内", "店内", "屋内", "房间内", "inside", "interior")
    if any(k in text or k in low for k in strong_ext):
        return False
    if any(k in text or k in low for k in strong_int):
        return True
    weak_ext = ("门口", "街头", "街道", "巷口", "街上", "雪地", "doorway", "street", "entrance")
    weak_int = ("大堂", "后堂", "柜台", "屋里", "room")
    if any(k in text or k in low for k in weak_ext):
        return False
    if any(k in text or k in low for k in weak_int):
        return True
    # 镜头文字没有明确内外景时，使用已被脚本校验过的场次内外景
    return _scene_is_interior(scene) if scene is not None else None


def _scene_master_info(
    db: Session,
    project: Project,
    scene: Scene | None,
    interior_override: bool | None = None,
) -> tuple[Path | None, bool | None]:
    """返回该场景的统一场景母图路径，以及它是室内(True)/室外(False)/未知(None)。"""
    if scene is None or not scene.location:
        return None, None
    target = _name_norm(scene.location).replace("的", "")
    if not target:
        return None, None
    rows = db.execute(
        select(StoryAsset).where(
            StoryAsset.project_id == project.id,
            StoryAsset.type == "location",
            StoryAsset.status == "ready",
        )
    ).scalars().all()
    chosen: StoryAsset | None = None
    for a in rows:
        an = _name_norm(a.name).replace("的", "")
        if an and (an in target or target in an):
            chosen = a
            break
    if chosen is None:
        return None, None
    interior = _location_is_interior(chosen, [scene]) if interior_override is None else bool(interior_override)
    details = chosen.details or {}
    scene_data = details.get("scene") if isinstance(details.get("scene"), dict) else {}
    if interior:
        url = scene_data.get("master_interior") or scene_data.get("master") or (scene_data.get("views") or [None])[0] or chosen.image_url
    else:
        url = scene_data.get("master_exterior") or scene_data.get("master") or (scene_data.get("views") or [None])[0] or chosen.image_url
    if not url:
        return None, interior
    try:
        return _abs_from_url(url), interior
    except Exception:
        return None, interior


def _character_outfit_ref_path(db: Session, project: Project, name: str) -> Path | None:
    """角色统一服装的单人参考图；镜头里所有该角色都用同一套衣服。"""
    if not name:
        return None
    asset = db.execute(
        select(StoryAsset).where(
            StoryAsset.project_id == project.id,
            StoryAsset.type == "character",
            StoryAsset.name == name,
        )
    ).scalars().first()
    if asset is None:
        return None
    details = asset.details or {}
    outfit = details.get("outfit") if isinstance(details.get("outfit"), dict) else {}
    url = outfit.get("ref")
    if not url:
        return None
    try:
        return _abs_from_url(url)
    except Exception:
        return None


async def _ensure_character_reference(
    db: Session,
    project: Project,
    shot: Shot,
    scene: Scene | None,
    runtime: dict[str, Any],
) -> tuple[Path | None, str]:
    """为单人镜头的主角生成/复用定妆照参考图（用于 IP-Adapter 锁定形象）。"""
    chars, names_found = _shot_character_names(db, project, shot)
    if not chars:
        return None, ""
    if len(names_found) != 1:
        # 多角色镜头只给一张脸做 IP-Adapter 会把所有人都变成同一张脸，宁可不锁脸，靠提示词保证性别/服装
        return None, ""
    best_name = names_found[0]
    character = next(c for c in chars if c.name == best_name)
    try:
        ref_path = await _character_ref_path(db, project, character, runtime)
        return ref_path, best_name
    except Exception:
        return None, ""


def _crop_grid_panel(src: Path, out_path: Path, index: int, cols: int = 2, rows: int = 2) -> Path:
    """从一张 2x2 多视角设定总图中裁出单格；裁图不增加出图成本。"""
    im = Image.open(src).convert("RGB")
    w, h = im.size
    cw, ch = max(1, w // cols), max(1, h // rows)
    col = index % cols
    row = index // cols
    panel = im.crop((col * cw, row * ch, (col + 1) * cw, (row + 1) * ch))
    panel.save(out_path)
    return out_path


def _compose_character_sheet(ref_path: Path, view_paths: list[Path], out_path: Path) -> None:
    """拼合角色三视图设定卡：左上角脸部特写 + 正/侧/背全身。"""
    face = Image.open(ref_path).convert("RGB")
    w, h = face.size
    side = min(w, h)
    left = (w - side) // 2
    top = max(0, int(h * 0.06))
    if top + side > h:
        top = h - side
    face = face.crop((left, top, left + side, top + side)).resize((480, 480))
    vh = 1024
    views = []
    if len(view_paths) == 1:
        # 单张横向三视图设定表（同一张图里已包含正面/四分之三/背面，人物与服装一致）
        im = Image.open(view_paths[0]).convert("RGB")
        vw = int(im.width * vh / im.height)
        views.append(im.resize((vw, vh)))
    else:
        for p in view_paths:
            im = Image.open(p).convert("RGB")
            vw = int(im.width * vh / im.height)
            views.append(im.resize((vw, vh)))
    gap = 8
    total_v = sum(v.width for v in views) + gap * max(0, len(views) - 1)
    canvas = Image.new("RGB", (480 + gap + total_v, vh), (238, 238, 236))
    canvas.paste(face, (0, 0))
    x = 480 + gap
    for v in views:
        canvas.paste(v, (x, 0))
        x += v.width + gap
    canvas.save(out_path, quality=88)


def _compose_grid4(view_paths: list[Path], out_path: Path, tile_w: int = 520, tile_h: int = 910) -> None:
    """拼合场景/道具四视图设定卡 2x2。"""
    gap = 8
    canvas = Image.new("RGB", (tile_w * 2 + gap, tile_h * 2 + gap), (238, 238, 236))
    for i, p in enumerate(view_paths[:4]):
        im = Image.open(p).convert("RGB")
        target_ratio = tile_w / tile_h
        im_ratio = im.width / im.height
        if im_ratio > target_ratio:
            nw = int(im.height * target_ratio)
            left = (im.width - nw) // 2
            im = im.crop((left, 0, left + nw, im.height))
        elif im_ratio < target_ratio:
            nh = int(im.width / target_ratio)
            top = (im.height - nh) // 2
            im = im.crop((0, top, im.width, top + nh))
        im = im.resize((tile_w, tile_h))
        canvas.paste(im, ((i % 2) * (tile_w + gap), (i // 2) * (tile_h + gap)))
    canvas.save(out_path, quality=88)


async def _asset_visual_desc(asset: StoryAsset, runtime: dict[str, Any], entity: Entity | None = None) -> str:
    if asset.type == "character" and entity is not None:
        return await _describe_character_in_english(entity, runtime)
    desc = (asset.description or "").strip() or asset.name
    try:
        llm = OllamaClient(
            runtime["llm_base_url"],
            runtime["llm_model"],
            runtime["embedding_model"],
            int(runtime.get("embedding_dim") or 1024),
        )
        out = await _llm_json_text(
            llm,
            "You are a translator. Translate Chinese to English for a 1930s Republic-era China period drama image prompt. "
            "Do not add Qing dynasty or ancient imperial style, do not add people unless described, no readable text. "
            'Output JSON like {"translation":"..."} only.',
            f"Convert into a short English visual design description of the object or setting itself (appearance, materials, colors, shapes, architecture; no people, no actions, no plot): {asset.name}，{desc}",
            field="translation",
            num_predict=200,
        )
        cleaned = _clean_english(out)
        if cleaned:
            return cleaned[:900]
    except Exception:
        pass
    if asset.type == "location":
        return f"a traditional Chinese building or shop in 1930s Republic-era China, faithful to {asset.name}"
    return f"a small old prop made of wood and iron in 1930s Republic-era China, faithful to {asset.name}"


async def _generate_location_structure(
    asset: StoryAsset,
    runtime: dict[str, Any],
    season: dict[str, Any],
    out_dir: Path,
    ckpt: str,
    en_desc: str,
    seed: int,
    interior: bool = False,
    progress_cb: ProgressCB = None,
) -> dict[str, Any]:
    """先生成场景结构：俯视平面图 + 三视图；后续场景画面必须以它为参考。"""
    env = (season.get("env_en") or "").strip()
    negative = (
        NEGATIVE
        + ", anime, illustration, cartoon, text, letters, words, labels, watermark, logo, "
        "people, person, human, figure, crowd"
    )
    space = "the interior of " if interior else ""
    top_prompt = (
        f"Architectural set design floor plan, top-down bird's-eye view of the layout of {space}{en_desc}, "
        f"1930s Republic-era China, {'' if interior else env + ','} show rooms, walls, doorways, courtyards, entrances and furniture placement, "
        "clean architectural drawing, muted realistic colors, no people, no readable text, no labels, no watermark"
    )
    if progress_cb:
        await progress_cb(0.08, f"生成场景结构 {asset.name}（俯视图）")
    top_data = await _sdxl_generate(
        runtime,
        prompt=top_prompt,
        width=1024,
        height=1024,
        seed=seed,
        ckpt=ckpt,
        negative=negative,
        label=f"场景结构俯视图 {asset.name}",
        filename_prefix=f"drama/asset_{asset.id}_structure_top",
    )
    top_path = out_dir / "structure_top.png"
    top_path.write_bytes(top_data)

    # 结构参考单图：单独生成一张「场景结构参考主图」，避免把多格拼图喂给 IP-Adapter 导致画面也变成拼图
    if interior:
        hero_prompt = (
            f"Wide interior architectural view of the main room of {en_desc}, 1930s Republic-era China, "
            "showing the space layout, wooden columns, windows, doors, wooden furniture and period architecture, "
            "warm indoor light, no snow indoors, no people, no readable text, realistic photography, 35mm film grain"
        )
    else:
        hero_prompt = (
            f"Wide establishing architectural view of {en_desc}, 1930s Republic-era China, {env}, "
            "showing the overall layout of the street, entrance and building, no people, no readable text, "
            "realistic photography, 35mm film grain"
        )
    if progress_cb:
        await progress_cb(0.2, f"生成场景结构 {asset.name}（结构参考主图）")
    hero_data = await _sdxl_generate(
        runtime,
        prompt=hero_prompt,
        width=1344,
        height=768,
        seed=seed + 23,
        ckpt=ckpt,
        negative=negative,
        label=f"场景结构参考 {asset.name}",
        filename_prefix=f"drama/asset_{asset.id}_structure_hero",
    )
    panel_path = out_dir / "structure_panel.png"
    panel_path.write_bytes(hero_data)

    # 三视图以结构参考主图为基准生成，保证是同一个空间
    if interior:
        three_prompt = (
            f"Interior set design turnaround sheet, three separate views side by side of the same interior space of {en_desc}, "
            f"1930s Republic-era China: left wide view of the main room, middle reverse angle view, right detail view, "
            "the same room as the reference image, furniture placement and layout in all three views, consistent architecture, materials and colors, "
            "warm indoor light, no snow indoors, no people, no readable text, no labels, no watermark, realistic architectural rendering, 35mm film grain"
        )
    else:
        three_prompt = (
            f"Set design turnaround sheet, three separate views side by side of the same location {en_desc}, "
            f"1930s Republic-era China, {env}: left front elevation view, middle side elevation view, right three-quarter bird's-eye view, "
            "the same building and layout as the reference image in all three views, consistent architecture, materials and colors, "
            "no people, no readable text, no labels, no watermark, realistic architectural rendering, 35mm film grain"
        )
    if progress_cb:
        await progress_cb(0.3, f"生成场景结构 {asset.name}（三视图）")
    three_data = await _sdxl_generate(
        runtime,
        prompt=three_prompt,
        width=1344,
        height=1024,
        seed=seed + 11,
        ckpt=ckpt,
        negative=negative,
        ref_path=panel_path,
        ipadapter_model="ip-adapter-plus_sdxl_vit-h.safetensors",
        ipadapter_weight=0.45,
        label=f"场景结构三视图 {asset.name}",
        filename_prefix=f"drama/asset_{asset.id}_structure_three",
    )
    three_path = out_dir / "structure_three.png"
    three_path.write_bytes(three_data)
    return {
        "top_path": top_path,
        "three_path": three_path,
        "panel_path": panel_path,
        "top_prompt": top_prompt,
        "three_prompt": three_prompt,
        "hero_prompt": hero_prompt,
        "visual_prompt": en_desc,
    }


def _asset_visual_hint(asset: StoryAsset) -> str:
    """给场景/道具生图补充具体可见元素，避免模型把药堂画成茶馆、把警局画成民居。"""
    name = asset.name or ""
    desc = asset.description or ""
    text = f"{name} {desc}"
    if asset.type == "location":
        if any(k in name for k in ("街道", "街上", "街头", "街口", "街边", "街对面", "巷口", "路边", "门前", "门口", "广场", "码头", "车站", "城外", "山道")):
            return (
                "exterior 1930s Chinese street/shopfront: wet stone paving, snow, wooden storefronts and hanging wooden signboards, "
                "a closed wooden pharmacy or inn facade if mentioned, vintage streetlamp; no modern cars, no modern shopfront, no readable text"
            )
        if any(k in name for k in ("客房", "卧室")):
            return (
                "private 1930s Chinese inn guest room: wooden bed with blue cloth bedding, small wooden table with oil lamp, "
                "paper-covered lattice window, simple stool; not the public inn hall"
            )
        if any(k in name for k in ("客栈", "旅店", "旅社")):
            return (
                "traditional 1930s Chinese inn hall: dark wooden tables and benches, blue cloth curtains, paper lanterns, "
                "wooden service counter with ceramic wine jars and bowls, charcoal brazier; no modern furniture or Western restaurant tables"
            )
        if any(k in name for k in ("警局", "警署", "警察")):
            return (
                "1930s Chinese police station interior: wooden desk with case files, a dark police cap and badge, iron-barred window, "
                "wooden bench, coat rack, filing cabinet, cold winter light; no beds, no residential home furniture"
            )
        if any(k in name for k in ("仓库", "库房")):
            return (
                "dusty old warehouse interior: tall wooden shelves, stacked crates, burlap sacks, cobwebs, a small high broken window "
                "with pale winter light, scattered old ledgers; no tidy study or modern shelving"
            )
        if any(k in text for k in ("药堂", "药铺", "医馆", "济生堂", "祈安堂", "医院", "诊所")):
            return (
                "Chinese medicine hall: rows of small wooden herb drawers, long wooden dispensing counter, hanging dried herbs, "
                "bronze scale, ceramic medicine jars, paper prescriptions, wooden stools; absolutely no dining tables, no tea-house furniture"
            )
        if any(k in name for k in ("街", "巷", "路", "桥", "城外", "码头", "车站")):
            return (
                "exterior 1930s Chinese street or alley: stone paving, snow, wooden storefronts and hanging wooden signboards, "
                "vintage streetlamp; no modern buildings, no modern cars, no readable text"
            )
        return ""
    if asset.type == "prop":
        if any(k in name for k in ("钥匙",)):
            return "one old brass key on a dark wooden table, simple round bow and old bit; no cabinet, no drawers, no other keys"
        if any(k in name for k in ("照片",)):
            return (
                "one yellowed old photograph lying flat on a wooden table, showing two men in 1930s Chinese robes; "
                "no real people outside the photograph, no modern frame, no watermark"
            )
        if any(k in name for k in ("铜印", "印章")):
            return (
                "one square old bronze seal on a dark wooden table, carved seal face visible, worn patina; "
                "no other objects, no modern office stamp"
            )
        if any(k in name for k in ("铜牌",)):
            return (
                "one rectangular scorched bronze plaque with blackened burnt edges and hanging cord on a wooden table; "
                "old 1930s Chinese period, no modern sign"
            )
        if any(k in name for k in ("账册", "账本", "账簿")):
            return (
                "one old blue cloth-bound Chinese ledger, slightly open, aged yellow paper pages with a small red seal stamp and faint pencil handwriting; "
                "no modern book, no sticky notes"
            )
        if any(k in name for k in ("回春丹", "药瓶", "丹药")):
            return (
                "one small old glass medicine bottle with a red paper label and cork, tied with twine, plus a paper medicine packet; "
                "1930s Chinese pharmacy object, no modern plastic bottle"
            )
        if any(k in name for k in ("铁盒", "铁盒子")):
            return (
                "one old open rusty iron box on a wooden table, containing a faded paper scrap, a small bronze seal and a yellowed photograph; "
                "no other boxes, no people"
            )
        if any(k in name for k in ("药方", "残方", "纸")):
            return "one torn yellowed old paper prescription with faded ink marks on a wooden table; no people, no modern paper"
        if any(k in name for k in ("茶盏", "茶碗", "茶杯")):
            return "one small pale celadon ceramic teacup on a wooden table, 1930s Chinese period, no modern cup"
        if any(k in name for k in ("帕子", "手帕")):
            return "one simple dark cotton handkerchief on a wooden table, old 1930s Chinese period, no modern packaging"
    return ""


def _link_generated_asset(db: Session, project: Project, asset: StoryAsset) -> None:
    """素材图生成完成后，立即把图片挂到 PostgreSQL（Entity.attributes）与 Neo4j。"""
    try:
        from .assets_service import link_assets_to_stores

        link_assets_to_stores(db, project, asset_ids=[asset.id])
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass


async def generate_asset_sheet(
    asset_id: str,
    runtime: dict[str, Any],
    progress_cb: ProgressCB = None,
    force: bool = False,
) -> dict[str, Any]:
    """生成一个素材设定卡：角色底模/服装各一张 2x2 四视图；场景/道具各一张 2x2 多视角总图。"""
    settings = get_settings()
    settings.ensure_dirs()
    db = SessionLocal()
    try:
        asset = db.get(StoryAsset, asset_id)
        if asset is None:
            raise ValueError("素材不存在")
        project = db.get(Project, asset.project_id)
        if project is None:
            raise ValueError("项目不存在")
        if asset.status == "ready" and asset.image_url and not force:
            return {"asset_id": asset.id, "image_url": asset.image_url, "status": "ready"}
        asset.status = "generating"
        db.commit()
        season = season_context(db, project)
        ckpt = runtime.get("image_ckpt") or "RealVisXL_V4.0.safetensors"
        out_dir = settings.media_path / project.id / "assets" / asset.id
        out_dir.mkdir(parents=True, exist_ok=True)
        entity = db.get(Entity, asset.entity_id) if asset.entity_id else None
        base_seed = int(hashlib.md5(asset.name.encode("utf-8")).hexdigest()[:8], 16) % (2**31 - 1)

        if asset.type == "character":
            if entity is None:
                ents = db.execute(
                    select(Entity).where(Entity.novel_id == project.novel_id, Entity.type == "character")
                ).scalars().all()
                entity = next(
                    (e for e in ents if e.name == asset.name or asset.name in e.name or e.name in asset.name),
                    None,
                )
            if entity is None:
                raise ValueError(f"角色「{asset.name}」在知识库中没有对应实体")
            ref_path, base_look, _ref_cache_key = _character_ref_cache_info(db, project, entity, runtime)
            existing_ref = ref_path if ref_path.exists() else None
            season_key = season.get("season", "winter")
            outfit_look = appearance_prompt_en(entity, season_key, include_clothing=True) or base_look
            season_en = (season.get("en") or "").strip()
            gender = _gender_prefix(entity)
            female = _is_female_character(entity)
            attempt = int((asset.details or {}).get("attempt", 0)) + 1
            seed = base_seed + attempt * 7919
            same_gender = "women" if female else "men"
            opposite = ", man, male" if female else ", woman, female, girl"
            outfit_name = "冬季常服" if season_key == "winter" else ("夏季常服" if season_key == "summer" else "常服")

            # 1) 人物底模：只穿白色贴身底衫/及膝底裤，不带任何外衣、鞋帽、配饰，专门用来锁脸和身体
            glasses_clause = _glasses_clause(entity)
            base_prompt = (
                "Character base model reference sheet, one single image in a clean 2x2 grid, four equal panels of the same person: "
                "top-left face close-up, top-right front full-body view, bottom-left side full-body view, bottom-right back full-body view; "
                f"1930s Republic-era China, {gender}, {base_look}{glasses_clause}, wearing only a plain white fitted sleeveless undershirt "
                "and plain white knee-length shorts, barefoot, no headwear, no footwear, no jacket, no coat, no hat, no scarf, no shoes, no accessories; "
                f"same face and same body in all four panels, all figures are {same_gender}, "
                "ARRI 65mm cinematic character design reference, natural skin texture with visible pores and fine lines, "
                "clear facial bone structure, eye shape, nose and jawline, no plastic smoothing; "
                "plain light grey studio background, soft even lighting, 85mm portrait look in the face panel, realistic photography, full body head to toe in the three body panels, "
                "same person, consistent face, no text labels, no watermark, no anime, no illustration"
            )
            base_negative = (
                NEGATIVE
                + ", nude, naked, lingerie, revealing clothing, sexualized, outerwear, jacket, coat, hat, headwear, cap, scarf, shoes, sandals, slippers, socks, glasses, accessories"
                + opposite
                + ", missing panel, more than four panels, different people, extra limbs, extra heads, anime, illustration, text labels"
            )
            if progress_cb:
                await progress_cb(0.25, f"生成角色底模 {asset.name}（人脸+正/侧/背，一张图）")
            data = await _sdxl_generate(
                runtime,
                prompt=base_prompt,
                width=1536,
                height=1536,
                seed=seed,
                ckpt=ckpt,
                negative=base_negative,
                ref_path=existing_ref,
                ipadapter_model="ip-adapter-plus-face_sdxl_vit-h.safetensors",
                ipadapter_weight=0.45,
                label=f"角色底模 {asset.name}（四视图一张图）",
                filename_prefix=f"drama/asset_{asset.id}_base",
            )
            base_sheet_path = out_dir / "character_base_sheet.png"
            base_sheet_path.write_bytes(data)
            if existing_ref is None:
                # 不单独出人脸图：从底模总图左上角裁出脸部，作为后续镜头/服装的身份参考。
                _crop_grid_panel(base_sheet_path, ref_path, 0)
            base_face_path = ref_path if ref_path.exists() else base_sheet_path

            # 2) 服装单独生成：全片只认这一套常服，镜头图都用这套描述和参考图
            outfit_negative = (
                NEGATIVE
                + ((", " + season["negative"]) if season.get("negative") else "")
                + opposite
                + ", overalls, jumpsuit, jeans, white t-shirt, modern casual clothes, "
                "missing panel, more than four panels, anime, illustration, text labels, "
                "different people, different clothes, mismatched outfits, extra limbs, extra heads"
            )
            low = outfit_look.lower()
            if "uniform" in low:
                outfit_emphasis = (
                    "The outfit is a dark navy 1930s Chinese police uniform with a peaked cap; "
                    "not a modern suit, not casual clothes. "
                )
            elif "long gown" in low or "robe" in low or "changshan" in low:
                outfit_emphasis = (
                    "The outer garment is a long ankle-length Chinese padded cotton robe (changshan); "
                    "not overalls, not jeans, not a modern white shirt. "
                )
            else:
                outfit_emphasis = (
                    "The outfit is a long 1930s padded winter coat over a long dark skirt, with dark boots and a scarf; "
                    "not a short skirt, not a blouse, not modern clothes. "
                )

            # 2) 人物服装：一张 2x2 四视图（人脸+正/侧/背）搞定，不再先生成单人服装参考再逐张拼。
            outfit_prompt = (
                "Character costume reference sheet, one single image in a clean 2x2 grid, four equal panels of the same person: "
                "top-left face close-up, top-right front full-body view, bottom-left side full-body view, bottom-right back full-body view; "
                f"1930s Republic-era China, {gender}, {outfit_look}{glasses_clause}; {outfit_emphasis}"
                "same face, same clothes, same person in all four panels, full body head to toe in the three body panels, "
                "ARRI 65mm cinematic costume reference, real fabric weave, stitching, wrinkles and wear, natural skin texture, "
                "plain light grey studio background, soft even lighting, realistic photography, "
                "no text labels, no watermark, no anime, no illustration"
            )
            if progress_cb:
                await progress_cb(0.65, f"生成角色服装 {asset.name}（人脸+正/侧/背，一张图）")
            data = await _sdxl_generate(
                runtime,
                prompt=outfit_prompt,
                width=1536,
                height=1536,
                seed=seed + 13,
                ckpt=ckpt,
                negative=outfit_negative,
                ref_path=base_face_path,
                ipadapter_model="ip-adapter-plus-face_sdxl_vit-h.safetensors",
                ipadapter_weight=0.55,
                label=f"角色服装 {asset.name}（四视图一张图）",
                filename_prefix=f"drama/asset_{asset.id}_outfit",
            )
            outfit_sheet_path = out_dir / "character_outfit_sheet.png"
            outfit_sheet_path.write_bytes(data)
            outfit_views: list[Path] = []
            for panel_idx, vname in ((1, "front"), (2, "side"), (3, "back")):
                vp = out_dir / f"character_outfit_{vname}.png"
                _crop_grid_panel(outfit_sheet_path, vp, panel_idx)
                outfit_views.append(vp)
            outfit_ref = out_dir / "character_outfit_ref.png"
            _crop_grid_panel(outfit_sheet_path, outfit_ref, 1)

            face_url = _media_url(base_face_path)
            base_url = _media_url(base_sheet_path)
            outfit_sheet_url = _media_url(outfit_sheet_path)
            asset.image_url = base_url
            asset.details = {
                **(asset.details or {}),
                "sheet": base_url,
                "views": [base_url],
                "turnaround": base_url,
                "face_ref": face_url,
                "base": {
                    "sheet": base_url,
                    "turnaround": base_url,
                    "prompt": base_prompt,
                    "note": "一张 2x2 四视图：人脸+正/侧/背；白色贴身底衫+底裤中性底模",
                },
                "outfit": {
                    "name": outfit_name,
                    "sheet": outfit_sheet_url,
                    "views": [_media_url(p) for p in outfit_views],
                    "ref": _media_url(outfit_ref),
                    "prompt": outfit_prompt,
                    "ref_prompt": outfit_prompt,
                    "season": season_key,
                    "note": "一张 2x2 四视图：人脸+正/侧/背；全片统一常服",
                },
                "season": season.get("season", "unknown"),
            }
            asset.prompt = base_prompt
            asset.status = "ready"
            db.commit()
            _link_generated_asset(db, project, asset)
            if progress_cb:
                await progress_cb(1.0, f"角色底模/服装完成：{asset.name}")
            return {
                "asset_id": asset.id,
                "image_url": asset.image_url,
                "outfit": outfit_sheet_url,
                "status": "ready",
            }

        # 场景 / 道具
        en_desc = (asset.prompt or "").strip()
        if not en_desc or CJK_RE.search(en_desc) or len(en_desc) < 20:
            en_desc = await _asset_visual_desc(asset, runtime, entity)
        visual_hint = _asset_visual_hint(asset)
        if visual_hint and visual_hint not in en_desc:
            en_desc = f"{en_desc}. {visual_hint}"
        has_interior = False
        structure_info: dict[str, Any] = {}
        env = season.get("env_en") or ""
        if asset.type == "location":
            # 判断该场景在本项目里是室内还是室外（同一个地点可能既有内景也有外景）
            related_scenes: list[Scene] = []
            try:
                all_scenes = db.execute(select(Scene).where(Scene.project_id == project.id)).scalars().all()
                an = _name_norm(asset.name).replace("的", "")
                for sc in all_scenes:
                    sn = _name_norm(sc.location).replace("的", "")
                    if an and sn and (an in sn or sn in an):
                        related_scenes.append(sc)
            except Exception:
                related_scenes = []
            has_interior = _location_is_interior(asset, related_scenes)
            if has_interior:
                sheet_prompt = (
                    "Scene design reference sheet, one single image in a clean 2x2 grid, four equal panels of the same location: "
                    f"top-left wide interior master of {en_desc}, 1930s Republic-era China, showing the space layout, wooden furniture and period architecture, warm indoor light, no snow indoors; "
                    f"top-right reverse angle of the same interior, same furniture and layout, warm indoor light; "
                    f"bottom-left exterior entrance of the same location, 1930s Republic-era China, {env}, no readable signs; "
                    f"bottom-right top-down architectural floor plan of the same interior, showing room doors, furniture and layout; "
                    "all panels share the same architecture, materials, colors and layout, clear spatial structure and foreground/midground/background hierarchy, lived-in traces and functional set dressing, no people, no readable text, no labels, "
                    "cinematic film still, photorealistic, ARRI 65mm IMAX texture, 65mm film grain, golden hour or cool moonlight, no watermark"
                )
            else:
                sheet_prompt = (
                    "Scene design reference sheet, one single image in a clean 2x2 grid, four equal panels of the same exterior location: "
                    f"top-left wide establishing view of {en_desc}, 1930s Republic-era China, {env}; "
                    f"top-right alternate angle of the same place {en_desc}, same buildings and street layout; "
                    f"bottom-left entrance or detail view of the same place {en_desc}, 1930s period architecture; "
                    f"bottom-right top-down site plan of the same place, showing building footprint, entrance and street; "
                    "all panels share the same architecture, materials, colors and layout, clear spatial structure and foreground/midground/background hierarchy, lived-in traces and functional set dressing, no people, no readable signs or labels, "
                    "cinematic film still, photorealistic, ARRI 65mm IMAX texture, 65mm film grain, golden hour or cool moonlight, no watermark"
                )
        else:
            sheet_prompt = (
                "Prop design reference sheet, one single image in a clean 2x2 grid, four equal panels of the same object: "
                f"top-left front view of {en_desc}, centered on a plain light grey studio background, studio product photography, soft even lighting; "
                f"top-right side view of the same object {en_desc}, same material and color; "
                f"bottom-left back view of the same object {en_desc}; "
                f"bottom-right close-up detail of texture and material of the same object {en_desc}, warm natural light; "
                "same object, consistent shape, material, size and color in all four panels, clear functional logic, readable scale and construction, material grain, edge wear and use traces consistent with its owner and period, studio/period film lighting, realistic photography, ARRI 65mm IMAX texture, "
                "1930s Republic-era China period, no people, no readable text, no labels, no watermark"
            )
        negative = (
            NEGATIVE
            + ((", " + season["negative"]) if (season.get("negative") and asset.type == "location") else "")
            + ", anime, illustration, text, letters, watermark, labels, people, person, human, figure, crowd"
        )
        if progress_cb:
            await progress_cb(
                0.2 if asset.type == "location" else 0.1,
                f"生成{'场景' if asset.type == 'location' else '道具'}设定图 {asset.name}（多视角一张图）",
            )
        data = await _sdxl_generate(
            runtime,
            prompt=sheet_prompt,
            width=1536,
            height=1536,
            seed=base_seed,
            ckpt=ckpt,
            negative=negative,
            label=f"素材设定图 {asset.name}（多视角一张图）",
            filename_prefix=f"drama/asset_{asset.id}_sheet",
        )
        sheet_path = out_dir / f"{asset.type}_sheet.png"
        sheet_path.write_bytes(data)
        view_paths: list[Path] = []
        for panel_idx in range(4):
            vp = out_dir / f"{asset.type}_{panel_idx}.png"
            _crop_grid_panel(sheet_path, vp, panel_idx)
            view_paths.append(vp)
        details_extra: dict[str, Any] = {}
        if asset.type == "location":
            structure_info = {
                "top_path": view_paths[3],
                "three_path": sheet_path,
                "panel_path": view_paths[0],
                "hero_prompt": sheet_prompt,
                "top_prompt": sheet_prompt,
                "three_prompt": sheet_prompt,
                "visual_prompt": en_desc,
            }
            details_extra["structure"] = {
                "top": _media_url(structure_info["top_path"]),
                "three_view": _media_url(structure_info["three_path"]),
                "panel": _media_url(structure_info["panel_path"]),
                "hero_prompt": structure_info.get("hero_prompt", ""),
                "top_prompt": structure_info["top_prompt"],
                "three_prompt": structure_info["three_prompt"],
                "visual_prompt": en_desc,
                "interior": bool(has_interior),
                "season": season.get("season", "unknown"),
            }
            details_extra["scene"] = {
                "sheet": _media_url(sheet_path),
                "views": [_media_url(p) for p in view_paths],
                "master": _media_url(view_paths[0]),
                "master_interior": _media_url(view_paths[0]) if has_interior else "",
                "master_exterior": _media_url(view_paths[2]) if has_interior else _media_url(view_paths[0]),
                "prompt": en_desc,
                "season": season.get("season", "unknown"),
            }
        asset.image_url = _media_url(sheet_path)
        asset.details = {
            **(asset.details or {}),
            "sheet": _media_url(sheet_path),
            "views": [_media_url(p) for p in view_paths],
            "season": season.get("season", "unknown"),
            **details_extra,
        }
        asset.prompt = en_desc
        asset.status = "ready"
        db.commit()
        _link_generated_asset(db, project, asset)
        if progress_cb:
            await progress_cb(1.0, f"素材设定图完成：{asset.name}")
        return {"asset_id": asset.id, "image_url": asset.image_url, "status": "ready"}
    except Exception as exc:  # noqa: BLE001
        try:
            asset = db.get(StoryAsset, asset_id)
            if asset is not None:
                asset.status = "failed"
                asset.details = {**(asset.details or {}), "error": str(exc)[:500]}
                db.commit()
        except Exception:
            db.rollback()
        raise
    finally:
        db.close()


async def generate_project_assets(
    project_id: str,
    runtime: dict[str, Any],
    options: dict[str, Any] | None = None,
    progress_cb: ProgressCB = None,
) -> dict[str, Any]:
    options = options or {}
    force = bool(options.get("force"))
    asset_ids = options.get("asset_ids")
    types = options.get("types")
    db = SessionLocal()
    try:
        rows = db.execute(select(StoryAsset).where(StoryAsset.project_id == project_id)).scalars().all()
        selected = []
        for a in rows:
            if asset_ids and a.id not in asset_ids:
                continue
            if types and a.type not in types:
                continue
            if a.status == "ready" and a.image_url and not force:
                continue
            selected.append((a.id, a.name, a.type))
    finally:
        db.close()
    results = []
    n = len(selected)
    for i, (aid, name, _type) in enumerate(selected):
        if progress_cb:
            await progress_cb(i / max(1, n), f"生成素材 {i + 1}/{n}：{name}")
        try:
            res = await generate_asset_sheet(aid, runtime, force=force)
            results.append({"ok": True, **res})
        except Exception as exc:  # noqa: BLE001
            results.append({"ok": False, "asset_id": aid, "name": name, "error": str(exc)[:300]})
    if progress_cb:
        await progress_cb(1.0, "素材生成完成")
    return {
        "generated": sum(1 for r in results if r.get("ok")),
        "failed": sum(1 for r in results if not r.get("ok")),
        "results": results,
    }


async def generate_shot_image(shot_id: str, runtime: dict[str, Any], progress_cb: ProgressCB = None) -> dict[str, Any]:
    db = SessionLocal()
    try:
        shot = db.get(Shot, shot_id)
        if shot is None:
            raise ValueError("镜头不存在")
        project = db.get(Project, shot.project_id)
        if project is None:
            raise ValueError("项目不存在")
        scene = db.get(Scene, shot.scene_id)
        width, height = _image_dims(project)
        prompt = await _english_image_prompt(shot, project, scene, runtime)
        season = season_context(db, project, scene)
        has_people = _shot_has_people(shot)
        if has_people and season.get("en") and season["en"].lower()[:30] not in prompt.lower():
            prompt = f"{prompt}, {season['en']}"
        # 给本镜头出现的角色补上「样貌系统」里的造型描述：周掌柜(客栈掌柜/微胖/花白头发/围裙) vs 巡长(警察/瘦削方脸/警服)
        chars: list[Entity] = []
        names_found: list[str] = []
        try:
            chars, names_found = _shot_character_names(db, project, shot)
            if has_people and names_found:
                season_key = season.get("season", "winter")
                looks: list[str] = []
                for nm in names_found[:4]:
                    ent = next((c for c in chars if c.name == nm), None)
                    if ent is not None:
                        look = appearance_prompt_en(ent, season_key, include_clothing=True)
                        if look:
                            looks.append(f"{nm}: {look}")
                if looks:
                    prompt = f"{prompt}. Character appearance: " + " | ".join(looks)
        except Exception:
            pass
        if has_people:
            prompt = f"{prompt}, natural hands with five fingers, anatomically correct, no extra limbs"
        negative = NEGATIVE + ((", " + season["negative"]) if (has_people and season.get("negative")) else "")
        if not has_people:
            # 纯道具/特写镜头不要被“服装/人物”之类的词带出人像
            prompt = f"{prompt}, no people, no hands, no faces"
            negative = f"{negative}, person, people, woman, man, girl, boy, face, hands, portrait, figure"
        seed = random.randint(1, 2**31 - 1)
        ckpt = runtime.get("image_ckpt") or "RealVisXL_V4.0.safetensors"
        ref_path: Path | None = None
        ref_name = ""
        ip_model = "ip-adapter-plus-face_sdxl_vit-h.safetensors"
        ip_weight = 0.55
        scene_ref: Path | None = None
        scene_interior: bool | None = None
        try:
            ref_path, ref_name = (await _ensure_character_reference(db, project, shot, scene, runtime)) if has_people else (None, "")
        except Exception:
            ref_path, ref_name = None, ""
        # 单人镜头优先用「底模+统一服装」的单人参考图（同时锁脸+锁衣服）；多角色同框继续靠提示词
        if has_people and ref_name:
            outfit_ref = _character_outfit_ref_path(db, project, ref_name)
            if outfit_ref is not None:
                ref_path = outfit_ref
                ip_model = "ip-adapter-plus_sdxl_vit-h.safetensors"
                ip_weight = 0.45
        if has_people:
            try:
                scene_ref, scene_interior = _scene_master_info(
                    db, project, scene, interior_override=_shot_interior_hint(shot, scene)
                )
            except Exception:
                scene_ref, scene_interior = None, None
            if scene_ref is not None:
                # 用文字再强调一次：画面必须和场景母图是同一个空间
                if scene_interior is True:
                    prompt = f"{prompt}, the scene is inside the same interior room as the reference image, same wooden architecture, furniture and lighting"
                elif scene_interior is False:
                    prompt = f"{prompt}, the scene is on the same exterior street or courtyard as the reference image, same buildings and weather"
        prop_refs = _shot_prop_assets(db, project, shot)
        provider = str(runtime.get("image_provider") or "ark").strip().lower()
        ark_refs: list[Path] = []
        if provider in ("ark", "midjourney", "mj"):
            # 多参考图：人物（统一服装）→ 道具 → 场景母图；道具特写镜头至少带入道具参考
            char_mapped: list[tuple[str, Path]] = []
            if has_people:
                for nm in names_found[:4]:
                    p = _character_outfit_ref_path(db, project, nm)
                    if p is not None and all(p != q for _n, q in char_mapped):
                        char_mapped.append((nm, p))
                if not char_mapped and ref_path is not None:
                    char_mapped.append((ref_name or "角色", ref_path))
            ref_entries: list[tuple[str, Path]] = []
            for nm, p in char_mapped:
                if all(p != q for _label, q in ref_entries):
                    ref_entries.append((f"角色「{nm}」", p))
            prop_names: list[str] = []
            for nm, p in prop_refs:
                if all(p != q for _label, q in ref_entries):
                    ref_entries.append((f"道具「{nm}」", p))
                    prop_names.append(nm)
            if has_people and scene_ref is not None and all(scene_ref != q for _label, q in ref_entries):
                ref_entries.append((f"场景「{(scene.location if scene else '') or ''}」", scene_ref))
            ark_refs = [p for _label, p in ref_entries]
            if ref_entries and provider in ("ark", "midjourney", "mj"):
                if provider == "ark":
                    pieces = [f"参考图{i}是{label}" for i, (label, _p) in enumerate(ref_entries, start=1)]
                    constraints = []
                    if char_mapped:
                        constraints.append("严格保持参考图中人物的长相、年龄、发型和服装")
                    if prop_names:
                        constraints.append("严格保持参考图中道具的外形、材质、颜色和关键细节")
                    if has_people and scene_ref is not None:
                        constraints.append("保持参考场景的空间结构、家具陈设和光线基调一致")
                    tail = "；".join(constraints) if constraints else "以参考图为准"
                    prompt = (
                        f"{prompt}。{'，'.join(pieces)}；{tail}；"
                        + ("画面中不要出现多余的陌生人。" if has_people else "画面中不要出现人物。")
                    )
                else:
                    # Midjourney 对英文 prompt 更稳定；参考图按顺序作为 image prompt 垫图。
                    parts = []
                    if char_mapped:
                        parts.append(
                            "Keep the same faces, ages, hairstyles, identities and costumes as the character reference images"
                        )
                    if prop_names:
                        parts.append("Keep the same shape, material, color and details of the props in the reference images")
                    if has_people and scene_ref is not None:
                        parts.append("Keep the same location layout, set dressing and lighting as the scene reference image")
                    if has_people:
                        parts.append("Do not add any extra strangers")
                    prompt = prompt.rstrip("。") + ". " + "; ".join(parts) + "." if parts else prompt
        if progress_cb:
            extras = []
            if ref_name:
                extras.append(f"角色参考：{ref_name}")
            if prop_refs:
                extras.append("道具参考：" + "、".join(n for n, _p in prop_refs))
            if scene_ref is not None:
                extras.append("场景结构参考")
            if provider == "ark":
                engine = f"Seedream（{runtime.get('seedream_model') or 'ark'}）"
            elif provider in ("midjourney", "mj"):
                engine = midjourney_model(runtime)
            else:
                engine = "SDXL"
            await progress_cb(0.15, f"{engine} 生成分镜图…" + (f"（{'，'.join(extras)}）" if extras else ""))
        data = await _sdxl_generate(
            runtime,
            prompt=prompt,
            width=width,
            height=height,
            seed=seed,
            ckpt=ckpt,
            negative=negative,
            ref_path=ref_path,
            ref_path_2=scene_ref,
            ark_refs=ark_refs,
            ipadapter_model=ip_model,
            ipadapter_weight=ip_weight,
            ipadapter_model_2="ip-adapter-plus_sdxl_vit-h.safetensors",
            ipadapter_weight_2=0.5,
            label=(
                "Seedream 出图"
                if provider == "ark"
                else ("Midjourney 出图" if provider in ("midjourney", "mj") else "SDXL 出图")
            ),
            filename_prefix=f"drama/img_{shot.id}",
            progress_cb=progress_cb,
        )
        d = _shot_dir(project.id, shot.episode_id, shot.id)
        path = d / f"shot_{shot.no:02d}.png"
        path.write_bytes(data)
        shot.image_url = _media_url(path)
        shot.end_image_url = ""
        if shot.status in ("待生成", "失败", "已出图"):
            shot.status = "已出图"
        _add_asset(
            db,
            project_id=project.id,
            episode_id=shot.episode_id,
            shot_id=shot.id,
            kind="image",
            path=path,
            mime="image/png",
            meta={
                "prompt": prompt,
                "seed": seed,
                "width": width,
                "height": height,
                "image_provider": provider,
                "image_model": (
                    midjourney_model(runtime)
                    if provider in ("midjourney", "mj")
                    else (runtime.get("seedream_model") if provider == "ark" else runtime.get("image_ckpt") or "SDXL")
                ),
                "character_reference": ref_name,
                "reference_used": bool(ref_path),
                "ark_reference_count": len(ark_refs),
                "scene_reference": _media_url(scene_ref) if scene_ref is not None else "",
                "scene_reference_used": scene_ref is not None,
                "season": season.get("season", "unknown"),
            },
        )
        db.commit()
        if progress_cb:
            await progress_cb(1.0, "分镜图完成")
        return {"shot_id": shot.id, "image_url": shot.image_url}
    finally:
        db.close()


# ---------------- 2. 图生视频（即梦视频 3.0 / Wan2.2） ----------------
async def _generate_jimeng_tail_frame(
    db: Session,
    project: Project,
    shot: Shot,
    scene: Scene | None,
    runtime: dict[str, Any],
    first_path: Path,
    progress_cb: ProgressCB = None,
    *,
    force: bool = False,
) -> tuple[Path, bool]:
    """生成「结尾画面」：以镜头首帧为参考，保持人物/服装/场景/机位，只推进到动作结束状态。"""
    tail_path = _shot_dir(project.id, shot.episode_id, shot.id) / f"tail_{shot.no:02d}.png"
    try:
        if not force and tail_path.exists() and tail_path.stat().st_mtime >= first_path.stat().st_mtime:
            return tail_path, True
    except Exception:
        pass
    try:
        # 尾帧是对首帧的“动作推进”，只写结束状态，不要重新铺陈整场。
        action = (shot.description or shot.video_prompt or "").strip().strip("。")[:600]
        tail_state = ""
        m = re.search(
            r"(?:尾帧(?:构图)?|落幅)[:：]\s*([^\n]{1,300})", shot.video_prompt or ""
        )
        if m:
            tail_state = m.group(1).strip().strip("。")[:300]
        ending = tail_state or action
        dialogue = (shot.dialogue or "").strip().replace("\n", " / ")[:280]
        tail_prompt = (
            "Edit this exact reference image into the FINAL frame of the same shot, after the shot's action "
            "has been carried out. Keep exactly the same camera angle, framing, composition, background, "
            "lighting, characters, faces and costumes; only advance the characters' pose, expression, gaze "
            "and prop positions from the opening moment to the ending moment. "
            f"Ending moment: {ending}. "
            + (f"Last spoken line: {dialogue}. " if dialogue else "")
            + "Do not re-stage or change the location; do not keep the opening pose unchanged; do not add "
            "people; no subtitles, no readable text, no labels or writing on bowls or props, no watermark."
        )
        if progress_cb:
            await progress_cb(0.04, "生成镜头尾帧（动作完成后的结尾画面）…")
        width, height = _image_dims(project)
        data = await _sdxl_generate(
            runtime,
            prompt=tail_prompt,
            width=width,
            height=height,
            seed=random.randint(1, 2**31 - 1),
            ckpt=runtime.get("image_ckpt") or "RealVisXL_V4.0.safetensors",
            negative=None,
            ref_path=first_path,
            label="镜头尾帧",
            filename_prefix=f"drama/tail_{shot.id}",
            progress_cb=progress_cb,
        )
        tail_path.write_bytes(data)
        return tail_path, True
    except Exception:
        return first_path, False


async def generate_shot_end_frame(
    shot_id: str, runtime: dict[str, Any], progress_cb: ProgressCB = None
) -> dict[str, Any]:
    """为单个分镜生成尾帧，并写回 Shot.end_image_url。"""
    db = SessionLocal()
    try:
        shot = db.get(Shot, shot_id)
        if shot is None:
            raise ValueError("镜头不存在")
        project = db.get(Project, shot.project_id)
        if project is None:
            raise ValueError("项目不存在")
        if not shot.image_url:
            raise ValueError("请先生成该镜头的首帧")
        scene = db.get(Scene, shot.scene_id)
        first_path = _abs_from_url(shot.image_url)
        if not first_path.exists():
            raise ValueError("镜头首帧文件不存在")
        tail_path, ok = await _generate_jimeng_tail_frame(
            db, project, shot, scene, runtime, first_path, progress_cb, force=True
        )
        if not ok or not tail_path.exists():
            raise ValueError("尾帧生成失败")
        shot.end_image_url = _media_url(tail_path)
        _add_asset(
            db,
            project_id=project.id,
            episode_id=shot.episode_id,
            shot_id=shot.id,
            kind="end_image",
            path=tail_path,
            mime="image/png",
            meta={"first_frame": shot.image_url, "source": "first_frame_tail"},
        )
        db.commit()
        if progress_cb:
            await progress_cb(1.0, "镜头尾帧完成")
        return {"shot_id": shot.id, "end_image_url": shot.end_image_url}
    finally:
        db.close()


def _camera_bits(shot: Shot) -> str:
    bits = [str(x) for x in (shot.size, shot.angle, shot.movement) if x]
    return "，".join(bits)


def _is_detailed_shot_prompt(text: str) -> bool:
    return all(label in str(text or "") for label in ("场景环境", "镜头设计", "可见动作", "光影布光"))


def _shot_dialogue_items(shot: Shot) -> list[dict[str, str]]:
    return parse_dialogue_text(shot.dialogue)


def _shot_has_voiceover(shot: Shot) -> bool:
    return any(item.get("kind") != "spoken" for item in _shot_dialogue_items(shot))


def _public_voice_url(asset: StoryAsset) -> str:
    voice = (asset.details or {}).get("voice") if isinstance((asset.details or {}).get("voice"), dict) else {}
    if voice.get("status") != "ready":
        return ""
    for key in ("request_url", "source_url", "sample_url"):
        url = str(voice.get(key) or "").strip()
        if url.startswith("http://") or url.startswith("https://"):
            return url
    return ""


async def _voice_audio_refs(
    db: Session, project: Project, speakers: list[str]
) -> list[dict[str, str]]:
    """按说话顺序给真实角色分配参考音频（角色音色样本，供 HappyWan audioUrls 使用）。"""
    rows = db.execute(
        select(StoryAsset).where(StoryAsset.project_id == project.id, StoryAsset.type == "character")
    ).scalars().all()
    by_name = {_name_norm(a.name): a for a in rows if a.name}
    out: list[dict[str, str]] = []
    seen: set[str] = set()
    for name in speakers:
        key = _name_norm(name)
        if not key or key in seen or key in ("画外音", "旁白", "解说"):
            continue
        seen.add(key)
        asset = by_name.get(key)
        if asset is None:
            for k, a in by_name.items():
                if k and (k in key or key in k):
                    asset = a
                    break
        if asset is None:
            continue
        voice = (asset.details or {}).get("voice") if isinstance((asset.details or {}).get("voice"), dict) else {}
        local_path = None
        sample_url = str(voice.get("sample_url") or "").strip()
        if sample_url.startswith("/media/"):
            try:
                local_path = _abs_from_url(sample_url)
            except Exception:
                local_path = None
        url = ""
        if local_path is not None and local_path.exists():
            try:
                # RunningHub 外链会过期；每次生成视频前上传最新样本，拿到当天有效的 download_url。
                url = await runninghub_upload_audio(local_path)
            except Exception:
                url = ""
        if not url:
            url = _public_voice_url(asset)
        if not url:
            continue
        out.append({"name": asset.name or name, "url": url, "asset_id": asset.id})
        if len(out) >= 10:
            break
    return out


async def _audio_context(
    db: Session, project: Project, shots: list[Shot]
) -> tuple[str, list[dict[str, str]]]:
    """生成参考音频映射 + 逐镜口型/内心OS说明。"""
    # 只给本片段真正说话的角色传音色样本，避免把无关角色声音塞给模型。
    speakers: list[str] = []
    for shot in shots:
        for item in _shot_dialogue_items(shot):
            name = item.get("character") or ""
            if name and name not in speakers:
                speakers.append(name)
    refs = await _voice_audio_refs(db, project, speakers)
    labels = {_name_norm(r["name"]): f"@音频{i + 1}" for i, r in enumerate(refs)}
    if not refs:
        return (
            "人物声音：本片段没有可用的角色音色参考音频；不得把画外音/内心OS写成角色现场开口，"
            "所有真实对白仍由画面中的角色开口说出并口型同步。",
            refs,
        )
    lines = [
        "【参考音频与口型规则】",
        "参考音频对应："
        + "；".join(f"@音频{i + 1}={r['name']}（角色音色参考）" for i, r in enumerate(refs))
        + "。",
        "这些音频只提供角色音色参考，不代表台词逐字音轨；台词以本片段提示词中的原词为准。",
    ]
    for shot in shots:
        items = _shot_dialogue_items(shot)
        if not items:
            continue
        spoken: list[str] = []
        inner: list[str] = []
        voiceover: list[str] = []
        for item in items:
            name = item.get("character") or ""
            text = (item.get("text") or "").strip().replace("\n", " ")[:120]
            label = labels.get(_name_norm(name), "")
            if item.get("kind") == "voiceover" or name in ("画外音", "旁白", "解说"):
                voiceover.append(f"{name}：{text}")
            elif item.get("kind") == "inner":
                inner.append(f"{name}（音色{label or '同上'}）：{text}")
            else:
                spoken.append(f"{name}（音色{label or '同上'}）：{text}")
        bits: list[str] = []
        if spoken:
            bits.append("真实开口对白（画面中角色开口、口型同步）：" + "；".join(spoken))
        if inner:
            bits.append("人物内心OS（画外音、嘴唇闭合、不对口型，不能写成角色现场开口）：" + "；".join(inner))
        if voiceover:
            bits.append("画外音/旁白（不对口型）：" + "；".join(voiceover))
        if not inner and not voiceover:
            bits.append("本镜没有内心OS或旁白，全部台词均为真实开口对白。")
        lines.append(f"第{shot.no}镜声音/口型：" + "；".join(bits))
    return "\n".join(lines), refs


def _frame_reference_text(shot: Shot) -> str:
    if shot.end_image_url:
        return (
            "图1为该镜头首帧，图2为该镜头尾帧；视频必须从图1首帧开始，连续运动到图2尾帧结束。"
            "以图1、图2中的人物长相、服装、场景、道具、光线和机位为准；首尾帧之间只推进本镜动作和道具状态，"
            "不要换人、换衣、换场景、换机位，不要出现图1、图2之外的额外人物。"
        )
    return "图1为该镜头关键帧；以图1中的人物长相、服装、场景、道具、光线和构图为准。"


def _shot_video_prompt_text(shot: Shot, project: Project, *, reference_mode: bool = False) -> str:
    raw = (shot.video_prompt or shot.description or "人物自然动作，镜头缓慢推进").strip().rstrip("。")
    if _is_detailed_shot_prompt(raw):
        parts: list[str] = []
        if "ARRI ALEXA Mini LF" not in raw:
            parts.append(STYLE_HEADER + f"画幅 {project.format or '竖屏'} {project.aspect_ratio or '9:16'}。")
        parts.append(raw)
        if reference_mode:
            parts.append(_frame_reference_text(shot))
        if project.style:
            parts.append("风格补充：" + project.style.strip())
        parts.append(SHOTS_SKILL_BLOCK)
        if _shot_has_voiceover(shot) or "画外音" in raw:
            parts.append("不要字幕、水印、可读文字；不要配乐；允许角色画外音（不对口型）；不要新增人物、地点或关键道具。")
        else:
            parts.append("不要字幕、水印、可读文字；不要配乐；不要旁白；不要新增人物、地点或关键道具。")
        return "\n".join(parts)[:9000]
    parts = [raw]
    cam = _camera_bits(shot)
    if cam:
        parts.append("景别/镜头：" + cam)
    if reference_mode:
        parts.append(_frame_reference_text(shot))
    dial = (shot.dialogue or "").strip()
    has_voiceover = _shot_has_voiceover(shot)
    if dial:
        if has_voiceover:
            parts.append("台词（现场对白口型同步；画外音不对口型，不得改成现场对白）：" + dial.replace("\n", " / "))
        else:
            parts.append("人物在现场用中文普通话说出对白，口型与台词同步：" + dial.replace("\n", " / "))
    if shot.sfx:
        if has_voiceover:
            parts.append("声音：环境声与动作声（" + shot.sfx.strip() + "），允许画外音，不要背景音乐")
        else:
            parts.append("声音：环境声与动作声（" + shot.sfx.strip() + "），不要旁白，不要背景音乐")
    else:
        if has_voiceover:
            parts.append("声音：保留真实环境声与动作声，允许画外音，不要背景音乐")
        else:
            parts.append("声音：保留真实环境声与动作声，不要旁白，不要背景音乐")
    parts.append(SHOTS_SKILL_BLOCK)
    parts.append("写实电影画面，人物动作自然，镜头稳定；无字幕、无水印、无新增人物、不要出现文字")
    if project.style:
        parts.append("整体风格：" + project.style.strip())
    return "。".join(parts)[:3000]


async def _asset_image_context(
    db: Session, project: Project, start_index: int, max_count: int = 50
) -> tuple[str, list[dict[str, str]]]:
    """把项目里所有已生成的素材设定图都作为参考图输入，避免素材闲置。"""
    rows = db.execute(
        select(StoryAsset)
        .where(
            StoryAsset.project_id == project.id,
            StoryAsset.type.in_(("character", "location", "prop")),
            StoryAsset.status == "ready",
        )
        .order_by(StoryAsset.type, StoryAsset.name)
    ).scalars().all()
    refs: list[dict[str, str]] = []
    type_labels = {"character": "角色设定参考", "location": "场景设定参考", "prop": "道具设定参考"}

    async def add_image(label: str, asset_type: str, image_url: str) -> None:
        if len(refs) >= max_count or not image_url:
            return
        try:
            path = _abs_from_url(image_url)
            if not path.exists():
                return
            url = await runninghub_upload_image(path)
        except Exception:
            return
        refs.append({"name": label, "type": asset_type, "url": url})

    for asset in rows:
        if len(refs) >= max_count:
            break
        await add_image(asset.name or "", asset.type or "", asset.image_url or "")
        if asset.type == "character" and len(refs) < max_count:
            details = asset.details if isinstance(asset.details, dict) else {}
            outfit = details.get("outfit") if isinstance(details.get("outfit"), dict) else {}
            outfit_sheet = str(outfit.get("sheet") or "").strip()
            if outfit_sheet and outfit_sheet != (asset.image_url or ""):
                season = str(outfit.get("name") or "统一服装").strip()
                await add_image(f"{asset.name or ''}（{season}）", asset.type or "", outfit_sheet)
    if not refs:
        return "", refs
    lines = ["【已生成素材设定图参考库】"]
    for i, ref in enumerate(refs, start=start_index):
        lines.append(f"图{i}={ref['name']}（{type_labels.get(ref['type'], '素材设定参考')}）")
    lines.append(
        f"说明：图1-图{start_index - 1}是本片段镜头关键帧；图{start_index}以后是项目已生成的全部角色/场景/道具设定图，"
        "全部作为参考图输入。请用这些设定图保持人物长相、服装、场景结构和道具外形一致；"
        "设定图只是参考库，不是额外镜头，不要新增镜头、人物、地点或道具，不要改变剧情和台词。"
    )
    return "\n".join(lines), refs


def _group_video_prompt(
    project: Project,
    shots: list[Shot],
    segment_durations: list[int],
    scenes: dict[str, Scene],
) -> str:
    """把同一集里连续的多个镜头写成一份多镜头/多关键帧提示词（HappyWan 支持一次生成 2-45 秒）。"""
    total = sum(segment_durations)
    # 让模型知道哪些镜头属于同一场，哪些镜头需要换场
    blocks: list[tuple[str, list[int]]] = []
    for idx, shot in enumerate(shots, start=1):
        sc = scenes.get(shot.scene_id)
        label = (
            f"{sc.location}·{sc.title}（{sc.time_of_day}，{'内' if _scene_is_interior(sc) else '外'}景）"
            if sc is not None
            else "未知场景"
        )
        if blocks and blocks[-1][0] == label:
            blocks[-1][1].append(idx)
        else:
            blocks.append((label, [idx]))
    if len(blocks) == 1:
        scene_line = f"场景：{blocks[0][0]}。"
    else:
        scene_line = "场景顺序：" + "；".join(
            f"第{idxs[0]}-{idxs[-1]}镜 {label}" if len(idxs) > 1 else f"第{idxs[0]}镜 {label}"
            for label, idxs in blocks
        ) + "。不同场景之间必须硬切换场景，不要混搭两个场景的元素。"

    lines = [
        STYLE_HEADER + f"画幅 {project.format or '竖屏'} {project.aspect_ratio or '9:16'}。风格补充：{project.style or ''}。",
        f"竖屏（{project.aspect_ratio or '9:16'}）民国短剧，写实电影质感，{project.style or ''}。{scene_line}"
        f"本视频由 {len(shots)} 个连续镜头组成，必须按图1→图{len(shots)}的顺序生成，总时长约 {total} 秒。",
        "参考图对应：" + "；".join(f"图{i}=第{i}镜关键帧" for i in range(1, len(shots) + 1)) + "。"
        "每个镜头开头必须与对应关键帧一致，然后自然运动到下一个镜头；不要跳过、调换或合并关键帧。",
        "连续性：同一人物在所有镜头中保持同一张脸、同一发型、同一套服装和同一体态；同一场景的建筑结构、家具陈设、光线、季节和道具位置连续；换场时人物服装和季节连续，但场景按对应关键帧切换。不要换脸、换衣或把不同场景混在一起。",
    ]
    t = 0
    for idx, (shot, seg_dur) in enumerate(zip(shots, segment_durations), start=1):
        start = t
        t += int(seg_dur)
        sc = scenes.get(shot.scene_id)
        scene_bits = f"场景：{sc.location}，{sc.time_of_day}（{'内' if _scene_is_interior(sc) else '外'}景）；" if sc is not None else ""
        detailed = _is_detailed_shot_prompt(shot.video_prompt or "")
        detail_text = (
            shot.video_prompt
            if detailed
            else (shot.description or shot.video_prompt or "")
        )
        if detailed:
            detail_text = re.sub(
                r"^\s*\d+(?:\.\d+)?\s*(?:-|–|—|~|至)\s*\d+(?:\.\d+)?\s*秒[ \t]*\n?",
                "",
                detail_text,
                count=1,
            )
        bits = [f"第{idx}镜（{start}–{t} 秒，{seg_dur} 秒）：{scene_bits}{detail_text}"]
        if not detailed:
            cam = _camera_bits(shot)
            if cam:
                bits.append(f"镜头：{cam}。")
            dial = (shot.dialogue or "").strip()
            if dial:
                if _shot_has_voiceover(shot):
                    bits.append("对白/画外音（现场对白口型同步；画外音不对口型）：" + dial.replace("\n", " / "))
                else:
                    bits.append("对白（由画面中的角色用中文普通话现场说出，口型同步，不要旁白）：" + dial.replace("\n", " / "))
            if shot.sfx:
                bits.append("声音：" + shot.sfx.strip() + "。")
        lines.append(" ".join(bits))
    allow_voiceover = any(_shot_has_voiceover(s) for s in shots)
    if allow_voiceover:
        sound_line = "整段声音：保留人物对白、环境声和动作声；允许角色画外音（不对口型）；不要字幕、不要水印、不要额外人物。"
    else:
        sound_line = "整段声音：保留人物对白、环境声和动作声；不要旁白、不要字幕、不要水印、不要额外人物。"
    lines.append(SHOTS_SKILL_BLOCK)
    lines.append(
        sound_line
        + "镜头之间用自然剪辑或动作衔接；画面里不要出现文字或字幕；不要加入关键帧之外的场景。"
    )
    return "\n".join(lines)[:20000]


def _run_video_prompt(shot: Shot, project: Project, runtime: dict[str, Any], provider: str) -> str:
    return _shot_video_prompt_text(
        shot,
        project,
        reference_mode=provider in ("runninghub",),
    )


async def generate_shot_video(shot_id: str, runtime: dict[str, Any], progress_cb: ProgressCB = None) -> dict[str, Any]:
    db = SessionLocal()
    try:
        shot = db.get(Shot, shot_id)
        if shot is None:
            raise ValueError("镜头不存在")
        project = db.get(Project, shot.project_id)
        if project is None:
            raise ValueError("项目不存在")
        if not shot.image_url:
            raise ValueError("请先生成该镜头的图片，再做图生视频")
        image_path = _abs_from_url(shot.image_url)
        if not image_path.exists():
            raise ValueError("镜头图片文件不存在")
        scene = db.get(Scene, shot.scene_id)
        end_path: Path | None = None
        if shot.end_image_url:
            p = _abs_from_url(shot.end_image_url)
            if p.exists():
                end_path = p
        if end_path is None:
            # 每个分镜视频必须有首尾帧；没有尾帧时自动补生成。
            try:
                tail_path, ok = await _generate_jimeng_tail_frame(
                    db, project, shot, scene, runtime, image_path, progress_cb, force=True
                )
                if ok and tail_path.exists() and tail_path != image_path:
                    shot.end_image_url = _media_url(tail_path)
                    end_path = tail_path
                    db.commit()
            except Exception:
                end_path = None
        if end_path is None:
            raise ValueError("镜头尾帧生成失败：每个分镜必须同时有首帧和尾帧，已停止生成视频")
        width, height = _video_dims(project, runtime)
        frames = _frames_for_duration(shot.duration or 4.0)
        prompt = (shot.video_prompt or shot.description or "人物自然动作，镜头缓慢推进").strip()
        seed = random.randint(1, 2**31 - 1)
        provider = str(runtime.get("video_provider") or "seedance").strip().lower()
        if provider == "seedance":
            # 火山方舟 Seedance：和 Seedream 共用 ARK_API_KEY / Base URL；音频与画面一起生成
            full_prompt = _run_video_prompt(shot, project, runtime, "seedance")
            seconds = int(round(shot.duration or 4.0))
            seconds = max(4, min(30, seconds))
            data, vmeta = await seedance_generate_video(
                runtime,
                image_path=image_path,
                prompt=full_prompt[:1100],
                duration=seconds,
                generate_audio=bool(runtime.get("video_audio", True)),
                progress_cb=progress_cb,
            )
            d = _shot_dir(project.id, shot.episode_id, shot.id)
            path = d / f"shot_{shot.no:02d}.mp4"
            path.write_bytes(data)
            shot.video_url = _media_url(path)
            shot.status = "已出片"
            _add_asset(
                db,
                project_id=project.id,
                episode_id=shot.episode_id,
                shot_id=shot.id,
                kind="video",
                path=path,
                mime="video/mp4",
                meta={
                    **vmeta,
                    "video_provider": "seedance",
                    "prompt": full_prompt,
                    "requested_seconds": seconds,
                    "shot_seconds": shot.duration,
                    "model": seedance_model(runtime),
                    "audio_generated_in_video": bool(runtime.get("video_audio", True)),
                },
            )
            db.commit()
            if progress_cb:
                await progress_cb(1.0, "Seedance 有声视频完成")
            return {"shot_id": shot.id, "video_url": shot.video_url, "provider": "seedance"}
        if provider == "runninghub":
            if not runninghub_available():
                raise RunningHubError("未配置 RUNNINGHUB_API_KEY，无法调用 HappyWan Standard")
            audio_context, audio_refs = await _audio_context(db, project, [shot])
            full_prompt = (
                _run_video_prompt(shot, project, runtime, "runninghub")
                + "\n\n"
                + audio_context
            )[:20000]
            seconds = max(2, min(45, int(round(shot.duration or 4.0))))
            frame_paths = [image_path] + ([end_path] if end_path is not None else [])
            data, vmeta = await runninghub_generate_video(
                runtime,
                image_paths=frame_paths,
                prompt=full_prompt,
                duration=seconds,
                resolution=runtime.get("runninghub_resolution") or "480p",
                aspect_ratio=project.aspect_ratio or "9:16",
                audio=bool(runtime.get("video_audio", True)),
                audio_urls=[r["url"] for r in audio_refs],
                progress_cb=progress_cb,
            )
            d = _shot_dir(project.id, shot.episode_id, shot.id)
            path = d / f"shot_{shot.no:02d}.mp4"
            path.write_bytes(data)
            if runtime.get("video_audio", True) and (shot.dialogue or "").strip():
                if not await _probe_has_audio(path):
                    raise RunningHubError("视频生成结果没有音轨；拒绝把静音视频当成有对白的成片")
                peak = await _probe_audio_peak_db(path)
                if peak < -55:
                    raise RunningHubError(f"视频音轨近乎静音（峰值 {peak:.1f} dB）；拒绝写入成片")
            shot.video_url = _media_url(path)
            shot.status = "已出片"
            _add_asset(
                db,
                project_id=project.id,
                episode_id=shot.episode_id,
                shot_id=shot.id,
                kind="video",
                path=path,
                mime="video/mp4",
                meta={
                    **vmeta,
                    "video_provider": "runninghub",
                    "prompt": full_prompt,
                    "requested_seconds": seconds,
                    "shot_seconds": shot.duration,
                    "model": "HappyWan Standard",
                    "audio_generated_in_video": bool(runtime.get("video_audio", True)),
                    "reference_image_count": 1 + (1 if end_path is not None else 0),
                    "reference_image_role": "first_and_last_frame" if end_path is not None else "first_frame_only",
                    "end_image_url": shot.end_image_url,
                    "reference_audio_count": len(audio_refs),
                    "reference_audio_names": [r["name"] for r in audio_refs],
                },
            )
            db.commit()
            if progress_cb:
                await progress_cb(1.0, "RunningHub HappyWan 参考视频完成")
            return {"shot_id": shot.id, "video_url": shot.video_url, "provider": "runninghub"}
        if provider == "jimeng":
            if not jimeng_available():
                raise JimengError("未配置火山视觉 AK/SK（请在环境变量 VOLC_ACCESS_KEY / VOLC_SECRET_KEY 中设置）")
            scene = db.get(Scene, shot.scene_id)
            tail_mode = str(runtime.get("jimeng_tail_mode") or "generate").strip().lower()
            tail_path = image_path
            tail_generated = False
            if tail_mode != "same":
                tail_path, tail_generated = await _generate_jimeng_tail_frame(
                    db, project, shot, scene, runtime, image_path, progress_cb
                )
            jimeng_frames = 241 if (shot.duration or 0) > 5.0 else 121
            raw = (shot.video_prompt or shot.description or "人物自然动作，镜头缓慢推进").strip().rstrip("。")
            style = (project.style or "").strip()
            full_prompt = f"{raw}。保持与首帧一致的人物、服装、场景和光线，人物动作自然，镜头稳定，无字幕无水印。"
            if style:
                full_prompt += f"风格：{style}。"
            full_prompt = full_prompt[:780]
            data, meta = await jimeng_generate_video(
                runtime,
                first_path=image_path,
                tail_path=tail_path,
                prompt=full_prompt,
                frames=jimeng_frames,
                seed=-1,
                progress_cb=progress_cb,
            )
            d = _shot_dir(project.id, shot.episode_id, shot.id)
            path = d / f"shot_{shot.no:02d}.mp4"
            path.write_bytes(data)
            shot.video_url = _media_url(path)
            shot.status = "已出片"
            _add_asset(
                db,
                project_id=project.id,
                episode_id=shot.episode_id,
                shot_id=shot.id,
                kind="video",
                path=path,
                mime="video/mp4",
                meta={
                    **meta,
                    "video_provider": "jimeng",
                    "prompt": full_prompt,
                    "width": 720,
                    "height": 1280,
                    "tail_mode": tail_mode,
                    "tail_generated": tail_generated,
                    "tail_image": _media_url(tail_path),
                },
            )
            db.commit()
            if progress_cb:
                await progress_cb(1.0, "即梦视频完成")
            return {"shot_id": shot.id, "video_url": shot.video_url, "provider": "jimeng"}
        workflow = wan22_i2v_workflow(
            image_name=f"drama_{shot.id}.png",
            prompt=prompt[:1200],
            width=width,
            height=height,
            length=frames,
            fps=24,
            seed=seed,
            unet=runtime.get("video_unet") or "wan2.2_ti2v_5B_fp16.safetensors",
            clip=runtime.get("video_clip") or "umt5_xxl_fp8_e4m3fn_scaled.safetensors",
            vae=runtime.get("video_vae") or "wan2.2_vae.safetensors",
            steps=int(runtime.get("video_steps") or 20),
            cfg=float(runtime.get("video_cfg") or 5.0),
            filename_prefix=f"drama/vid_{shot.id}",
        )
        if progress_cb:
            await progress_cb(0.05, "上传参考图到 ComfyUI…")
        await _unload_tts(runtime)
        comfy = ComfyClient(runtime.get("comfyui_url") or get_settings().comfyui_url)
        try:
            if not await comfy.available():
                raise ComfyError("ComfyUI 未启动或无法访问")
            server_image = await comfy.upload_image(image_path.read_bytes(), f"drama_{shot.id}.png")
            workflow["7"]["inputs"]["image"] = server_image
            prompt_id = await comfy.queue_prompt(workflow)
            if progress_cb:
                await progress_cb(0.1, f"Wan2.2 图生视频（{frames} 帧 / {frames / 24:.1f}s）排队中…")

            async def _note(note: str) -> None:
                if progress_cb:
                    await progress_cb(0.3, note)

            outputs = await comfy.wait(prompt_id, timeout=3600.0, progress_cb=_note, label="Wan2.2 图生视频")
            data, filename = await comfy.download_output(outputs)
        finally:
            await comfy.close()
        ext = Path(filename).suffix.lower() or ".mp4"
        if ext not in (".mp4", ".webm", ".mov"):
            ext = ".mp4"
        d = _shot_dir(project.id, shot.episode_id, shot.id)
        path = d / f"shot_{shot.no:02d}{ext}"
        path.write_bytes(data)
        shot.video_url = _media_url(path)
        shot.status = "已出片"
        _add_asset(
            db,
            project_id=project.id,
            episode_id=shot.episode_id,
            shot_id=shot.id,
            kind="video",
            path=path,
            mime="video/mp4",
            meta={"prompt": prompt, "seed": seed, "frames": frames, "width": width, "height": height},
        )
        db.commit()
        if progress_cb:
            await progress_cb(1.0, "图生视频完成")
        return {"shot_id": shot.id, "video_url": shot.video_url}
    finally:
        db.close()


def _supports_multi_shot(provider: str) -> bool:
    return provider == "runninghub"


def _integer_segments(shots: list[Shot]) -> list[int]:
    return [max(2, int(round(float(s.duration or 4.0)))) for s in shots]


def _chunk_shots(shots: list[Shot], max_total: int = 45) -> list[list[Shot]]:
    chunks: list[list[Shot]] = []
    cur: list[Shot] = []
    total = 0
    for s in shots:
        d = max(2, int(round(float(s.duration or 4.0))))
        if cur and total + d > max_total:
            chunks.append(cur)
            cur = []
            total = 0
        cur.append(s)
        total += d
    if cur:
        chunks.append(cur)
    return chunks


async def generate_video_group(
    project_id: str,
    shot_ids: list[str],
    runtime: dict[str, Any],
    progress_cb: ProgressCB = None,
    group_index: int = 0,
) -> dict[str, Any]:
    """把连续的多个镜头作为多张关键帧，一次生成一段多镜头视频（HappyWan 2-45 秒），再按镜头时长切成片段。"""
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        shots = [db.get(Shot, sid) for sid in shot_ids]
        if project is None or any(s is None for s in shots):
            raise ValueError("项目/镜头不存在")
        shots = [s for s in shots if s is not None]
        if any(s.project_id != project_id for s in shots):
            raise ValueError("镜头不属于当前项目，拒绝跨剧本合并")
        scenes = {
            s.scene_id: db.get(Scene, s.scene_id)
            for s in shots
        }
        if any(sc is not None and sc.project_id != project_id for sc in scenes.values()):
            raise ValueError("场景不属于当前项目，拒绝跨剧本合并")
        if not runninghub_available():
            raise RunningHubError("未配置 RUNNINGHUB_API_KEY，无法调用 HappyWan Standard")
        image_paths: list[Path] = []
        for s in shots:
            if not s.image_url:
                raise ValueError(f"镜头 {s.no} 还没有分镜图")
            p = _abs_from_url(s.image_url)
            if not p.exists():
                raise ValueError(f"镜头 {s.no} 的分镜图文件不存在")
            image_paths.append(p)
        segments = _integer_segments(shots)
        total = sum(segments)
        if total > 45:
            raise ValueError(f"单次多镜头生成总时长 {total}s 超过 RunningHub 上限 45s")
        audio_context, audio_refs = await _audio_context(db, project, shots)
        prompt = (
            _group_video_prompt(project, shots, segments, scenes)
            + "\n\n"
            + audio_context
        )[:20000]
        provider = str(runtime.get("video_provider") or "runninghub").strip().lower()
        if provider != "runninghub":
            raise ValueError("多镜头合并生成当前仅支持 RunningHub HappyWan Standard")
        data, vmeta = await runninghub_generate_video(
            runtime,
            image_paths=image_paths,
            prompt=prompt,
            duration=total,
            resolution=runtime.get("runninghub_resolution") or "480p",
            aspect_ratio=project.aspect_ratio or "9:16",
            audio=bool(runtime.get("video_audio", True)),
            audio_urls=[r["url"] for r in audio_refs],
            progress_cb=progress_cb,
        )
        ep_dir = _episode_dir(project.id, shots[0].episode_id)
        groups_dir = ep_dir / "groups"
        groups_dir.mkdir(parents=True, exist_ok=True)
        group_path = groups_dir / f"group_{group_index:02d}_s{shots[0].no:02d}-{shots[-1].no:02d}.mp4"
        group_path.write_bytes(data)
        actual_duration = await _probe_duration(group_path) or float(total)
        _add_asset(
            db,
            project_id=project.id,
            episode_id=shots[0].episode_id,
            kind="video_group",
            path=group_path,
            mime="video/mp4",
            meta={
                **vmeta,
                "video_provider": "runninghub",
                "model": "HappyWan Standard",
                "prompt": prompt,
                "shot_ids": [s.id for s in shots],
                "shot_numbers": [s.no for s in shots],
                "scene_ids": [s.scene_id for s in shots],
                "segments": segments,
                "requested_seconds": total,
                "actual_seconds": actual_duration,
                "group_index": group_index,
                "reference_audio_count": len(audio_refs),
                "reference_audio_names": [r["name"] for r in audio_refs],
                "reference_image_role": "multi_shot_keyframes",
            },
        )
        start = 0.0
        for i, (shot, seg) in enumerate(zip(shots, segments)):
            remaining = max(0.0, actual_duration - start)
            cut = float(seg) if remaining >= seg - 0.05 else max(0.5, remaining)
            out_dir = _shot_dir(project.id, shot.episode_id, shot.id)
            out_path = out_dir / f"shot_{shot.no:02d}.mp4"
            await _run_ffmpeg(
                [
                    get_settings().ffmpeg_bin,
                    "-y", "-hide_banner", "-loglevel", "error",
                    "-ss", f"{start:.3f}", "-i", str(group_path),
                    "-t", f"{cut:.2f}", "-map", "0:v:0", "-map", "0:a:0?",
                    "-c:v", "libx264", "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart",
                    str(out_path),
                ],
                timeout=600.0,
            )
            shot.duration = float(seg)
            shot.video_url = _media_url(out_path)
            shot.status = "已出片"
            _add_asset(
                db,
                project_id=project.id,
                episode_id=shot.episode_id,
                shot_id=shot.id,
                kind="video",
                path=out_path,
                mime="video/mp4",
                meta={
                    **vmeta,
                    "video_provider": "runninghub",
                    "model": "HappyWan Standard",
                    "prompt": _group_video_prompt(project, shots, segments, scenes),
                    "requested_seconds": seg,
                    "shot_seconds": seg,
                    "shot_segment_index": i,
                    "group_path": _media_url(group_path),
                    "group_task_id": vmeta.get("task_id", ""),
                    "group_actual_seconds": actual_duration,
                    "multi_shot": True,
                    "shot_count_in_group": len(shots),
                    "audio_generated_in_video": bool(runtime.get("video_audio", True)),
                },
            )
            start += float(seg)
        db.commit()
        if progress_cb:
            await progress_cb(1.0, f"多镜头组完成：镜头 {shots[0].no}-{shots[-1].no}（{len(shots)} 镜）")
        return {
            "shot_ids": [s.id for s in shots],
            "shot_numbers": [s.no for s in shots],
            "scene_ids": [s.scene_id for s in shots],
            "group_path": _media_url(group_path),
            "group_seconds": actual_duration,
            "provider": "runninghub",
        }
    finally:
        db.close()


async def generate_episode_videos(
    episode_id: str,
    runtime: dict[str, Any],
    options: dict[str, Any] | None = None,
    progress_cb: ProgressCB = None,
) -> dict[str, Any]:
    """生成整集视频。RunningHub 会把连续的多个分镜合并进同一次多镜头生成（单次 2-45 秒），其余引擎按镜头生成。"""
    options = options or {}
    force = bool(options.get("force"))
    video_limit = options.get("video_limit")
    db = SessionLocal()
    try:
        episode = db.get(Episode, episode_id)
        if episode is None:
            raise ValueError("分集不存在")
        project = db.get(Project, episode.project_id)
        scenes = db.execute(select(Scene).where(Scene.episode_id == episode.id).order_by(Scene.no)).scalars().all()
        shot_ids = []
        for sc in scenes:
            ids = db.execute(select(Shot.id).where(Shot.scene_id == sc.id).order_by(Shot.no)).scalars().all()
            shot_ids.extend(ids)
        if video_limit is not None:
            shot_ids = shot_ids[: int(video_limit)]
        provider = str(runtime.get("video_provider") or "runninghub").strip().lower()
        multi = bool(runtime.get("video_multi_shot", False)) and _supports_multi_shot(provider)
    finally:
        db.close()

    if not shot_ids:
        raise ValueError("该集还没有分镜，请先生成剧本")

    warnings: list[str] = []
    groups_done = 0
    shots_done = 0
    if multi:
        # HappyWan 支持一次生成 2-45 秒，所以把连续的多个分镜按 45 秒上限合并进同一次生成任务
        db = SessionLocal()
        try:
            project = db.get(Project, db.get(Episode, episode_id).project_id)
            shots = [db.get(Shot, sid) for sid in shot_ids]
            shots = [s for s in shots if s is not None]
            chunks = _chunk_shots(shots)
            project_id = project.id if project else ""
        finally:
            db.close()
        group_index = 0
        total_groups = max(1, len(chunks))
        for ci, chunk in enumerate(chunks):
            group_index += 1
            if not chunk:
                continue
            missing = [s.no for s in chunk if not s.image_url]
            if missing:
                warnings.append(f"镜头 {missing} 缺分镜图，跳过多镜头生成")
                continue
            if not force and all(s.video_url for s in chunk):
                continue
            if progress_cb:
                await progress_cb(
                    0.02 + 0.96 * (ci / total_groups),
                    f"生成多镜头视频 {group_index}：镜头 {chunk[0].no}-{chunk[-1].no}（{len(chunk)} 镜，合计 {sum(_integer_segments(chunk))} 秒）",
                )
            try:
                res = await generate_video_group(
                    project_id,
                    [s.id for s in chunk],
                    runtime,
                    progress_cb=progress_cb,
                    group_index=group_index,
                )
                groups_done += 1
                shots_done += len(res.get("shot_ids", []))
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"多镜头视频生成失败（镜头 {chunk[0].no}-{chunk[-1].no}）：{exc}")
    else:
        n = len(shot_ids)
        for i, sid in enumerate(shot_ids):
            db = SessionLocal()
            try:
                shot = db.get(Shot, sid)
                need = force or not shot.video_url
                has_image = bool(shot and shot.image_url)
            finally:
                db.close()
            if not need or not has_image:
                continue
            if progress_cb:
                await progress_cb(0.02 + 0.96 * i / max(1, n), f"生成 AI 视频 {i + 1}/{n}")
            try:
                await generate_shot_video(sid, runtime, progress_cb=progress_cb)
                shots_done += 1
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"镜头 {i + 1} 视频生成失败（将用图片动效）：{exc}")
    if progress_cb:
        await progress_cb(1.0, "视频生成完成")
    return {
        "provider": provider,
        "mode": "multi_shot" if multi else "per_shot",
        "groups": groups_done,
        "shots": shots_done,
        "warnings": warnings,
    }


# ---------------- 3. Qwen3-TTS 配音 ----------------
def _clean_character_name(name: str) -> str:
    s = re.sub(r"[（(]\s*[）)]", "", name or "")
    s = re.sub(r"[（(][^）)]*[）)]", "", s).strip()
    return s or "旁白"


def _split_dialogue(raw: str) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if not raw:
        return out
    for line in re.split(r"[\n]+|\s/\s", raw):
        line = line.strip().strip("“”\"'")
        if not line:
            continue
        m = re.match(r"^([^：:]{1,24})[：:](.+)$", line)
        if m:
            out.append((_clean_character_name(m.group(1)), m.group(2).strip()))
        else:
            out.append(("旁白", line))
    return out


def _pick_voice(db: Session, novel_id: str, character: str, index: int) -> str:
    character = _clean_character_name(character)
    h = int(hashlib.md5(character.encode("utf-8")).hexdigest(), 16)
    if character in ("旁白", "画外音", "解说"):
        return "Uncle_Fu"
    ent = db.execute(
        select(Entity).where(Entity.novel_id == novel_id, Entity.name == character)
    ).scalars().first()
    if ent is None:
        ents = db.execute(
            select(Entity).where(Entity.novel_id == novel_id, Entity.type == "character")
        ).scalars().all()
        for e in ents:
            if e.name and (e.name in character or character in e.name):
                ent = e
                break
    desc = ((ent.description if ent else "") or "") + " " + character
    female_kw = ("女", "她", "小姐", "夫人", "姑娘", "姐姐", "母亲", "女儿", "娘", "婆", "妈", "妹", "妃", "妻", "姑", "姨", "嫂", "妇")
    if any(k in desc for k in female_kw):
        return FEMALE_VOICES[h % len(FEMALE_VOICES)]
    return MALE_VOICES[h % len(MALE_VOICES)]


async def _unload_tts(runtime: dict[str, Any]) -> None:
    """尝试让 Qwen3-TTS 释放显存（未实现 /unload 的服务会静默忽略）。"""
    base = (runtime.get("tts_base_url") or get_settings().tts_base_url).rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            await client.post(f"{base}/unload")
    except Exception:
        pass


async def _tts_bytes(text: str, voice: str, instruct: str, runtime: dict[str, Any]) -> bytes:
    base = (runtime.get("tts_base_url") or get_settings().tts_base_url).rstrip("/")
    payload = {"text": text, "voice": voice, "instruct": instruct or "", "language": "Chinese"}
    async with httpx.AsyncClient(timeout=600.0) as client:
        r = await client.post(f"{base}/synthesize", json=payload)
        if r.status_code >= 400:
            raise RuntimeError(f"TTS 服务 HTTP {r.status_code}: {r.text[:300]}")
        if not r.content:
            raise RuntimeError("TTS 返回空音频")
        return r.content


async def generate_shot_audio(shot_id: str, runtime: dict[str, Any], progress_cb: ProgressCB = None) -> dict[str, Any]:
    db = SessionLocal()
    try:
        shot = db.get(Shot, shot_id)
        if shot is None:
            raise ValueError("镜头不存在")
        project = db.get(Project, shot.project_id)
        if project is None:
            raise ValueError("项目不存在")
        raw = (shot.dialogue or "").strip()
        lines = _split_dialogue(raw)
        d = _shot_dir(project.id, shot.episode_id, shot.id)
        warning = ""
        if not lines:
            return {"shot_id": shot.id, "audio_url": "", "skipped": True}

        tmp_files: list[Path] = []
        try:
            for i, (character, text) in enumerate(lines):
                if progress_cb:
                    await progress_cb(0.1 + 0.7 * i / max(1, len(lines)), f"TTS 合成：{character}（{i + 1}/{len(lines)}）")
                voice = _pick_voice(db, project.novel_id, character, i)
                audio = await _tts_bytes(text, voice, "", runtime)
                p = d / f"line_{i:02d}.wav"
                p.write_bytes(audio)
                tmp_files.append(p)
            if len(tmp_files) == 1:
                final_wav = d / f"shot_{shot.no:02d}.wav"
                # 统一为 24k 单声道，便于后期合成
                await _run_ffmpeg(
                    [
                        get_settings().ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                        "-i", str(tmp_files[0]), "-ar", str(SILENCE_RATE), "-ac", "1",
                        "-c:a", "pcm_s16le", str(final_wav),
                    ]
                )
            else:
                final_wav = d / f"shot_{shot.no:02d}.wav"
                cmd = [get_settings().ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
                for p in tmp_files:
                    cmd += ["-i", str(p)]
                parts = []
                for i in range(len(tmp_files)):
                    parts.append(f"[{i}:a]aresample={SILENCE_RATE},aformat=channel_layouts=mono[a{i}]")
                labels = "".join(f"[a{i}]" for i in range(len(tmp_files)))
                fc = ";".join(parts) + f";{labels}concat=n={len(tmp_files)}:v=0:a=1[out]"
                cmd += ["-filter_complex", fc, "-map", "[out]", "-c:a", "pcm_s16le", str(final_wav)]
                await _run_ffmpeg(cmd)
            for p in tmp_files:
                try:
                    p.unlink()
                except Exception:
                    pass
            audio_dur = await _probe_duration(final_wav)
            if audio_dur > 0:
                # 镜头时长必须容纳完整配音，避免合成时被 -t 截断
                shot.duration = round(max(float(shot.duration or 0.0), audio_dur + 0.6, 3.0), 1)
            shot.audio_url = _media_url(final_wav)
            _add_asset(
                db,
                project_id=project.id,
                episode_id=shot.episode_id,
                shot_id=shot.id,
                kind="audio",
                path=final_wav,
                mime="audio/wav",
                meta={"lines": len(lines), "audio_duration": round(audio_dur, 2)},
            )
            db.commit()
            if progress_cb:
                await progress_cb(1.0, "配音完成")
            return {"shot_id": shot.id, "audio_url": shot.audio_url, "audio_duration": round(audio_dur, 2), "duration": shot.duration}
        except Exception as exc:  # noqa: BLE001
            warning = f"TTS 不可用，使用静音占位：{exc}"
            final_wav = d / f"shot_{shot.no:02d}.wav"
            dur = max(1.0, float(shot.duration or 4.0))
            await _run_ffmpeg(
                [
                    get_settings().ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", f"anullsrc=r={SILENCE_RATE}:cl=mono",
                    "-t", f"{dur:.2f}", "-c:a", "pcm_s16le", str(final_wav),
                ]
            )
            shot.audio_url = _media_url(final_wav)
            db.commit()
            if progress_cb:
                await progress_cb(1.0, warning)
            return {"shot_id": shot.id, "audio_url": shot.audio_url, "warning": warning}
    finally:
        db.close()


# ---------------- 4. 后期合成 ----------------
def _srt_time(sec: float) -> str:
    ms = int(round(max(0.0, sec) * 1000))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, ms = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _build_srt(shots: list[Shot]) -> str:
    lines: list[str] = []
    idx = 1
    cursor = 0.0
    for shot in shots:
        dur = max(1.0, float(shot.duration or 4.0))
        parts = _split_dialogue(shot.dialogue or "")
        if not parts:
            cursor += dur
            continue
        total_chars = sum(max(1, len(t)) for _c, t in parts)
        cur = cursor
        for character, text in parts:
            seg = dur * max(1, len(text)) / total_chars
            start, end = cur, cur + seg
            cur = end
            lines.append(f"{idx}\n{_srt_time(start)} --> {_srt_time(end)}\n{text}\n")
            idx += 1
        cursor += dur
    return "\n".join(lines)


async def assemble_episode(episode_id: str, runtime: dict[str, Any] | None = None, progress_cb: ProgressCB = None) -> dict[str, Any]:
    settings = get_settings()
    db = SessionLocal()
    try:
        episode = db.get(Episode, episode_id)
        if episode is None:
            raise ValueError("分集不存在")
        project = db.get(Project, episode.project_id)
        if project is None:
            raise ValueError("项目不存在")
        scenes = db.execute(
            select(Scene).where(Scene.episode_id == episode.id).order_by(Scene.no)
        ).scalars().all()
        shots: list[Shot] = []
        for sc in scenes:
            shots.extend(
                db.execute(select(Shot).where(Shot.scene_id == sc.id).order_by(Shot.no)).scalars().all()
            )
        if not shots:
            raise ValueError("该集还没有分镜，请先运行「生成剧本」")

        ep_dir = _episode_dir(project.id, episode.id)
        width, height = (1280, 720) if project.format == "横屏" else (720, 1280)
        fps = 24
        total_duration = 0.0
        seg_names: list[str] = []
        warnings: list[str] = []

        def rel(p: Path) -> str:
            return os.path.relpath(p, ep_dir).replace("\\", "/")

        for i, shot in enumerate(shots):
            dur = max(1.0, float(shot.duration or 4.0))
            total_duration += dur
            if progress_cb:
                await progress_cb(0.05 + 0.75 * i / len(shots), f"合成镜头 {i + 1}/{len(shots)}")
            video_path = _abs_from_url(shot.video_url) if shot.video_url else None
            image_path = _abs_from_url(shot.image_url) if shot.image_url else None
            if video_path is not None and not video_path.exists():
                video_path = None
            if image_path is not None and not image_path.exists():
                image_path = None

            cmd = [settings.ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error"]
            # 不再使用 TTS 音轨：视频本身有音轨就用视频音轨，没有则静音占位
            video_has_audio = False
            if video_path is not None:
                cmd += ["-stream_loop", "-1", "-i", rel(video_path)]
                video_has_audio = await _probe_has_audio(video_path)
            elif image_path is not None:
                cmd += ["-loop", "1", "-i", rel(image_path)]
            else:
                warnings.append(f"镜头 {shot.no} 无图片/视频，用纯色占位")
                cmd += ["-f", "lavfi", "-i", f"color=c=0x141414:s={width}x{height}:r={fps}:d={dur:.2f}"]
            if video_has_audio:
                audio_input = 0
            else:
                cmd += ["-f", "lavfi", "-i", f"anullsrc=r={FINAL_AUDIO_RATE}:cl=stereo"]
                audio_input = 1
            fc = (
                f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
                f"crop={width}:{height},fps={fps},format=yuv420p[v];"
                f"[{audio_input}:a]aresample={FINAL_AUDIO_RATE},aformat=channel_layouts=stereo,"
                f"apad=whole_dur={dur:.2f}[a]"
            )
            seg_name = f"seg_{i:03d}.mp4"
            cmd += [
                "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
                "-t", f"{dur:.2f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", str(FINAL_AUDIO_RATE),
                "-movflags", "+faststart", seg_name,
            ]
            await _run_ffmpeg(cmd, cwd=ep_dir)
            seg_names.append(seg_name)

        concat_file = ep_dir / "concat.txt"
        concat_file.write_text("".join(f"file '{name}'\n" for name in seg_names), encoding="utf-8")
        nosub = "final_nosub.mp4"
        await _run_ffmpeg(
            [
                settings.ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "concat", "-safe", "0", "-i", concat_file.name,
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "192k", "-ar", str(FINAL_AUDIO_RATE),
                "-movflags", "+faststart", nosub,
            ],
            cwd=ep_dir,
            timeout=1800,
        )

        srt_text = _build_srt(shots)
        srt_path = ep_dir / "episode.srt"
        srt_path.write_text(srt_text, encoding="utf-8")
        final_path = ep_dir / "final.mp4"
        burned = False
        if srt_text.strip():
            if progress_cb:
                await progress_cb(0.88, "烧录字幕（可选）")
            try:
                style = "FontName=Noto Sans CJK SC,FontSize=8,Outline=1.2,MarginV=24,Alignment=2"
                await _run_ffmpeg(
                    [
                        settings.ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                        "-i", nosub,
                        "-vf", f"subtitles={srt_path.name}:force_style='{style}'",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                        "-c:a", "copy", "-movflags", "+faststart", final_path.name,
                    ],
                    cwd=ep_dir,
                    timeout=1800,
                )
                burned = True
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"字幕烧录失败，保留无字幕成片与 srt 文件：{exc}")
        if not burned:
            shutil.copyfile(ep_dir / nosub, final_path)

        bgm_meta: dict[str, Any] = {}
        bgm_track = bgm_track_by_id(getattr(episode, "bgm_track_id", "") or "")
        bgm_path = bgm_track_audio_path(getattr(episode, "bgm_track_id", "") or "") if bgm_track else None
        if bgm_track and bgm_path is not None:
            if progress_cb:
                await progress_cb(0.94, f"混入背景音乐《{bgm_track.get('title', '')}》")
            vol = max(0.0, min(1.0, float(getattr(episode, "bgm_volume", 0.18) or 0.18)))
            bgm_out = ep_dir / "final_bgm.mp4"
            try:
                await _run_ffmpeg(
                    [
                        settings.ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                        "-i", final_path.name,
                        "-stream_loop", "-1", "-i", str(bgm_path),
                        "-filter_complex",
                        (
                            f"[0:a]aresample={FINAL_AUDIO_RATE}[voice];"
                            f"[1:a]aresample={FINAL_AUDIO_RATE},volume={vol:.3f},"
                            f"atrim=duration={total_duration:.3f},asetpts=PTS-STARTPTS[bgm];"
                            "[voice][bgm]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,"
                            "alimiter=limit=0.95[a]"
                        ),
                        "-map", "0:v", "-map", "[a]",
                        "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", str(FINAL_AUDIO_RATE),
                        "-t", f"{total_duration:.3f}", "-movflags", "+faststart", bgm_out.name,
                    ],
                    cwd=ep_dir,
                    timeout=1800,
                )
                os.replace(bgm_out, final_path)
                bgm_meta = {
                    "bgm_track_id": bgm_track.get("id") or "",
                    "bgm_title": bgm_track.get("title") or "",
                    "bgm_category": bgm_track.get("category") or "",
                    "bgm_volume": round(vol, 3),
                }
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"背景音乐混音失败，保留原声成片：{exc}")

        episode.status = "完成"
        # 清理旧的成片/字幕记录，保留最新一份
        db.query(MediaAsset).filter(
            MediaAsset.episode_id == episode.id, MediaAsset.kind.in_(["final", "subtitle"])
        ).delete(synchronize_session=False)
        _add_asset(
            db,
            project_id=project.id,
            episode_id=episode.id,
            kind="final",
            path=final_path,
            mime="video/mp4",
            meta={
                "duration": round(total_duration, 2),
                "shots": len(shots),
                "subtitles_burned": burned,
                **bgm_meta,
            },
        )
        _add_asset(
            db,
            project_id=project.id,
            episode_id=episode.id,
            kind="subtitle",
            path=srt_path,
            mime="text/plain",
            meta={"chars": len(srt_text)},
        )
        planned = project.episodes_planned or 1
        done = db.query(Episode).filter(Episode.project_id == project.id, Episode.status == "完成").count()
        project.status = "已完成" if done >= planned else "拍摄中"
        db.commit()
        if progress_cb:
            await progress_cb(1.0, "成片合成完成")
        return {
            "episode_id": episode.id,
            "final_url": _media_url(final_path),
            "subtitle_url": _media_url(srt_path),
            "duration": round(total_duration, 2),
            "shots": len(shots),
            "subtitles_burned": burned,
            "warnings": warnings,
        }
    finally:
        db.close()


# ---------------- 5. 整集流水线 ----------------
async def render_episode(
    episode_id: str,
    runtime: dict[str, Any],
    options: dict[str, Any] | None = None,
    progress_cb: ProgressCB = None,
) -> dict[str, Any]:
    options = options or {}
    force = bool(options.get("force"))
    with_videos = bool(options.get("with_videos", True))
    with_tts = bool(options.get("with_tts", True))
    with_assets = bool(options.get("with_assets", True))
    video_limit = options.get("video_limit")
    warnings: list[str] = []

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
        scenes = db.execute(select(Scene).where(Scene.episode_id == episode.id).order_by(Scene.no)).scalars().all()
        shots: list[Shot] = []
        for sc in scenes:
            shots.extend(db.execute(select(Shot).where(Shot.scene_id == sc.id).order_by(Shot.no)).scalars().all())
        shot_ids = [s.id for s in shots]
    finally:
        db.close()
    if not shot_ids:
        raise ValueError("该集还没有分镜，请先生成剧本")

    n = len(shots)
    # 0. 素材设定阶段：按剧本同步角色/场景/道具，并生成缺失的设定卡
    if with_assets:
        from .assets_service import sync_episode_assets

        db = SessionLocal()
        try:
            ep_row = db.get(Episode, episode_id)
            proj_row = db.get(Project, ep_row.project_id)
            sync_episode_assets(db, proj_row, ep_row)
            pending_assets = [
                a.id
                for a in db.execute(
                    select(StoryAsset).where(
                        StoryAsset.project_id == proj_row.id,
                        StoryAsset.status.in_(["pending", "failed"]),
                    )
                ).scalars().all()
            ]
        finally:
            db.close()
        for i, aid in enumerate(pending_assets):
            await report(0.005 + 0.07 * i / max(1, len(pending_assets)), f"生成素材设定图 {i + 1}/{len(pending_assets)}")
            try:
                await generate_asset_sheet(aid, runtime)
            except Exception as exc:  # noqa: BLE001
                warnings.append(f"素材设定图生成失败：{exc}")

    # 1. 出图（写实模型 + 英文提示词）
    for i, sid in enumerate(shot_ids):
        db = SessionLocal()
        shot = db.get(Shot, sid)
        need = force or not shot.image_url
        db.close()
        if not need:
            continue
        await report(0.09 + 0.2 * i / n, f"生成分镜图 {i + 1}/{n}")
        try:
            await generate_shot_image(sid, runtime)
        except Exception as exc:  # noqa: BLE001
            warnings.append(f"镜头 {i + 1} 出图失败：{exc}")

    # 2. 视频阶段：不再生成 TTS 配音；声音由视频模型随视频一起生成
    if with_videos:
        async def video_cb(p: float, msg: str) -> None:
            await report(0.30 + 0.59 * max(0.0, min(1.0, p)), msg)

        video_result = await generate_episode_videos(
            episode_id,
            runtime,
            {"force": force, "video_limit": video_limit},
            progress_cb=video_cb,
        )
        warnings += video_result.get("warnings", [])
        # 拒绝用缺视频/静音旧素材合成“看起来完成”的成片。
        db = SessionLocal()
        try:
            check_shots = db.execute(select(Shot).where(Shot.episode_id == episode_id)).scalars().all()
            missing = [s.no for s in check_shots if not s.video_url]
            if missing:
                raise ValueError(f"镜头 {missing} 还没有成功生成视频，拒绝合成成片")
            for s in check_shots:
                if not (s.dialogue or "").strip() or not s.video_url:
                    continue
                vp = _abs_from_url(s.video_url)
                if not vp.exists():
                    raise ValueError(f"镜头 {s.no} 视频文件不存在，拒绝合成")
                if runtime.get("video_audio", True):
                    if not await _probe_has_audio(vp):
                        raise ValueError(f"镜头 {s.no} 没有音轨，拒绝把静音视频合成成片")
                    peak = await _probe_audio_peak_db(vp)
                    if peak < -55:
                        raise ValueError(f"镜头 {s.no} 音轨近乎静音（{peak:.1f} dB），拒绝合成")
        finally:
            db.close()

    # 4. 合成
    async def assemble_cb(p: float, msg: str) -> None:
        await report(0.92 + 0.08 * p, msg)

    result = await assemble_episode(episode_id, runtime, progress_cb=assemble_cb)
    result["warnings"] = warnings + result.get("warnings", [])
    await report(1.0, "整集制作完成")
    return result
