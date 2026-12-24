"""人物样貌系统：从小说抽取样貌字段、按身份补全（明确标注非原文）、生成英文造型提示词。"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .llm import OllamaClient
from .models import Chapter, StoryAsset, Entity
from .utils import extract_json

FEMALE_KW = (
    "女", "她", "小姐", "夫人", "姑娘", "姐姐", "母亲", "女儿", "娘", "婆", "妈", "妹", "妃", "妻",
    "姑", "姨", "嫂", "妇",
)
APPEARANCE_KEYS = ("gender", "age", "face", "hair", "build", "clothing", "features", "summary", "summary_en", "evidence")
PLAIN = {"gender", "age", "face", "hair", "build"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean(v: Any, limit: int = 300) -> str:
    if v is None:
        return ""
    s = str(v).strip()
    if s.lower() in {"未知", "不详", "未提及", "none", "null", "n/a", "无", "不明", ""}:
        return ""
    return s[:limit]


def _as_list(v: Any, limit: int = 12) -> list[str]:
    if v is None:
        return []
    if isinstance(v, str):
        raw = [x.strip() for x in re.split(r"[,，、;；\n]", v) if x.strip()]
    elif isinstance(v, list):
        raw = [str(x).strip() for x in v if str(x).strip()]
    else:
        raw = [str(v).strip()]
    out: list[str] = []
    for x in raw:
        if x.lower() in {"未知", "不详", "未提及", "none", "null", "n/a", "无", "不明"}:
            continue
        if x not in out:
            out.append(x[:200])
        if len(out) >= limit:
            break
    return out


def empty_novel_appearance() -> dict[str, Any]:
    return {
        "gender": "", "age": "", "face": "", "hair": "", "build": "", "clothing": "",
        "features": [], "summary": "", "summary_en": "", "evidence": [], "has_description": False,
    }


def empty_appearance() -> dict[str, Any]:
    return {"novel": empty_novel_appearance(), "inferred": {}, "source": "none", "updated_at": ""}


def normalize_novel_appearance(raw: Any) -> dict[str, Any]:
    """把模型返回/已存的样貌数据规整为统一结构。只接收小说原文能支撑的内容。"""
    if not isinstance(raw, dict):
        return empty_novel_appearance()
    for wrapper in ("appearance", "novel", "novel_appearance", "外貌", "样貌", "长相"):
        if isinstance(raw.get(wrapper), dict):
            raw = raw[wrapper]
            break
    out = empty_novel_appearance()
    out["gender"] = _clean(raw.get("gender") or raw.get("性别"), 40)
    out["age"] = _clean(raw.get("age") or raw.get("年龄") or raw.get("年纪"), 80)
    out["face"] = _clean(raw.get("face") or raw.get("脸型") or raw.get("五官") or raw.get("长相"), 200)
    out["hair"] = _clean(raw.get("hair") or raw.get("发型") or raw.get("头发"), 200)
    out["build"] = _clean(raw.get("build") or raw.get("身材") or raw.get("体态"), 120)
    out["clothing"] = _clean(raw.get("clothing") or raw.get("服饰") or raw.get("衣着") or raw.get("穿戴"), 300)
    out["features"] = _as_list(raw.get("features") or raw.get("特征") or raw.get("标志性特征"))
    out["summary"] = _clean(raw.get("summary") or raw.get("外貌概括") or raw.get("概述") or raw.get("描述"), 400)
    out["summary_en"] = _clean(raw.get("summary_en") or raw.get("english") or raw.get("英文概括"), 600)
    out["evidence"] = _as_list(raw.get("evidence") or raw.get("quotes") or raw.get("原文") or raw.get("依据"))
    if not out["summary"]:
        bits = [out["gender"], out["age"], out["face"], out["hair"], out["build"], out["clothing"]]
        bits += out["features"]
        built = "，".join(x for x in bits if x)
        if built:
            out["summary"] = built[:400]
    out["has_description"] = bool(
        out["summary"] or out["summary_en"] or out["evidence"] or out["features"]
        or any(out[k] for k in ("gender", "age", "face", "hair", "build", "clothing"))
    )
    return out


def _merge_text(a: str, b: str, limit: int = 400) -> str:
    a = (a or "").strip()
    b = (b or "").strip()
    if not b:
        return a
    if not a:
        return b[:limit]
    if b in a:
        return a[:limit]
    if a in b:
        return b[:limit]
    return (a + "；" + b)[:limit]


_APPEARANCE_EVIDENCE_RE = re.compile(
    r"脸|面|眉|眼|鼻|唇|肤|肤|容|神情|表情|颧|下巴|发|鬓|辫|髻|胡|须|高|矮|胖|瘦|身材|体态|肩|腰|"
    r"衣|穿|裙|裤|靴|鞋|帽|褂|袍|衫|旗袍|围巾|眼镜|饰|戴|披|年|岁|年轻|少年|青年|中年|老|稚|男|女|他|她|先生|小姐|姑娘"
)


_VISUAL_RE = re.compile(
    r"脸|面|眉|眼|鼻|唇|肤|容|神情|表情|颧|下巴|发|鬓|辫|髻|胡|须|高|矮|胖|瘦|身材|体态|肩|腰|"
    r"衣|穿|裙|裤|靴|鞋|帽|褂|袍|衫|旗袍|围巾|眼镜|饰|戴|披|年|岁|年轻|少年|青年|中年|老|稚|疤|痣"
)
_TRANSIENT_RE = re.compile(
    r"说|问|答|喊|笑|哭|红着|皱眉|低头|抬头|抬眸|看|望|站|坐|走|跑|递|拿|握|发抖|颤|转身|点头|摇头|"
    r"沉默|叹|目光|盯|端来|接过|回头|开口|想起|发现"
)


def _clean_clauses(text: str, *, visual_only: bool = True) -> str:
    out: list[str] = []
    for seg in re.split(r"[；;。\n]", str(text or "")):
        seg = seg.strip(" ，,")
        if not seg:
            continue
        if visual_only and not _VISUAL_RE.search(seg):
            continue
        if _TRANSIENT_RE.search(seg):
            continue
        if seg not in out:
            out.append(seg)
    return "；".join(out)


def filter_novel_appearance(raw: Any) -> dict[str, Any]:
    """过滤掉动作/道具/转瞬表情，只保留稳定外貌，并要求有原文证据。"""
    app = normalize_novel_appearance(raw)
    evidence: list[str] = []
    for ev in app.get("evidence") or []:
        for seg in re.split(r"[；;。！？!?\n]", str(ev)):
            seg = seg.strip()
            if not seg:
                continue
            if _VISUAL_RE.search(seg) and not _TRANSIENT_RE.search(seg):
                if seg not in evidence:
                    evidence.append(seg)
    if not evidence:
        return empty_novel_appearance()
    app["evidence"] = evidence[:12]
    app["gender"] = _clean(app.get("gender"), 40)  # 性别允许由原文代词/称呼得出
    for field in ("age", "face", "hair", "build", "clothing"):
        app[field] = _clean_clauses(app.get(field), visual_only=True)
    app["features"] = [x for x in (_clean_clauses(f, visual_only=True) for f in app.get("features") or []) if x][:10]
    # 只用清理后的字段重建概括，避免模型把动作写进 summary
    bits: list[str] = []
    if app.get("gender"):
        bits.append(app["gender"])
    for label, key in (("年龄", "age"), ("脸", "face"), ("发型", "hair"), ("身材", "build"), ("服饰", "clothing")):
        if app.get(key):
            bits.append(f"{label}：{app[key]}")
    if app.get("features"):
        bits.append("特征：" + "、".join(app["features"]))
    app["summary"] = "；".join(bits)[:400]
    app["summary_en"] = ""  # 统一走后续翻译，避免模型把动作/对白混进英文
    visual_fields = any(app.get(k) for k in ("age", "face", "hair", "build", "clothing", "features"))
    app["has_description"] = bool(visual_fields and evidence)
    return app


def merge_novel_appearance(a: Any, b: Any) -> dict[str, Any]:
    a = normalize_novel_appearance(a)
    b = normalize_novel_appearance(b)
    out = {k: _merge_text(a.get(k, ""), b.get(k, ""), 300 if k == "clothing" else 400)
           for k in ("gender", "age", "face", "hair", "build", "clothing", "summary", "summary_en")}
    out["features"] = list(dict.fromkeys((a.get("features") or []) + (b.get("features") or [])))[:16]
    out["evidence"] = list(dict.fromkeys((a.get("evidence") or []) + (b.get("evidence") or [])))[:16]
    out["has_description"] = bool(
        out["summary"] or out["summary_en"] or out["evidence"] or out["features"]
        or any(out[k] for k in ("gender", "age", "face", "hair", "build", "clothing"))
    )
    return out


def _gender_hint(appearance: Any, name: str, description: str) -> str:
    app = appearance if isinstance(appearance, dict) else {}
    novel = app.get("novel") if isinstance(app.get("novel"), dict) else {}
    g = str(novel.get("gender") or "").strip().lower()
    if g in ("女", "female", "woman"):
        return "女"
    if g in ("男", "male", "man"):
        return "男"
    return ""


_FEMALE_NAME_TOKENS = ("婶", "嫂", "婆", "妈", "娘", "姐", "妹", "姑", "姨", "妇", "妃", "妻", "小姐", "夫人", "姑娘", "太太", "女士", "公主", "母亲", "伯母")
_MALE_NAME_TOKENS = ("叔", "伯", "爷", "哥", "弟", "兄", "先生", "少爷", "公子", "老爷", "爹", "爸", "父亲")
_MALE_RELATION_RE = re.compile(r"之(?:兄|弟|子|夫|婿)|亲哥|亲兄|亲弟|胞兄|胞弟|兄长|丈夫")
_FEMALE_RELATION_RE = re.compile(r"之(?:妹|姐|女|妻)|姐姐|妹妹|母亲")


def _name_gender(name: str) -> str:
    s = str(name or "")
    female = any(k in s for k in _FEMALE_NAME_TOKENS)
    male = any(k in s for k in _MALE_NAME_TOKENS)
    if female and not male:
        return "女"
    if male and not female:
        return "男"
    return ""


def _is_female(name: str, description: str, gender_hint: str = "") -> bool:
    if gender_hint in ("女", "男"):
        return gender_hint == "女"
    by_name = _name_gender(name)
    if by_name:
        return by_name == "女"
    desc = str(description or "")
    if _MALE_RELATION_RE.search(desc):
        return False
    if _FEMALE_RELATION_RE.search(desc):
        return True
    text = f"{name} {desc}"
    # 亲属关系词不代表本人性别（“小满担心母亲”不能把小满判成女性）
    for word in ("母亲", "父亲", "妹妹", "姐姐", "哥哥", "弟弟", "兄妹", "兄弟", "夫妻", "女儿", "儿子", "妻子", "丈夫"):
        text = text.replace(word, "")
    return any(k in text for k in FEMALE_KW)


def resolve_gender(name: str, description: str, appearance: Any = None) -> str:
    """统一性别判定：姓名称呼 > 描述中的明确亲缘指称 > 原文性别 > 文本线索。"""
    by_name = _name_gender(name)
    if by_name:
        return by_name
    desc = str(description or "")
    if _MALE_RELATION_RE.search(desc):
        return "男"
    if _FEMALE_RELATION_RE.search(desc):
        return "女"
    return "女" if _is_female(name, description, _gender_hint(appearance, name, description)) else "男"


def _season_clause(season: str) -> str:
    return "winter" if season == "winter" else ("summer" if season == "summer" else "")


def infer_profile(name: str, description: str, gender_hint: str = "", age_hint: str = "") -> tuple[str, str, dict[str, Any]]:
    """按身份/性别/年龄补充造型设计。明确是推断，不是原文。"""
    text = f"{name} {description or ''}"
    female = _is_female(name, description, gender_hint)

    # 角色素材描述可能是多次抽取拼接的；职责/身份只取第一段最原始的描述，
    # 避免把“小满的母亲”之后合并进来的“账房”等噪声当成主身份。
    role_text = (description or "").strip()[:140]

    def role_of() -> str:
        if any(k in role_text for k in ("账房", "账务", "管账")):
            return "bookkeeper"
        if female and re.search(r"[^，。；\s]{1,8}的母亲", role_text):
            return "mother"
        if any(k in role_text for k in ("聚味楼", "酒楼", "饭馆", "餐馆", "饭庄")):
            return "restaurant"
        if any(k in role_text for k in ("巡长", "巡警", "警长", "警官", "警局", "警察")):
            return "police"
        if "客栈" in role_text or ("掌柜" in role_text and not any(k in role_text for k in ("药", "账", "医"))):
            return "innkeeper"
        # 学医/医专/院长优先于「掌柜」，否则医生会被误判成药堂老板
        if any(k in role_text for k in ("院长", "医院负责人", "主任", "导师")):
            return "doctor_senior"
        if any(k in role_text for k in ("医生", "大夫", "学医", "医术", "医院", "医专", "医学")):
            return "doctor"
        if "掌柜" in role_text and any(k in role_text for k in ("药", "医")):
            return "apothecary"
        if any(k in role_text for k in ("商人", "老板", "东家", "商行")):
            return "merchant"
        return "default"

    key = role_of()
    if key == "police":
        if female:
            prof = {
                "role_zh": "警局巡长", "role_en": "police captain",
                "gender": "女", "gender_en": "woman", "age": "三十多岁", "age_en": "in her 30s",
                "face": "瘦削瓜子脸，眉眼锋利，神情严肃", "face_en": "a lean oval face with sharp eyes and a stern expression",
                "hair": "黑色头发束在警帽下，鬓角利落", "hair_en": "black hair tucked under a peaked cap",
                "build": "身形高挑挺拔", "build_en": "tall, upright build",
                "features": ["警帽", "短靴"], "features_en": ["peaked police cap", "short boots"],
                "clothing_winter": "深藏青色厚警服大衣，大檐警帽，黑色皮靴", "clothing_winter_en": "a dark navy padded police overcoat, dark navy uniform, peaked police cap and black leather boots",
                "clothing_summer": "深藏青色警服，大檐警帽，黑色皮鞋", "clothing_summer_en": "a dark navy police uniform, peaked police cap and black leather shoes",
            }
        else:
            prof = {
                "role_zh": "警局巡长", "role_en": "police captain",
                "gender": "男", "gender_en": "man", "age": "四十多岁", "age_en": "in his 40s",
                "face": "瘦削方脸，颧骨和下颌线明显，神情严厉", "face_en": "a lean square face with prominent cheekbones and jaw, stern expression",
                "hair": "黑色短发，鬓角略花白", "hair_en": "short black hair with greying temples",
                "build": "身形精瘦，站姿笔挺", "build_en": "lean, upright build",
                "features": ["短须", "大檐警帽"], "features_en": ["a thin moustache", "peaked police cap"],
                "clothing_winter": "深藏青色厚警服大衣，藏青警服，大檐警帽，黑色皮靴", "clothing_winter_en": "a dark navy padded police overcoat over a dark navy police uniform, a peaked police cap and black leather boots",
                "clothing_summer": "深藏青色警服，大檐警帽，黑色皮鞋", "clothing_summer_en": "a dark navy police uniform, peaked police cap and black leather shoes",
            }
    elif key == "bookkeeper":
        prof = {
            "role_zh": "账房先生" if not female else "账房", "role_en": "bookkeeper",
            "gender": "女" if female else "男", "gender_en": "woman" if female else "man",
            "age": "四十多岁", "age_en": "in their 40s",
            "face": "瘦长脸，眉眼精明，眼角有细纹", "face_en": "a lean face with shrewd eyes and fine crow's feet",
            "hair": "黑色头发梳得整齐，鬓角微白" if not female else "黑发挽成利落的发髻",
            "hair_en": "neat dark hair with greying temples" if not female else "dark hair in a neat bun",
            "build": "中等偏瘦，站姿略前倾", "build_en": "medium-lean build, leaning slightly forward",
            "features": [], "features_en": [],
            "clothing_winter": "深蓝色厚棉长衫，外罩深色马甲，黑棉鞋", "clothing_winter_en": "a dark blue padded long gown under a dark vest and black cloth shoes",
            "clothing_summer": "深蓝色长衫，深色马甲，黑布鞋", "clothing_summer_en": "a dark blue cotton long gown under a dark vest and black cloth shoes",
        }
    elif key == "restaurant":
        prof = {
            "role_zh": "女掌柜" if female else "掌柜", "role_en": "restaurant proprietor",
            "gender": "女" if female else "男", "gender_en": "woman" if female else "man",
            "age": "四十多岁", "age_en": "in their 40s",
            "face": "圆中带方的脸，眉眼精明干练", "face_en": "a round-square face with shrewd, capable eyes",
            "hair": "黑发挽成发髻，鬓角微霜" if female else "黑色短发，鬓角微白",
            "hair_en": "dark hair in a bun with greying temples" if female else "short dark hair with greying temples",
            "build": "身材利落，肩背挺直", "build_en": "trim, upright build",
            "features": [], "features_en": [],
            "clothing_winter": "深色厚棉袄，系深色围裙，棉裤，黑棉鞋", "clothing_winter_en": "a dark padded cotton jacket with a dark apron, padded trousers and black cloth shoes",
            "clothing_summer": "深色棉布上衣，系围裙，深色长裤，黑布鞋", "clothing_summer_en": "a dark cotton top with an apron, dark trousers and black cloth shoes",
        }
    elif key == "mother":
        prof = {
            "role_zh": "母亲", "role_en": "mother",
            "gender": "女", "gender_en": "woman",
            "age": "四十多岁", "age_en": "in her 40s",
            "face": "眉眼疲惫而坚韧，颧骨上有旧疤", "face_en": "a tired but resilient face with an old scar on the cheekbone",
            "hair": "黑发夹白，盘成旧式发髻", "hair_en": "dark hair shot with grey in an old-fashioned bun",
            "build": "清瘦，肩背微驼", "build_en": "thin build with slightly stooped shoulders",
            "features": ["手背旧疤"], "features_en": ["an old scar on the back of the hand"],
            "clothing_winter": "深色厚棉袄，旧围裙，棉裤，黑棉鞋", "clothing_winter_en": "a dark padded cotton jacket with an old apron, padded trousers and black cloth shoes",
            "clothing_summer": "深色棉布上衣，旧围裙，深色长裤，黑布鞋", "clothing_summer_en": "a dark cotton top with an old apron, dark trousers and black cloth shoes",
        }
    elif key == "innkeeper":
        prof = {
            "role_zh": "客栈掌柜", "role_en": "innkeeper",
            "gender": "女" if female else "男", "gender_en": "woman" if female else "man",
            "age": "五十多岁", "age_en": "in their 50s",
            "face": "圆脸，眉眼和气，笑时眼角有皱纹", "face_en": "a round, friendly face with crinkled eyes",
            "hair": "花白短发，偏分", "hair_en": "grey-streaked short hair, side-parted",
            "build": "身材微胖", "build_en": "stocky build",
            "features": ["浅八字胡" if not female else "圆脸", "旧毡帽"], "features_en": ["a light moustache" if not female else "round face", "an old felt cap"],
            "clothing_winter": "深蓝色厚棉袍，腰间系棕色围裙，深色毡帽，黑棉鞋", "clothing_winter_en": "a dark blue padded cotton long gown with a brown apron, a dark felt cap and black cloth shoes",
            "clothing_summer": "深蓝色长衫，棕色围裙，黑布鞋", "clothing_summer_en": "a dark blue cotton long gown with a brown apron and black cloth shoes",
        }
    elif key == "apothecary":
        prof = {
            "role_zh": "药堂掌柜", "role_en": "apothecary shop manager",
            "gender": "女" if female else "男", "gender_en": "woman" if female else "man",
            "age": "五十多岁", "age_en": "in their 50s",
            "face": "瘦长脸，颧骨略高，神情谨慎", "face_en": "a long narrow face, cautious expression",
            "hair": "花白头发向后梳，发际线偏高", "hair_en": "receding grey-streaked hair combed back",
            "build": "清瘦", "build_en": "thin build",
            "features": ["圆框眼镜", "细八字胡" if not female else "圆框眼镜"], "features_en": ["round wire glasses", "a thin moustache" if not female else "round wire glasses"],
            "clothing_winter": "灰色厚棉袍，外罩深色马甲，圆框眼镜，黑棉鞋", "clothing_winter_en": "a grey padded cotton long gown under a dark vest, round wire glasses and black cloth shoes",
            "clothing_summer": "灰色长衫，深色马甲，圆框眼镜", "clothing_summer_en": "a grey cotton long gown under a dark vest, round wire glasses",
        }
    elif key == "doctor_senior":
        prof = {
            "role_zh": "医院院长", "role_en": "hospital director",
            "gender": "女" if female else "男", "gender_en": "woman" if female else "man",
            "age": "三十多岁", "age_en": "in their 30s",
            "face": "长脸，眼神锐利，眉骨偏高，笑容寡淡", "face_en": "a long face with sharp eyes, prominent brows and a thin smile",
            "hair": "黑色头发向后梳得整齐，两鬓略白", "hair_en": "black hair combed back neatly with greying temples",
            "build": "身形瘦高", "build_en": "tall, thin build",
            "features": ["眼神锐利", "薄唇"], "features_en": ["sharp eyes", "thin lips"],
            "clothing_winter": "深灰色厚棉长袍，黑色皮靴，外披深色大衣", "clothing_winter_en": "a dark grey padded cotton long gown, dark overcoat and black leather boots",
            "clothing_summer": "深灰色长衫，黑皮鞋", "clothing_summer_en": "a dark grey cotton long gown and black leather shoes",
        }
    elif key == "doctor":
        if female:
            prof = {
                "role_zh": "医生", "role_en": "doctor",
                "gender": "女", "gender_en": "woman", "age": "二十多岁", "age_en": "in her late 20s",
                "face": "鹅蛋脸，眉目清冷，神情沉静", "face_en": "an oval face with clear, calm eyes and a composed expression",
                "hair": "黑发在脑后挽成低髻", "hair_en": "dark hair tied in a low bun",
                "build": "身形清瘦", "build_en": "slim build",
                "features": ["低发髻", "眼神沉静"], "features_en": ["a low bun", "calm eyes"],
                "clothing_winter": "灰色厚棉大衣，深色长裙，深色短靴，灰色围巾", "clothing_winter_en": "a grey padded winter coat over a dark long skirt, dark ankle boots and a grey scarf",
                "clothing_summer": "浅蓝色棉布长衫，黑布鞋", "clothing_summer_en": "a light blue cotton long gown and black cloth shoes",
            }
        else:
            prof = {
                "role_zh": "医生", "role_en": "doctor",
                "gender": "男", "gender_en": "man", "age": "二十多岁", "age_en": "in his late 20s",
                "face": "轮廓冷硬，五官端正，神情克制", "face_en": "a cold, hard-edged face with regular features and a restrained expression",
                "hair": "黑色短发，梳理整齐", "hair_en": "neat short black hair",
                "build": "清瘦挺拔", "build_en": "lean, upright build",
                "features": ["无胡须", "轮廓分明"], "features_en": ["clean-shaven", "sharp features"],
                "clothing_winter": "深蓝色厚棉长衫，深色长裤，黑皮鞋，深色围巾", "clothing_winter_en": "a dark blue padded cotton long gown, dark trousers, black leather shoes and a dark scarf",
                "clothing_summer": "深蓝色长衫，黑布鞋", "clothing_summer_en": "a dark blue cotton long gown and black cloth shoes",
            }
    elif key == "merchant":
        prof = {
            "role_zh": "商人", "role_en": "merchant",
            "gender": "女" if female else "男", "gender_en": "woman" if female else "man",
            "age": "四十多岁", "age_en": "in their 40s",
            "face": "方圆脸，眼神精明", "face_en": "a square-round face with shrewd eyes",
            "hair": "黑色短发或梳起", "hair_en": "dark hair combed back",
            "build": "中等身材", "build_en": "medium build",
            "features": [], "features_en": [],
            "clothing_winter": "深色厚棉长袍，黑皮鞋", "clothing_winter_en": "a dark padded cotton long gown and black leather shoes",
            "clothing_summer": "深色长衫，黑布鞋", "clothing_summer_en": "a dark cotton long gown and black cloth shoes",
        }
    else:
        if female:
            prof = {
                "role_zh": "女性角色", "role_en": "woman",
                "gender": "女", "gender_en": "woman", "age": "二十多岁", "age_en": "in her 20s",
                "face": "清秀鹅蛋脸", "face_en": "a delicate oval face",
                "hair": "黑色头发梳成低髻", "hair_en": "dark hair in a low bun",
                "build": "中等身材", "build_en": "medium build",
                "features": [], "features_en": [],
                "clothing_winter": "深色厚棉袄，深色长裙，黑棉鞋", "clothing_winter_en": "a dark padded cotton jacket, dark long skirt and black cloth shoes",
                "clothing_summer": "浅色棉布上衣，深色长裙", "clothing_summer_en": "a light cotton top and dark long skirt",
            }
        else:
            prof = {
                "role_zh": "男性角色", "role_en": "man",
                "gender": "男", "gender_en": "man", "age": "三十多岁", "age_en": "in his 30s",
                "face": "普通方脸，五官朴实", "face_en": "an ordinary square face with plain features",
                "hair": "黑色短发", "hair_en": "short black hair",
                "build": "中等身材", "build_en": "medium build",
                "features": [], "features_en": [],
                "clothing_winter": "深色厚棉长衫，黑棉鞋", "clothing_winter_en": "a dark padded cotton long gown and black cloth shoes",
                "clothing_summer": "深色长衫，黑布鞋", "clothing_summer_en": "a dark cotton long gown and black cloth shoes",
            }

    age_match = re.search(r"(\d{1,2})\s*岁", f"{age_hint} {description or ''}")
    if age_match:
        age_num = int(age_match.group(1))
        if age_num <= 17:
            if female:
                prof.update(
                    {
                        "role_zh": "少女帮工", "role_en": "teenage girl",
                        "age": f"{age_num}岁", "age_en": f"{age_num}-year-old girl",
                        "face": "稚气圆脸，眼睛清亮", "face_en": "a youthful round face with bright eyes",
                        "hair": "两条短辫，用旧布条扎着", "hair_en": "short twin braids tied with old cloth strips",
                        "build": "身形瘦小", "build_en": "small, thin build",
                        "features": [], "features_en": [],
                        "clothing_winter": "深色小花棉袄，棉裤，黑棉鞋", "clothing_winter_en": "a dark padded cotton jacket with a small floral pattern, padded trousers and black cloth shoes",
                        "clothing_summer": "浅色棉布上衣，深色长裤，黑布鞋", "clothing_summer_en": "a light cotton top, dark trousers and black cloth shoes",
                    }
                )
            else:
                prof.update(
                    {
                        "role_zh": "少年帮灶", "role_en": "teenage boy",
                        "age": f"{age_num}岁", "age_en": f"{age_num}-year-old boy",
                        "face": "稚气方脸，眉眼倔强", "face_en": "a youthful square face with stubborn eyes",
                        "hair": "黑色短寸，额前碎发", "hair_en": "short cropped black hair",
                        "build": "身形瘦小，动作利落", "build_en": "small, lean build with brisk movements",
                        "features": [], "features_en": [],
                        "clothing_winter": "深色厚棉袄，棉裤，黑棉鞋", "clothing_winter_en": "a dark padded cotton jacket, padded trousers and black cloth shoes",
                        "clothing_summer": "深色棉布短褂，深色长裤，黑布鞋", "clothing_summer_en": "a dark cotton short jacket, dark trousers and black cloth shoes",
                    }
                )
    plain_zh_parts = [prof["gender"], prof["age"], prof["role_zh"], prof["face"], prof["hair"], prof["build"]] + prof["features"]
    plain_en_parts = [prof["gender_en"], prof["age_en"], prof["role_en"], prof["face_en"], prof["hair_en"], prof["build_en"]] + prof["features_en"]
    prof["summary_plain"] = "，".join(x for x in plain_zh_parts if x)
    prof["summary_plain_en"] = ", ".join(x for x in plain_en_parts if x)
    prof["summary"] = prof["summary_plain"] + ("；常穿：" + prof["clothing_winter"] if prof.get("clothing_winter") else "")
    prof["summary_en"] = prof["summary_plain_en"] + (", wearing " + prof["clothing_winter_en"] if prof.get("clothing_winter_en") else "")
    prof["note"] = "小说原文未描写外貌或描写不足，以下为按身份/性别/年代补全的造型设计，非原文。"
    return key, prof["role_en"], prof


def ensure_appearance(character: Entity) -> dict[str, Any]:
    """补齐 inferred 部分并返回最终样貌字典；保留 novel 原文部分。"""
    app = character.appearance if isinstance(character.appearance, dict) else {}
    novel = merge_novel_appearance(app.get("novel") if isinstance(app.get("novel"), dict) else {}, {})
    existing_inf = app.get("inferred") if isinstance(app.get("inferred"), dict) else {}
    if existing_inf.get("manual"):
        inferred = existing_inf
    else:
        age_hint = str(novel.get("age") or "").strip()
        if not age_hint:
            age_match = re.search(r"(\d{1,2})\s*岁", character.description or "")
            age_hint = age_match.group(0) if age_match else ""
        _, _, inferred = infer_profile(
            character.name or "",
            character.description or "",
            gender_hint=str(novel.get("gender") or ""),
            age_hint=age_hint,
        )
        inferred["manual"] = False
    has_novel = bool(novel.get("has_description"))
    app = {
        "novel": novel,
        "inferred": inferred,
        "source": "novel+inference" if has_novel and inferred else ("novel" if has_novel else ("inference" if inferred else "none")),
        "updated_at": _now(),
    }
    character.appearance = app
    return app


def ensure_all_inferred(db: Session, novel_id: str) -> int:
    rows = db.execute(select(Entity).where(Entity.novel_id == novel_id, Entity.type == "character")).scalars().all()
    for e in rows:
        ensure_appearance(e)
    db.commit()
    return len(rows)


def appearance_zh(character: Entity) -> dict[str, Any]:
    app = ensure_appearance(character)
    novel = app["novel"] or {}
    inf = app["inferred"] or {}
    return {
        "novel_summary": novel.get("summary", ""),
        "novel_evidence": novel.get("evidence", []),
        "novel_fields": {k: novel.get(k, "") for k in ("gender", "age", "face", "hair", "build", "clothing")},
        "inferred_summary": inf.get("summary", ""),
        "inferred_note": inf.get("note", ""),
        "role": inf.get("role_zh", ""),
        "has_novel_description": bool(novel.get("has_description")),
    }


def appearance_base_en(character: Entity, season: str = "winter") -> str:
    """只描述脸/年龄/发型/体态，不写任何衣服、帽子、围裙、鞋、眼镜等外物，用于生成无服装的人物底模。"""
    app = ensure_appearance(character)
    novel = app.get("novel") if isinstance(app.get("novel"), dict) else {}
    inf = app.get("inferred") if isinstance(app.get("inferred"), dict) else {}
    parts: list[str] = []
    novel_en = (novel.get("summary_en") or "").strip()
    if novel_en:
        novel_en = re.sub(r"(?i)(,?\s*\b(wearing|dressed in)\b.*)$", "", novel_en).strip(" ,;")
        if novel_en:
            parts.append(novel_en)
        for field, inf_field in (
            ("gender", "gender_en"), ("age", "age_en"), ("hair", "hair_en"), ("build", "build_en"), ("face", "face_en"),
        ):
            if not novel.get(field) and inf.get(inf_field):
                parts.append(str(inf[inf_field]))
    else:
        for f in ("gender_en", "age_en", "face_en", "hair_en", "build_en"):
            if inf.get(f):
                parts.append(str(inf[f]))
    # 特征里只保留胡子/伤疤等身体特征，去掉帽子、围裙、眼镜、鞋等衣物配饰
    clothing_words = re.compile(
        r"cap|hat|headwear|apron|scarf|shoe|boot|sandal|coat|gown|robe|shirt|jacket|vest|trouser|skirt|dress|"
        r"suit|uniform|overall|jeans|glasses|spectacles|ring|watch|bag|necklace|earring|glove",
        re.I,
    )
    for f in inf.get("features_en") or []:
        if not clothing_words.search(str(f)):
            parts.append(str(f))
    result = ", ".join(x for x in parts if x).strip()
    if result and "chinese" not in result.lower():
        result = "Chinese " + result
    return result


def appearance_prompt_en(character: Entity, season: str = "winter", include_clothing: bool = True) -> str:
    """给 SDXL 用的英文造型描述：优先小说描写，缺的字段用系统推断补齐。"""
    app = ensure_appearance(character)
    novel = app["novel"] or {}
    inf = app["inferred"] or {}
    season_key = "winter" if season == "winter" else ("summer" if season == "summer" else "winter")
    clothing = inf.get(f"clothing_{season_key}_en") or inf.get("clothing_winter_en") or ""
    novel_en = (novel.get("summary_en") or "").strip()
    parts: list[str] = []
    if novel_en:
        parts.append(novel_en)
        # 原文没有写到的字段，用推断补充，避免把人物画成千篇一律
        for field, inf_field in (("gender", "gender_en"), ("age", "age_en"), ("hair", "hair_en"), ("build", "build_en"), ("face", "face_en")):
            if not novel.get(field) and inf.get(inf_field):
                parts.append(str(inf[inf_field]))
        if not novel.get("features") and inf.get("features_en"):
            parts.extend(str(x) for x in inf["features_en"])
        if inf.get("role_en"):
            parts.append(str(inf["role_en"]))
    elif inf:
        parts.append(str(inf.get("summary_plain_en") or inf.get("summary_en") or ""))
    if include_clothing and clothing:
        parts.append("wearing " + str(clothing))
    result = ", ".join(x for x in parts if x).strip()
    if result and "chinese" not in result.lower():
        result = "Chinese " + result
    return result


# ---------------- 从小说原文补全样貌（回填旧数据 / 重新分析） ----------------
def _context_for_names(chapters: list[Chapter], names: list[str], max_chars: int = 6000) -> str:
    names = [n for n in names if n]
    if not names:
        return ""
    windows: list[tuple[str, int, int]] = []
    app_re = re.compile(r"脸|眉|眼|头发|长发|短发|胡须|胡子|衣|穿|身材|瘦|胖|年纪|岁|相貌|样貌|长相|俊|美|眼镜|高|矮|肤色|唇|鼻")
    for ch in chapters:
        content = ch.content or ""
        for n in names:
            for m in re.finditer(re.escape(n), content):
                s = max(0, m.start() - 220)
                e = min(len(content), m.end() + 320)
                score = 1 + (1 if app_re.search(content[s:e]) else 0)
                windows.append((content[s:e], score, ch.index))
    # 含外观关键词的窗口优先
    windows.sort(key=lambda x: x[1], reverse=True)
    out: list[str] = []
    total = 0
    seen: set[str] = set()
    for w, _score, _idx in windows:
        w = w.strip()
        if not w or w in seen:
            continue
        seen.add(w)
        if total + len(w) > max_chars:
            continue
        out.append(w)
        total += len(w)
        if total >= max_chars * 0.9:
            break
    return "\n……\n".join(out)


APPEARANCE_PROMPT = """你是严谨的小说人物外貌抽取器。只根据下面的小说原文片段，提取「{name}」本人的外貌描写，绝不能用职业、性格、身份推测长相。

