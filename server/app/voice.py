"""角色固定音色：LLM 设计音色档案 + TTS 生成试听样本。

默认使用 RunningHub qwen-audio-3.1-tts-flash（69 个系统音色），
本地 Qwen3-TTS sidecar 作为备用。音色档案存到 StoryAsset.details["voice"]。
"""
from __future__ import annotations

import copy
import re
import subprocess
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .appearance import resolve_gender
from .config import get_settings
from .llm import make_script_llm
from .models import Project, Scene, Shot, StoryAsset
from .utils import extract_json

# 本地 Qwen3-TTS CustomVoice 备用音色（仅当 tts_provider=local 或没有 RunningHub Key 时使用）。
LOCAL_VOICE_PRESETS: dict[str, dict[str, str]] = {
    "Vivian": {"gender": "女", "label": "明亮细腻女声"},
    "Serena": {"gender": "女", "label": "成熟沉稳女声"},
    "Uncle_Fu": {"gender": "男", "label": "低沉磁性男声"},
    "Dylan": {"gender": "男", "label": "年轻清澈男声"},
    "Eric": {"gender": "男", "label": "稳重厚实男声"},
}

# RunningHub qwen-audio-3.1-tts-flash 的 69 个系统音色（来自 RunningHub 文档）。
_RUNNINGHUB_VOICE_ROWS: list[tuple[str, str, str]] = [
    ("yuxiaoyun_v3.1", "女", "于小云 · 元气、亲切、自然"),
    ("qiaoxiaojiao_v3.1", "女", "乔小娇 · 俏丽、可爱"),
    ("xiaxiaochen_v3.1", "女", "夏小晨 · 元气、明亮"),
    ("anmingyuan_v3.1", "男", "安明远 · 清亮、自然"),
    ("wenhuaiqing_v3.1", "女", "温怀清 · 清亮、柔和"),
    ("anxiaolan_v3.1", "女", "安小岚 · 清甜、纯净"),
    ("xieshurou_v3.1", "女", "谢舒柔 · 柔和、自然、知性"),
    ("baiqinglan_v3.1", "女", "白清岚 · 明亮、清纯"),
    ("xuyuyuan_v3.1", "女", "许玉远 · 知性、成熟、质感"),
    ("anruorou_v3.1", "女", "安若柔 · 气声、知性"),
    ("wenhuaizhi_v3.1", "女", "闻怀之 · 稳重、成熟"),
    ("xiaoxingzhi_v3.1", "女", "萧行之 · 端庄、贵气"),
    ("guyunshu_v3.1", "女", "顾云舒 · 成熟、稳重"),
    ("huozhuoshi_v3.1", "男", "霍拙石 · 清亮"),
    ("yeqinghe_v3.1", "女", "叶清禾 · 亲切、温柔"),
    ("yunhuanhuan_v3.1", "女", "云欢欢 · 高亢、热情"),
    ("xuxiaoqiao_v3.1", "女", "徐小俏 · 自然、俏皮"),
    ("baianran_v3.1", "女", "白安然 · 低沉、浑厚、气声"),
    ("xuyanchu_v3.1", "女", "许言初 · 沉稳、磁性"),
    ("yezhiqing_v3.1", "女", "叶知晴 · 轻快、自然"),
    ("andi_v3.1", "男", "安迪 · ABC 口音"),
    ("anyuqing_v3.1", "女", "安语晴 · 甜妹"),
    ("linxiaoling_v3.1", "女", "林小灵 · 甜妹"),
    ("longfeifei_v3.1", "女", "龙菲菲 · 甜妹"),
    ("longjing_v3.1", "女", "龙婧 · 质感、沉稳"),
    ("longqiang_v3.1", "女", "龙嫱 · 浪漫、风情"),
    ("longyan_v3.1", "女", "龙颜 · 温暖、自然、亲切"),
    ("longxiaobai_v3.1", "女", "龙小白 · 磁性、质感"),
    ("longyue_v3.1", "女", "龙悦 · 温暖、磁性"),
    ("longcheng_v3.1", "男", "龙橙 · 智慧、磁性"),
    ("longlaotie_v3.1", "男", "龙老铁 · 东北、直率"),
    ("longshao_v3.1", "男", "龙邵 · 积极、元气"),
    ("longshu_v3.1", "男", "龙书 · 沉稳、磁性"),
    ("longze_v3.1", "男", "龙泽 · 温暖、元气、自然"),
    ("longhao_v3.1", "男", "龙浩 · 多情、忧郁"),
    ("longjin_v3.1", "男", "龙津 · 优雅、温润"),
    ("longnan_v3.1", "男", "龙楠 · 睿智"),
    ("longshuo_v3.1", "男", "龙硕 · 博才、干练"),
    ("longtian_v3.1", "男", "龙天 · 磁性、理智"),
    ("longxiaocheng_v3.1", "男", "龙小诚 · 磁性、低音"),
    ("longke_v3.1", "男", "龙可 · 童声、懵懂"),
    ("loongbella_v3.1", "女", "Bella · 干练、磁性、知性"),
    ("longanyuanfei_v3.1", "女", "龙安元妃 · 高傲妃子音"),
    ("longjielidou_v3.1", "男", "龙杰力豆 · 天真男童音"),
    ("longanlingxi_v3.1", "女", "龙安灵希 · 可爱甜美音"),
    ("longhuohuo_v3.1", "男", "龙火火 · 顽皮少年音"),
    ("longyingtao_v3.1", "女", "龙应桃 · 温柔淡定女"),
    ("longanya_v3.1", "女", "龙安雅 · 高雅气质女"),
    ("longwan_v3.1", "女", "龙婉 · 细腻柔声女"),
    ("longxing_v3.1", "女", "龙星 · 温婉邻家女"),
    ("longhua_v3.1", "女", "龙华 · 元气甜美女"),
    ("longhan_v3.1", "男", "龙寒 · 温暖痴情男"),
    ("longanzhi_v3.1", "男", "龙安智 · 睿智轻熟男"),
    ("longzhe_v3.1", "男", "龙哲 · 呆板大暖男"),
    ("longanyang_v3.1", "男", "龙安洋 · 阳光大男孩"),
    ("libai_v3.1", "男", "李白 · 古代诗仙男"),
    ("longling_v3.1", "女", "龙铃 · 稚气呆板女"),
    ("longniuniu_v3.1", "男", "龙牛牛 · 阳光男童声"),
    ("longshanshan_v3.1", "男", "龙闪闪 · 戏剧化童声"),
    ("longpaopao_v3.1", "女", "龙泡泡 · 飞天泡泡音"),
    ("loongstella_v3.1", "女", "loongstella · 飒爽利落女"),
    ("longyuan_v3.1", "女", "龙媛 · 温暖治愈女"),
    ("longmiao_v3.1", "女", "龙妙 · 抑扬顿挫女"),
    ("longsanshu_v3.1", "男", "龙三叔 · 沉稳质感男"),
    ("longanli_v3.1", "女", "龙安莉 · 利落从容女"),
    ("longanwen_v3.1", "女", "龙安温 · 优雅知性女"),
    ("longanlang_v3.1", "男", "龙安朗 · 清爽利落男"),
    ("longxiaoxia_v3.1", "女", "龙小夏 · 沉稳权威女"),
    ("longanchong_v3.1", "男", "龙安冲 · 激情推销男"),
]
RUNNINGHUB_VOICE_PRESETS: dict[str, dict[str, str]] = {
    vid: {"gender": gender, "label": label}
    for vid, gender, label in _RUNNINGHUB_VOICE_ROWS
}

