"""短剧改编用的爽点标签与冲突权重。

这里用可解释的规则先给事件和关系打标，避免把长篇小说按原时间线照搬成流水账。
标签是短剧改编的选材提示，不是对原文的重新断句；权重越高，越适合做单集
的强情绪节拍（当众羞辱、打脸、身份曝光、护亲救急、绝境反转等）。
"""
from __future__ import annotations

import re
from typing import Any

SATISFACTION_TAGS = (
    "当众羞辱",
    "身份曝光",
    "护亲救急",
    "重生打脸",
    "逆袭打脸",
    "复仇洗冤",
    "绝境反转",
    "悬疑揭秘",
    "亲情冲突",
    "甜宠",
    "日常铺垫",
)

TAG_GUIDE = (
    "当众羞辱 / 身份曝光 / 护亲救急 / 重生打脸 / 逆袭打脸 / 复仇洗冤 / "
    "绝境反转 / 悬疑揭秘 / 亲情冲突 / 甜宠 / 日常铺垫"
)

# (标签, [(关键词正则, 命中加分), ...])
_TAG_RULES: list[tuple[str, list[tuple[str, int]]]] = [
    (
        "当众羞辱",
        [
            (r"当众|大庭广众|全班|众人面前", 3),
            (r"羞辱|丢脸|丢人|难堪|耳光|下跪|指指点点", 3),
            (r"嘲笑|围观|辱骂|哄笑|嘲讽|看不起", 2),
        ],
    ),
    (
        "身份曝光",
        [
            (r"真实身份|身份|身世|真千金|私生|亲生|认亲|认祖归宗", 3),
            (r"曝光|揭穿|暴露|拆穿|当众承认", 2),
        ],
    ),
    (
        "护亲救急",
        [
            (r"护住|护着|保护|挡在|拦住|背起|抱起|替.*挡|护.*走", 2),
            (r"救|抢救|救命|冲出|冲进|赶来|带.*离开", 2),
        ],
    ),
    (
        "重生打脸",
        [
            (r"重生|前世|重活|再世|重回", 3),
            (r"打脸|复仇|报仇|逆袭|翻身", 1),
        ],
    ),
    (
        "逆袭打脸",
        [
            (r"打脸|逆袭|翻身|碾压|争气|扬眉吐气", 3),
            (r"证明|看不起|瞧不起|被压|打赌|比试", 1),
        ],
    ),
    (
        "复仇洗冤",
        [
            (r"复仇|报仇|洗冤|申冤|雪冤|查清", 3),
            (r"陷害|诬陷|冤枉|栽赃|背叛|真凶", 2),
        ],
    ),
    (
        "绝境反转",
        [
            (r"绝境|走投无路|山穷水尽|退无可退", 3),
            (r"反转|翻盘|逆转|出乎意料", 2),
            (r"危机|生死|中毒|火灾|救命|抢救|危险", 2),
        ],
    ),
    (
        "悬疑揭秘",
        [
            (r"秘密|真相|线索|谜|调查|追查|预知", 2),
            (r"手印|账本|残方|后门|三人|钥匙|证据|契|失踪", 2),
            (r"发现|揭开|查出|证明", 1),
        ],
    ),
    (
        "亲情冲突",
        [
            (r"母亲|父亲|亲子|母子|母女|父子|父女|家庭矛盾", 1),
            (r"冲突|矛盾|争吵|反对|阻止|拒绝|断绝|逼", 2),
        ],
    ),
    (
        "甜宠",
        [
            (r"甜|喜欢|爱意|告白|拥抱|亲吻|心动|温柔|宠|撒娇", 1),
        ],
    ),
]

_TAG_BASE_WEIGHT = {
    "当众羞辱": 9,
    "绝境反转": 9,
    "身份曝光": 8,
    "重生打脸": 8,
    "复仇洗冤": 8,
    "护亲救急": 7,
    "逆袭打脸": 7,
    "悬疑揭秘": 5,
    "亲情冲突": 5,
    "甜宠": 4,
    "日常铺垫": 2,
}

_HIGH_BUMP = re.compile(r"当众|羞辱|打脸|陷害|背叛|绝境|反转|下跪|耳光|夺|杀|火|毒|逼|威胁|栽赃")
_DAILY_DEDUCT = re.compile(r"教|指导|借|采买|介绍|日常|聊天|吃饭|问|观察|考虑|递")


def classify_text(text: str, *, base_weight: int | None = None) -> dict[str, Any]:
    """给一段事件/关系描述返回爽点标签和 1-10 的冲突权重。"""
    clean = str(text or "").strip()
    if not clean:
        return {"satisfaction_tag": "日常铺垫", "conflict_weight": 1}

    best_tag = "日常铺垫"
    best_score = 0
    for tag, patterns in _TAG_RULES:
        score = sum(weight for pattern, weight in patterns if re.search(pattern, clean, re.IGNORECASE))
        if score > best_score:
            best_score = score
            best_tag = tag
    # 只有一个泛化词命中时视为日常关系，不抬成强冲突标签
    if best_score < 2:
        best_tag = "日常铺垫"

    weight = base_weight if base_weight is not None else _TAG_BASE_WEIGHT.get(best_tag, 2)
    if _HIGH_BUMP.search(clean):
        weight += 1
    if _DAILY_DEDUCT.search(clean):
        weight -= 1
    return {
        "satisfaction_tag": best_tag,
        "conflict_weight": max(1, min(10, int(round(weight)))),
    }


def classify_event(title: str, summary: str) -> dict[str, Any]:
    return classify_text(f"{title or ''} {summary or ''}")


def classify_relation(predicate: str, description: str) -> dict[str, Any]:
    return classify_text(f"{predicate or ''} {description or ''}")
