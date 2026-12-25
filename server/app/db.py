from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


_settings = get_settings()
engine = create_engine(_settings.database_url, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)


def ensure_schema() -> None:
    """轻量迁移：create_all 不会给已有表加列。"""
    statements = (
        "ALTER TABLE entities ADD COLUMN IF NOT EXISTS appearance JSON DEFAULT '{}'::json",
        "ALTER TABLE story_assets ADD COLUMN IF NOT EXISTS appearance JSON DEFAULT '{}'::json",
        "ALTER TABLE novels ADD COLUMN IF NOT EXISTS source_novel_ids JSON DEFAULT '[]'::json",
        "ALTER TABLE novels ADD COLUMN IF NOT EXISTS generation_meta JSON DEFAULT '{}'::json",
        "ALTER TABLE episodes ADD COLUMN IF NOT EXISTS cinematic_prompts JSON DEFAULT '[]'::json",
        "ALTER TABLE episodes ADD COLUMN IF NOT EXISTS cinematic_review JSON DEFAULT '{}'::json",
        "ALTER TABLE episodes ADD COLUMN IF NOT EXISTS storyboard_grids JSON DEFAULT '{}'::json",
        "ALTER TABLE episodes ADD COLUMN IF NOT EXISTS course_nodes JSON DEFAULT '[]'::json",
        "ALTER TABLE episodes ADD COLUMN IF NOT EXISTS bgm_track_id VARCHAR(40) DEFAULT ''",
        "ALTER TABLE episodes ADD COLUMN IF NOT EXISTS bgm_volume DOUBLE PRECISION DEFAULT 0.18",
        "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS parent_job_id VARCHAR(40) DEFAULT ''",
        "ALTER TABLE jobs ADD COLUMN IF NOT EXISTS resumed_by VARCHAR(40) DEFAULT ''",
        "ALTER TABLE projects ADD COLUMN IF NOT EXISTS episode_plan JSON DEFAULT '[]'::json",
        "ALTER TABLE shots ADD COLUMN IF NOT EXISTS end_image_url VARCHAR(500) DEFAULT ''",
    )
    with engine.begin() as conn:
        for sql in statements:
            conn.execute(text(sql))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