# 兼容旧代码的名字
VOICE_PRESETS = LOCAL_VOICE_PRESETS
FEMALE_VOICES = [k for k, v in LOCAL_VOICE_PRESETS.items() if v["gender"] == "女"]
MALE_VOICES = [k for k, v in LOCAL_VOICE_PRESETS.items() if v["gender"] == "男"]


def _tts_provider(runtime: dict[str, Any]) -> str:
    provider = str(runtime.get("tts_provider") or "").strip().lower()
    try:
        from .runninghub import available as runninghub_available

        if provider == "local":
            return "local"
        if provider in ("runninghub", "qwen_design") or not provider:
            return ("qwen_design" if provider == "qwen_design" else "runninghub") if runninghub_available() else "local"
    except Exception:
        pass
    return "local"


def _voice_presets(provider: str) -> dict[str, dict[str, str]]:
    # qwen_design 也要先让 LLM 给出结构化的音色/表演指令；最终音色由 instruct 文本定制。
    if provider in ("runninghub", "qwen_design"):
        return RUNNINGHUB_VOICE_PRESETS
    return LOCAL_VOICE_PRESETS


def voice_gender(asset: StoryAsset) -> str:
    # 与图片生成共用同一套性别判定：原文明确性别优先，其次才看姓名/身份线索。
    return resolve_gender(asset.name or "", asset.description or "", asset.appearance)