输出 JSON：
{{
  "appearance": {{
    "gender": "仅原文明确写出时填 男/女，否则空字符串",
    "age": "原文明确写出的年龄/年龄段，否则空字符串",
    "face": "脸型、五官、肤色、表情等原文明确描写，否则空字符串",
    "hair": "发型、发色、发量等原文明确描写，否则空字符串",
    "build": "高矮胖瘦、体态等原文明确描写，否则空字符串",
    "clothing": "原文明确描写的服饰、鞋帽、配饰",
    "features": ["眼镜/胡须/疤痕/胎记等原文明确写到的特征"],
    "summary": "仅基于原文的外貌概括，60字内；原文没有就空字符串",
    "summary_en": "summary 的英文翻译；没有就空字符串",
    "evidence": ["逐字引用原文中描写该角色外貌的原句；没有就空数组"]
  }}
}}
要求：
1. 只提取「{name}」本人的外貌；其他人的外貌不要混入；
2. 如果一句外貌描写本身没写名字，但紧邻的上一句或下一句明确点明是「{name}」（例如写他下车、露脸后下一句点出他的名字），可以提取，并在 evidence 中原样引用相关句子；
3. 除此之外严禁编造或根据职业/年龄/性别推断；原文没有就留空；
4. evidence 必须逐字引用；
5. 只输出 JSON，不要 markdown、不要解释。

