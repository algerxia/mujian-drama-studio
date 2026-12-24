"""基于知识图谱的短剧自动分集。

不按字数均摊：先过滤每章的低冲突事件，只留下 1–2 个带爽点标签的高冲突
节拍，再按 40–60 秒的单集容量把相邻章节压缩成集。单集时长随节拍数量和
冲突强度浮动，不固定。
"""
from __future__ import annotations

from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .drama_tags import classify_event
from .models import Chapter, Event

MIN_CONFLICT_WEIGHT = 4
MAX_BEATS_PER_CHAPTER = 2
MAX_BEATS_PER_EPISODE = 3
TARGET_MIN_SECONDS = 40
TARGET_MAX_SECONDS = 60


def _round5(value: float) -> int:
    return int(round(value / 5.0) * 5)


def _raw_seconds(beats: list[dict[str, Any]]) -> float:
    if not beats:
        return 0.0
    avg = sum(float(b.get("conflict_weight") or 0) for b in beats) / len(beats)
    return 16.0 + 10.0 * len(beats) + 2.0 * avg


def _display_seconds(beats: list[dict[str, Any]]) -> int:
    return max(TARGET_MIN_SECONDS, min(TARGET_MAX_SECONDS, _round5(_raw_seconds(beats))))


def _chapter_label(chapters: list[int]) -> str:
    if not chapters:
        return "未标章节"
    ordered = sorted(set(chapters))
    if len(ordered) == 1:
        return f"第{ordered[0]}章"
    if ordered == list(range(ordered[0], ordered[-1] + 1)):
        return f"第{ordered[0]}-{ordered[-1]}章"
    return "第" + "、".join(str(c) for c in ordered) + "章"


def build_episode_plan(db: Session, novel_id: str) -> dict[str, Any]:
    events = db.execute(
        select(Event)
        .where(Event.novel_id == novel_id)
        .order_by(Event.chapter_index, Event.order_index, Event.id)
    ).scalars().all()
    if not events:
        raise ValueError("这部小说还没有世界观事件，请先完整抽取世界观，再做自动分集")

    total_chapters = db.query(Chapter).filter(Chapter.novel_id == novel_id).count()
    by_chapter: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for ev in events:
        meta = classify_event(ev.title, ev.summary)
        by_chapter[int(ev.chapter_index or 0)].append(
            {
                "event_id": ev.id,
                "chapter": int(ev.chapter_index or 0),
                "title": ev.title,
                "summary": ev.summary,
                "conflict_weight": int(meta["conflict_weight"]),
                "satisfaction_tag": meta["satisfaction_tag"],
                "order_index": int(ev.order_index or 0),
            }
        )

    chapter_beats: list[tuple[int, list[dict[str, Any]]]] = []
    for chapter in sorted(by_chapter):
        candidates = [
            beat
            for beat in by_chapter[chapter]
            if beat["conflict_weight"] >= MIN_CONFLICT_WEIGHT
            and beat["satisfaction_tag"] != "日常铺垫"
        ]
        candidates.sort(key=lambda b: (-b["conflict_weight"], b["order_index"], b["event_id"]))
        selected = candidates[:MAX_BEATS_PER_CHAPTER]
        if selected:
            chapter_beats.append((chapter, selected))

    if not chapter_beats:
        raise ValueError("知识图谱里还没有带爽点标签的高冲突事件，无法自动分集")

    episodes_beats: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    for _chapter, beats in chapter_beats:
        candidate = current + beats
        if current and (len(candidate) > MAX_BEATS_PER_EPISODE or _raw_seconds(candidate) > TARGET_MAX_SECONDS):
            episodes_beats.append(current)
            current = []
        current = current + beats
    if current:
        episodes_beats.append(current)

    episodes: list[dict[str, Any]] = []
    selected_chapters: set[int] = set()
    beat_count = 0
    for index, beats in enumerate(episodes_beats, start=1):
        chapters = sorted({int(b["chapter"]) for b in beats if b.get("chapter")})
        selected_chapters.update(chapters)
        beat_count += len(beats)
        title = f"{_chapter_label(chapters)}｜{beats[0]['title']}"
        episodes.append(
            {
                "number": index,
                "duration_sec": _display_seconds(beats),
                "chapters": chapters,
                "title": title,
                "summary": "；".join(str(b.get("title") or "") for b in beats),
                "beats": beats,
            }
        )

    total_duration = sum(int(ep["duration_sec"]) for ep in episodes)
    average_duration = round(total_duration / len(episodes), 1)
    return {
        "episodes": episodes,
        "meta": {
            "total_events": len(events),
            "generated_events": sum(len(v) for v in by_chapter.values()),
            "selected_beats": beat_count,
            "total_chapters": total_chapters,
            "selected_chapters": len(selected_chapters),
            "dropped_chapters": max(0, total_chapters - len(selected_chapters)),
            "min_conflict_weight": MIN_CONFLICT_WEIGHT,
            "max_beats_per_chapter": MAX_BEATS_PER_CHAPTER,
            "target_min_sec": TARGET_MIN_SECONDS,
            "target_max_sec": TARGET_MAX_SECONDS,
            "episode_count": len(episodes),
            "total_duration_sec": total_duration,
            "average_duration_sec": average_duration,
        },
    }