def _clean_name(name: Any) -> str:
    return re.sub(r"\s+", " ", str(name or "").strip())


def _sample_line(db: Session, project: Project, character: str) -> str:
    """优先取本项目中该角色已经写好的台词，作为 TTS 试听样本。"""
    wanted = _clean_name(character)
    lines: list[str] = []
    shots = db.execute(
        select(Shot).where(Shot.project_id == project.id).order_by(Shot.no)
    ).scalars().all()
    for shot in shots:
        raw = (shot.dialogue or "").strip()
        for part in re.split(r"\n+| / ", raw):
            m = re.match(r"^([^：:]{1,24})[：:]\s*(.+)$", part.strip())
            if not m:
                continue
            who = _clean_name(m.group(1))
            text = _clean_name(m.group(2)).strip("“”\"'「」 ")
            if (who == wanted or wanted in who) and 4 <= len(text) <= 90:
                lines.append(text)
    if not lines:
        scenes = db.execute(
            select(Scene).where(Scene.project_id == project.id).order_by(Scene.no)
        ).scalars().all()
        for scene in scenes:
            for d in scene.dialogue or []:
                if not isinstance(d, dict):
                    continue
                who = _clean_name(d.get("character"))
                text = _clean_name(d.get("text")).strip("“”\"'「」 ")
                if (who == wanted or wanted in who) and 4 <= len(text) <= 90:
                    lines.append(text)
    # 选一句最能体现人物语气的中短句
    if lines:
        return sorted(lines, key=lambda x: (abs(len(x) - 24), len(x)))[0]
    return f"我是{wanted or '这个角色'}，这是我的固定音色。"