原文片段：
{text}"""


async def backfill_novel_appearance(
    novel_id: str,
    progress_cb=None,
) -> dict[str, Any]:
    """扫描小说原文，给已有角色实体补全 novel 样貌字段，并刷新素材库引用。"""
    from .db import SessionLocal
    from .models import Novel
    from .runtime import get_runtime

    db = SessionLocal()
    try:
        novel = db.get(Novel, novel_id)
        if novel is None:
            raise ValueError("小说不存在")
        chapters = db.execute(
            select(Chapter).where(Chapter.novel_id == novel_id).order_by(Chapter.index)
        ).scalars().all()
        runtime = get_runtime(db)
        llm = OllamaClient(
            runtime["llm_base_url"], runtime["llm_model"], runtime["embedding_model"], int(runtime.get("embedding_dim") or 1024)
        )
        chars = db.execute(
            select(Entity).where(Entity.novel_id == novel_id, Entity.type == "character")
        ).scalars().all()
        total = len(chars)
        described = 0
        results: list[dict[str, Any]] = []
        for i, ent in enumerate(chars):
            if progress_cb:
                await progress_cb(i / max(1, total), f"从小说提取样貌 {i + 1}/{total}：{ent.name}")
            names = [ent.name] + list(ent.aliases or [])
            context = _context_for_names(chapters, names)
            novel_part = empty_novel_appearance()
            if context:
                user = APPEARANCE_PROMPT.format(name=ent.name, text=context)
                for attempt in range(2):
                    try:
                        raw_text = await llm.chat(
                            [
                                {"role": "system", "content": "你是严谨的小说信息抽取器，只输出合法 JSON。"},
                                {"role": "user", "content": user},
                            ],
                            temperature=0.1,
                            json_mode=True,
                            num_ctx=4096,
                            num_predict=1000,
                            timeout=300,
                        )
                        raw = extract_json(raw_text)
                        if isinstance(raw, dict):
                            novel_part = normalize_novel_appearance(raw)
                            if novel_part.get("has_description"):
                                break
                        break
                    except Exception:
                        continue
            existing = ent.appearance if isinstance(ent.appearance, dict) else {}
            old_novel = existing.get("novel") if isinstance(existing.get("novel"), dict) else {}
            # 用新抽取的覆盖旧的 novel 部分（若新结果为空则保留旧结果，避免重跑把已有描写清空）
            if novel_part.get("has_description"):
                merged = novel_part
            else:
                merged = normalize_novel_appearance(old_novel)
            ent.appearance = {**existing, "novel": merged}
            app = ensure_appearance(ent)
            # 同步刷新素材库里引用该实体的角色
            assets = db.execute(
                select(StoryAsset).where(
                    StoryAsset.novel_id == novel_id,
                    StoryAsset.entity_id == ent.id,
                )
            ).scalars().all()
            for a in assets:
                a.appearance = app
            if merged.get("has_description"):
                described += 1
            results.append({"name": ent.name, "has_novel_description": bool(merged.get("has_description")), "evidence": merged.get("evidence", [])})
            db.commit()
        if progress_cb:
            await progress_cb(1.0, "人物样貌提取完成")
        return {"characters": total, "with_novel_description": described, "results": results}
    finally:
        db.close()
