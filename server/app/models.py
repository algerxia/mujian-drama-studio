from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base
from .utils import new_id, utcnow


class Novel(Base):
    __tablename__ = "novels"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("nov"))
    title: Mapped[str] = mapped_column(String(300), default="未命名小说")
    author: Mapped[str] = mapped_column(String(200), default="佚名")
    synopsis: Mapped[str] = mapped_column(Text, default="")
    source_filename: Mapped[str] = mapped_column(String(300), default="")
    raw_text_path: Mapped[str] = mapped_column(String(500), default="")
    source_novel_ids: Mapped[list[str]] = mapped_column(JSON, default=list)
    generation_meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    chapter_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(40), default="uploaded")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    chapters: Mapped[list["Chapter"]] = relationship(back_populates="novel", cascade="all, delete-orphan")
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="novel", cascade="all, delete-orphan")
    entities: Mapped[list["Entity"]] = relationship(back_populates="novel", cascade="all, delete-orphan")
    events: Mapped[list["Event"]] = relationship(back_populates="novel", cascade="all, delete-orphan")


class Chapter(Base):
    __tablename__ = "chapters"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("chp"))
    novel_id: Mapped[str] = mapped_column(ForeignKey("novels.id", ondelete="CASCADE"), index=True)
    index: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(300), default="")
    content: Mapped[str] = mapped_column(Text, default="")
    char_count: Mapped[int] = mapped_column(Integer, default=0)

    novel: Mapped["Novel"] = relationship(back_populates="chapters")


class Chunk(Base):
    __tablename__ = "chunks"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("chk"))
    novel_id: Mapped[str] = mapped_column(ForeignKey("novels.id", ondelete="CASCADE"), index=True)
    chapter_id: Mapped[str] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"), index=True)
    chapter_index: Mapped[int] = mapped_column(Integer, default=1)
    index: Mapped[int] = mapped_column(Integer, default=0)
    content: Mapped[str] = mapped_column(Text, default="")
    char_count: Mapped[int] = mapped_column(Integer, default=0)
    qdrant_id: Mapped[str] = mapped_column(String(64), default="")

    novel: Mapped["Novel"] = relationship(back_populates="chunks")