async def _design_profile(
    db: Session,
    project: Project,
    asset: StoryAsset,
    runtime: dict[str, Any],
    used_voices: set[str],
    provider: str,
) -> dict[str, Any]:
    name = asset.name or "角色"
    gender = voice_gender(asset)
    presets = _voice_presets(provider)
    allowed = [k for k, v in presets.items() if v["gender"] == gender]
    available = [v for v in allowed if v not in used_voices] or allowed
    sample_line = _sample_line(db, project, name)
    app = asset.appearance if isinstance(asset.appearance, dict) else {}
    novel = app.get("novel") if isinstance(app.get("novel"), dict) else {}
    age = str(novel.get("age") or "").strip()
    desc = (asset.description or "").strip()[:500]
    voice_info = "\n".join(
        f"- {k}：{v['gender']}声，{v['label']}" for k, v in presets.items() if k in allowed
    )
    if provider == "qwen_design":
        provider_label = "RunningHub Qwen3 TTS 声音设计（按文字描述定制音色）"
    elif provider == "runninghub":
        provider_label = "RunningHub qwen-audio-3.1-tts-flash"
    else:
        provider_label = "本地 Qwen3-TTS CustomVoice"
    prompt = f"""你是短剧声音导演。请为角色设计固定音色，并选择最合适的 TTS 音色。
角色：{name}
性别：{gender}
年龄/年龄段：{age or '未明确'}
人物描述：{desc or '未提供'}
参考台词：{sample_line}
音色提供方：{provider_label}
可选 TTS 音色（只能从下面的列表里选一个）：
{voice_info}
已分配给本项目其他角色的音色：{'、'.join(sorted(used_voices)) or '无'}
请优先选择尚未使用的音色；如果同性别音色已经用完，可以复用，但必须用不同的音色/语气描述区分。
角色音色要求：稳定、可复现，能让观众一耳朵区分不同角色；贴合年龄、身份、性格和剧中处境。
instruct 会直接传给 TTS / 声音设计模型，请用中文写清：性别、年龄感、音高、音色质感、语速、口吻、情绪控制、停顿方式；RunningHub 只接受 500 字以内；不要写剧情、不要写“参考图”。

只输出合法 JSON：
{{"voice":"上面可选列表中的一个 voice 值",
  "display_name":"中文音色名，如 克制低哑的青年音",
  "timbre":"音色质感，20字内",
  "pace":"语速与节奏，20字内",
  "instruct":"给 TTS 的完整中文音色指导，80-180字",
  "sample_text":"适合试听的一句台词，尽量沿用参考台词",
  "reason":"选择理由，40字内"}}"""
    try:
        llm = make_script_llm(runtime)
        raw = await llm.chat(
            [{"role": "system", "content": "你是资深短剧声音导演，严格输出合法 JSON。"}, {"role": "user", "content": prompt}],
            temperature=0.45,
            json_mode=True,
            num_ctx=16000,
            num_predict=1200,
            timeout=240.0,
        )
        data = extract_json(raw)
        if not isinstance(data, dict):
            raise ValueError("voice design JSON 不是对象")
    except Exception:
        chosen = available[0]
        data = {
            "voice": chosen,
            "display_name": f"{presets[chosen]['label']}·{name}",
            "timbre": presets[chosen]["label"],
            "pace": "自然语速",
            "instruct": f"{gender}性，{presets[chosen]['label']}，贴合{name}的人物年龄和性格，口播自然，不播音腔。",
            "sample_text": sample_line,
            "reason": "按角色性别与可用音色自动分配",
        }
    voice = str(data.get("voice") or "").strip()
    if voice not in allowed:
        voice = available[0]
    if voice in used_voices and len(available) == 1:
        pass
    elif voice in used_voices and [v for v in allowed if v not in used_voices]:
        # 避免无必要复用，优先使用尚未使用的同性别音色
        voice = [v for v in allowed if v not in used_voices][0]
    display_name = str(data.get("display_name") or f"{presets[voice]['label']}·{name}").strip()[:60]
    instruct = str(data.get("instruct") or "").strip()[:300]
    if len(instruct) < 10:
        instruct = f"{gender}性，{presets[voice]['label']}，贴合{name}的年龄和性格，语气自然，口播清晰，不播音腔。"
    sample_text = str(data.get("sample_text") or sample_line).strip() or sample_line
    if len(sample_text) > 120:
        sample_text = sample_text[:120]
    return {
        "voice": voice,
        "display_name": display_name,
        "gender": gender,
        "age": age,
        "timbre": str(data.get("timbre") or presets[voice]["label"]).strip()[:60],
        "pace": str(data.get("pace") or "").strip()[:60],
        "instruct": instruct,
        "sample_text": sample_text,
        "reason": str(data.get("reason") or "").strip()[:160],
        "source": "tts_voice_design",
        "provider": provider,
        "status": "designing",
    }


