"""应用配置。环境变量优先；data_dir 默认指向仓库根目录下的 data/。"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://drama:drama_password@localhost:15432/drama"
    neo4j_uri: str = "bolt://localhost:17687"
    neo4j_user: str = "neo4j"
    neo4j_password: str = "drama_password"
    qdrant_url: str = "http://localhost:16333"
    qdrant_collection: str = "novel_chunks"
    qdrant_api_key: str = ""
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:4b"
    embedding_model: str = "bge-m3"
    embedding_dim: int = 1024
    # 火山方舟 Seedream 图片生成（密钥只从环境变量读取，不写入数据库/接口返回）
    ark_api_key: str = ""
    ark_base_url: str = "https://ark.cn-beijing.volces.com/api/v3"
    seedream_model: str = "doubao-seedream-5-0-flash-260915"
    # DeepWhite AI Midjourney 生图（异步 imagine 任务；密钥只从环境变量读取）
    deepwhite_api_key: str = ""
    deepwhite_base_url: str = "https://api.deepwhiteai.com"
    midjourney_version: str = "6.1"
    midjourney_speed: str = "fast"
    # Mobook OpenAI 兼容网关（当前默认的剧本/分镜/小说/提示词文本模型）
    mobook_api_key: str = ""
    mobook_base_url: str = "http://sit-modelgw.mobook.local/v1"
    # 剧本/分镜专用强文本模型；支持 ark / mobook / ollama
    script_llm_provider: str = "mobook"
    script_llm_model: str = "deepseek-v4-flash"
    # RunningHub HappyWan Standard 参考生视频
    runninghub_api_key: str = ""
    runninghub_base_url: str = "https://www.runninghub.cn/openapi/v2"
    # 火山视觉 · 即梦视频 3.0（AK/SK 签名；与方舟 API Key 是两套凭证）
    volc_access_key: str = ""
    volc_secret_key: str = ""
    comfyui_url: str = "http://localhost:8188"
    tts_base_url: str = "http://localhost:8099"
    # MinIO 对象存储（本机开发默认连 localhost:19000；Compose 内覆盖为 minio:9000）
    minio_endpoint: str = "localhost:19000"
    minio_access_key: str = "drama_minio"
    minio_secret_key: str = "drama_minio_password"
    minio_bucket: str = "drama-media"
    minio_secure: bool = False
    data_dir: str = ""
    static_dir: str = ""
    ffmpeg_bin: str = "ffmpeg"
    ffprobe_bin: str = "ffprobe"
    quick_extract_chapters: int = 3
    max_upload_mb: int = 80
    # 媒体生成：竖屏 9:16 / 横屏 16:9
    vertical_width: int = 768
    vertical_height: int = 1344
    horizontal_width: int = 1344
    horizontal_height: int = 768

    @property
    def data_path(self) -> Path:
        if self.data_dir:
            return Path(self.data_dir)
        return PROJECT_ROOT / "data"

    @property
    def static_path(self) -> Path:
        if self.static_dir:
            return Path(self.static_dir)
        return PROJECT_ROOT / "dist"

    @property
    def uploads_path(self) -> Path:
        return self.data_path / "uploads"

    @property
    def media_path(self) -> Path:
        return self.data_path / "media"

    @property
    def tmp_path(self) -> Path:
        return self.data_path / "tmp"

    def ensure_dirs(self) -> None:
        for p in (self.data_path, self.uploads_path, self.media_path, self.tmp_path):
            p.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