class Entity(Base):
    __tablename__ = "entities"
    __table_args__ = (UniqueConstraint("novel_id", "type", "name", name="uq_entity_novel_type_name"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ent"))
    novel_id: Mapped[str] = mapped_column(ForeignKey("novels.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(40), index=True)  # character | location | time | organization | item | faction | other
    name: Mapped[str] = mapped_column(String(200), index=True)
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)
    description: Mapped[str] = mapped_column(Text, default="")
    attributes: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    appearance: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    first_chapter: Mapped[int] = mapped_column(Integer, default=0)
    last_chapter: Mapped[int] = mapped_column(Integer, default=0)
    importance: Mapped[int] = mapped_column(Integer, default=3)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    novel: Mapped["Novel"] = relationship(back_populates="entities")


class Fact(Base):
    __tablename__ = "facts"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("fct"))
    novel_id: Mapped[str] = mapped_column(ForeignKey("novels.id", ondelete="CASCADE"), index=True)
    subject_id: Mapped[str] = mapped_column(String(40), default="")
    subject: Mapped[str] = mapped_column(String(200), default="")
    predicate: Mapped[str] = mapped_column(String(80), default="")
    object_id: Mapped[str] = mapped_column(String(40), default="")
    object: Mapped[str] = mapped_column(String(200), default="")
    chapter: Mapped[int] = mapped_column(Integer, default=0)
    confidence: Mapped[float] = mapped_column(Float, default=0.8)
    evidence: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("evt"))
    novel_id: Mapped[str] = mapped_column(ForeignKey("novels.id", ondelete="CASCADE"), index=True)
    chapter_index: Mapped[int] = mapped_column(Integer, default=0)
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    title: Mapped[str] = mapped_column(String(300), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    location: Mapped[str] = mapped_column(String(200), default="")
    time_label: Mapped[str] = mapped_column(String(200), default="")
    participants: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    novel: Mapped["Novel"] = relationship(back_populates="events")


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("prj"))
    novel_id: Mapped[str] = mapped_column(ForeignKey("novels.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300), default="")
    subtitle: Mapped[str] = mapped_column(String(300), default="")
    logline: Mapped[str] = mapped_column(Text, default="")
    synopsis: Mapped[str] = mapped_column(Text, default="")
    style: Mapped[str] = mapped_column(String(200), default="电影感写实短剧，自然光，胶片质感")
    format: Mapped[str] = mapped_column(String(20), default="竖屏")
    aspect_ratio: Mapped[str] = mapped_column(String(20), default="9:16")
    status: Mapped[str] = mapped_column(String(40), default="构思中")
    episodes_planned: Mapped[int] = mapped_column(Integer, default=3)
    episode_duration: Mapped[int] = mapped_column(Integer, default=120)
    episode_plan: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    cover: Mapped[str] = mapped_column(String(40), default="noir")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Episode(Base):
    __tablename__ = "episodes"
    __table_args__ = (UniqueConstraint("project_id", "number", name="uq_episode_project_number"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ep"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    number: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(300), default="")
    summary: Mapped[str] = mapped_column(Text, default="")
    hook: Mapped[str] = mapped_column(Text, default="")
    cliffhanger: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="剧本")
    duration_sec: Mapped[int] = mapped_column(Integer, default=60)
    cinematic_prompts: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    cinematic_review: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    storyboard_grids: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    course_nodes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    bgm_track_id: Mapped[str] = mapped_column(String(40), default="")
    bgm_volume: Mapped[float] = mapped_column(Float, default=0.18)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Scene(Base):
    __tablename__ = "scenes"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("scn"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    episode_id: Mapped[str] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), index=True)
    no: Mapped[int] = mapped_column(Integer, default=1)
    title: Mapped[str] = mapped_column(String(300), default="")
    interior: Mapped[str] = mapped_column(String(10), default="内")
    location: Mapped[str] = mapped_column(String(200), default="")
    time_of_day: Mapped[str] = mapped_column(String(100), default="")
    action: Mapped[str] = mapped_column(Text, default="")
    dialogue: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    notes: Mapped[str] = mapped_column(Text, default="")


class Shot(Base):
    __tablename__ = "shots"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("sht"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    episode_id: Mapped[str] = mapped_column(ForeignKey("episodes.id", ondelete="CASCADE"), index=True)
    scene_id: Mapped[str] = mapped_column(ForeignKey("scenes.id", ondelete="CASCADE"), index=True)
    no: Mapped[int] = mapped_column(Integer, default=1)
    size: Mapped[str] = mapped_column(String(40), default="中景")
    angle: Mapped[str] = mapped_column(String(40), default="平视")
    movement: Mapped[str] = mapped_column(String(60), default="固定")
    duration: Mapped[float] = mapped_column(Float, default=4.0)
    description: Mapped[str] = mapped_column(Text, default="")
    dialogue: Mapped[str] = mapped_column(Text, default="")
    sfx: Mapped[str] = mapped_column(String(300), default="")
    image_prompt: Mapped[str] = mapped_column(Text, default="")
    video_prompt: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="待生成")
    image_url: Mapped[str] = mapped_column(String(500), default="")
    end_image_url: Mapped[str] = mapped_column(String(500), default="")
    video_url: Mapped[str] = mapped_column(String(500), default="")
    audio_url: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class MediaAsset(Base):
    __tablename__ = "media_assets"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ast"))
    project_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    episode_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    shot_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    kind: Mapped[str] = mapped_column(String(40), default="")  # image | video | audio | final | subtitle | music
    filename: Mapped[str] = mapped_column(String(300), default="")
    url: Mapped[str] = mapped_column(String(500), default="")
    mime: Mapped[str] = mapped_column(String(100), default="")
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StoryAsset(Base):
    """剧本识别出的素材设定：角色三视图、场景多角度图、道具多角度图。"""

    __tablename__ = "story_assets"
    __table_args__ = (UniqueConstraint("project_id", "type", "name", name="uq_story_asset_project_type_name"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("ast"))
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    novel_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    episode_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    type: Mapped[str] = mapped_column(String(20), default="character", index=True)  # character | location | prop
    name: Mapped[str] = mapped_column(String(200), default="")
    entity_id: Mapped[str] = mapped_column(String(40), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    # 结构化样貌：novel（来自小说原文+引文）/ inferred（按身份补全，非原文）
    appearance: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    prompt: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | generating | ready | failed
    image_url: Mapped[str] = mapped_column(String(500), default="")
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True, default=lambda: new_id("job"))
    project_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    novel_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    type: Mapped[str] = mapped_column(String(40), default="")
    status: Mapped[str] = mapped_column(String(20), default="queued")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    message: Mapped[str] = mapped_column(Text, default="")
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    result: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error: Mapped[str] = mapped_column(Text, default="")
    parent_job_id: Mapped[str] = mapped_column(String(40), default="", index=True)
    resumed_by: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Setting(Base):
    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(100), primary_key=True)
    value: Mapped[Any] = mapped_column(JSON, default=None)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