async def design_asset_voice(
    db: Session,
    asset: StoryAsset,
    runtime: dict[str, Any],
    *,
    force: bool = False,
    used_voices: set[str] | None = None,
) -> dict[str, Any]:
    """为一个角色设计音色并合成试听 WAV，写入 details.voice。"""
    if asset.type != "character":
        raise ValueError("只有角色素材可以设计音色")
    project = db.get(Project, asset.project_id)
    if project is None:
        raise ValueError("项目不存在")
    provider = _tts_provider(runtime)
    old = (asset.details or {}).get("voice") if isinstance((asset.details or {}).get("voice"), dict) else {}
    old_provider = str(old.get("provider") or ("local" if old.get("voice") in LOCAL_VOICE_PRESETS else "")).strip()
    if old.get("status") == "ready" and old.get("sample_url") and old_provider == provider and not force:
        return {"asset_id": asset.id, "name": asset.name, "voice": old, "skipped": True}

    used = set(used_voices or set())
    # 当前角色旧音色不占用已用集合，重新设计时释放
    used.discard(str(old.get("voice") or ""))
    reuse_custom = bool(
        provider == "qwen_design"
        and old.get("instruct")
        and old.get("sample_text")
        and old.get("display_name")
    )
    if reuse_custom:
        # 重新生成音色样本时保留已经确认过的音色文字描述/试听台词，只重做定制音频。
        profile = copy.deepcopy(old)
        profile["voice"] = "qwen3_design"
        profile["provider"] = "qwen_design"
        profile["status"] = "designing"
    else:
        profile = await _design_profile(db, project, asset, runtime, used, provider)
        if provider == "qwen_design":
            profile["voice"] = "qwen3_design"
    profile["designed_at"] = datetime.now(timezone.utc).isoformat()
    if provider == "qwen_design":
        profile["model"] = "qwen3-tts-voice-design"
    elif provider == "runninghub":
        profile["model"] = str(runtime.get("runninghub_tts_model") or "qwen-audio-3.1-tts-flash")
    else:
        profile["model"] = str(runtime.get("tts_model") or "Qwen/Qwen3-TTS-12Hz-0.6B-CustomVoice")
    profile["provider"] = provider
    profile["sample_url"] = ""
    profile["error"] = ""

    settings = get_settings()
    settings.ensure_dirs()
    out_dir = settings.media_path / project.id / "assets" / asset.id / "voice"
    out_dir.mkdir(parents=True, exist_ok=True)
    sample_path = out_dir / ("voice_sample.mp3" if provider in ("runninghub", "qwen_design") else "voice_sample.wav")
    try:
        if provider == "qwen_design":
            from .runninghub_tts import design_voice

            audio, meta = await design_voice(
                profile["sample_text"],
                profile["instruct"],
                runtime,
            )
            flac_path = out_dir / "voice_sample.flac"
            flac_path.write_bytes(audio)
            profile["task_id"] = meta.get("task_id") or ""
            profile["request_url"] = meta.get("url") or ""
            # 声音设计接口返回 FLAC；浏览器播放与后续上传统一用 MP3。
            try:
                mp3_path = out_dir / "voice_sample.mp3"
                subprocess.run(
                    [
                        get_settings().ffmpeg_bin,
                        "-y",
                        "-hide_banner",
                        "-loglevel",
                        "error",
                        "-i",
                        str(flac_path),
                        "-codec:a",
                        "libmp3lame",
                        "-q:a",
                        "2",
                        str(mp3_path),
                    ],
                    check=True,
                    timeout=120,
                )
                sample_path = mp3_path
            except Exception:
                sample_path = flac_path
        elif provider == "runninghub":
            from .runninghub_tts import synthesize_tts

            audio, meta = await synthesize_tts(
                profile["sample_text"],
                profile["voice"],
                profile["instruct"],
                runtime,
            )
            profile["task_id"] = meta.get("task_id") or ""
            profile["request_url"] = meta.get("url") or ""
            sample_path.write_bytes(audio)
        else:
            from .media_service import _tts_bytes

            audio = await _tts_bytes(profile["sample_text"], profile["voice"], profile["instruct"], runtime)
            sample_path.write_bytes(audio)
        from .media_service import _media_url

        profile["sample_url"] = _media_url(sample_path)
        profile["status"] = "ready"
    except Exception as exc:  # noqa: BLE001
        profile["status"] = "failed"
        profile["error"] = str(exc)[:400]

    details = copy.deepcopy(asset.details or {})
    details["voice"] = profile
    asset.details = details
    db.commit()
    return {"asset_id": asset.id, "name": asset.name, "voice": profile, "skipped": False}


async def design_project_voices(
    project_id: str,
    runtime: dict[str, Any],
    *,
    force: bool = False,
    progress_cb: Any = None,
) -> dict[str, Any]:
    """批量设计项目内所有角色音色。"""
    from .db import SessionLocal

    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if project is None:
            raise ValueError("项目不存在")
        chars = db.execute(
            select(StoryAsset)
            .where(StoryAsset.project_id == project_id, StoryAsset.type == "character")
            .order_by(StoryAsset.name)
        ).scalars().all()
        provider = _tts_provider(runtime)
        used: set[str] = set()
        for a in chars:
            v = (a.details or {}).get("voice") if isinstance((a.details or {}).get("voice"), dict) else {}
            old_provider = str(v.get("provider") or ("local" if v.get("voice") in LOCAL_VOICE_PRESETS else "")).strip()
            if v.get("status") == "ready" and v.get("voice") and old_provider == provider:
                used.add(str(v["voice"]))
        results = []
        total = len(chars)
        for i, asset in enumerate(chars):
            if progress_cb:
                await progress_cb(i / max(1, total), f"设计角色音色 {i + 1}/{total}：{asset.name}")
            try:
                res = await design_asset_voice(db, asset, runtime, force=force, used_voices=used)
                if res.get("voice", {}).get("status") == "ready":
                    used.add(str(res["voice"].get("voice") or ""))
                results.append({"ok": True, **res})
            except Exception as exc:  # noqa: BLE001
                db.rollback()
                results.append({"ok": False, "asset_id": asset.id, "name": asset.name, "error": str(exc)[:300]})
        if progress_cb:
            await progress_cb(1.0, f"角色音色设计完成：{sum(1 for r in results if r.get('ok'))}/{total}")
        return {
            "total": total,
            "designed": sum(1 for r in results if r.get("ok") and not r.get("skipped")),
            "ready": sum(1 for r in results if (r.get("voice") or {}).get("status") == "ready"),
            "failed": sum(1 for r in results if not r.get("ok")),
            "results": results,
        }
    finally:
        db.close()


def voice_profiles(db: Session, project_id: str, names: list[str] | None = None) -> list[dict[str, Any]]:
    """供剧本/分镜/导演提示词读取的固定音色档案。"""
    rows = db.execute(
        select(StoryAsset)
        .where(StoryAsset.project_id == project_id, StoryAsset.type == "character")
        .order_by(StoryAsset.name)
    ).scalars().all()
    wanted = {_clean_name(n) for n in names} if names is not None else None
    out: list[dict[str, Any]] = []
    for a in rows:
        if wanted is not None:
            an = _clean_name(a.name)
            if an not in wanted and not any(an in w or w in an for w in wanted if w):
                continue
        v = (a.details or {}).get("voice") if isinstance((a.details or {}).get("voice"), dict) else None
        if not v or v.get("status") != "ready":
            continue
        out.append({"asset_id": a.id, "name": a.name, **v})
    return out


def voice_block_text(profiles: list[dict[str, Any]]) -> str:
    if not profiles:
        return ""
    lines = ["【角色固定音色（后续所有台词/分镜必须沿用，不要自行改变）】"]
    for p in profiles:
        lines.append(
            f"- {p.get('name')}：{p.get('display_name') or p.get('voice')}，"
            f"TTS={p.get('voice')}，{p.get('instruct')}"
        )
    return "\n".join(lines)
