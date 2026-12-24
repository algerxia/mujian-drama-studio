"""MinIO 对象存储：把 data/media 下的媒体文件同步到对象存储，并提供读取/健康检查。"""
from __future__ import annotations

import json
import mimetypes
import threading
import time
from pathlib import Path
from typing import Any

from minio import Minio
from minio.error import S3Error

from .config import get_settings

_lock = threading.RLock()
_client: Minio | None = None


def get_client() -> Minio:
    global _client
    if _client is None:
        s = get_settings()
        _client = Minio(
            s.minio_endpoint,
            access_key=s.minio_access_key,
            secret_key=s.minio_secret_key,
            secure=bool(s.minio_secure),
        )
    return _client


def bucket_name() -> str:
    return get_settings().minio_bucket


def ensure_bucket() -> None:
    s = get_settings()
    client = get_client()
    with _lock:
        try:
            if not client.bucket_exists(s.minio_bucket):
                client.make_bucket(s.minio_bucket)
        except S3Error as exc:
            if getattr(exc, "code", "") not in ("BucketAlreadyOwnedByYou", "BucketAlreadyExists"):
                raise


def _content_type(path: Path) -> str:
    ctype = mimetypes.guess_type(path.name)[0] or ""
    if path.suffix.lower() in (".srt", ".vtt"):
        return "text/plain; charset=utf-8"
    return ctype or "application/octet-stream"


def _manifest_path() -> Path:
    s = get_settings()
    return s.tmp_path / "minio_manifest.json"


def _load_manifest() -> dict[str, Any]:
    p = _manifest_path()
    try:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _save_manifest(data: dict[str, Any]) -> None:
    p = _manifest_path()
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(p)
    except Exception:
        pass


def upload_file(local_path: Path, key: str | None = None, content_type: str | None = None) -> str:
    """上传单个文件；key 默认取 data/media 下的相对路径。"""
    s = get_settings()
    root = s.media_path.resolve()
    p = Path(local_path)
    if key is None:
        key = p.resolve().relative_to(root).as_posix()
    ensure_bucket()
    client = get_client()
    client.fput_object(
        s.minio_bucket,
        key,
        str(p),
        content_type=content_type or _content_type(p),
    )
    return key


def sync_media_tree(force: bool = False, root: Path | None = None) -> dict[str, Any]:
    """把本地 media 目录下新增/修改的文件同步到 MinIO；已上传且大小/mtime 未变的跳过。"""
    s = get_settings()
    root_path = (root or s.media_path).resolve()
    uploaded = 0
    skipped = 0
    failed: list[str] = []
    files = 0
    with _lock:
        ensure_bucket()
        manifest = _load_manifest()
        if root_path.exists():
            for p in sorted(root_path.rglob("*")):
                if not p.is_file():
                    continue
                files += 1
                rel = p.relative_to(root_path).as_posix()
                st = p.stat()
                rec = manifest.get(rel)
                signature = int(st.st_mtime_ns)
                if (
                    not force
                    and isinstance(rec, dict)
                    and rec.get("size") == st.st_size
                    and rec.get("mtime_ns") == signature
                ):
                    skipped += 1
                    continue
                try:
                    upload_file(p, rel)
                    manifest[rel] = {
                        "size": st.st_size,
                        "mtime_ns": signature,
                        "uploaded_at": time.time(),
                    }
                    uploaded += 1
                except Exception as exc:  # noqa: BLE001
                    failed.append(f"{rel}: {exc}"[:300])
        _save_manifest(manifest)
    return {
        "bucket": s.minio_bucket,
        "files": files,
        "uploaded": uploaded,
        "skipped": skipped,
        "failed_count": len(failed),
        "failed": failed[:20],
    }


def stat_object(key: str) -> Any | None:
    try:
        ensure_bucket()
        return get_client().stat_object(get_settings().minio_bucket, key)
    except S3Error as exc:
        if getattr(exc, "code", "") in ("NoSuchKey", "NoSuchObject", "NoSuchBucket"):
            return None
        raise
    except Exception:
        # MinIO 不可用时由调用方退回本地文件
        return None


def open_object(key: str, offset: int = 0, length: int = 0) -> Any:
    """返回 MinIO 对象的 HTTPResponse（可迭代分块）。"""
    ensure_bucket()
    client = get_client()
    s = get_settings()
    return client.get_object(s.minio_bucket, key, offset=offset, length=length)


def delete_prefix(prefix: str) -> int:
    """删除某个前缀下的所有对象（项目/小说删除时清理）。"""
    s = get_settings()
    prefix = prefix.strip("/") + "/"
    removed = 0
    try:
        ensure_bucket()
        client = get_client()
        for obj in client.list_objects(s.minio_bucket, prefix=prefix, recursive=True):
            try:
                client.remove_object(s.minio_bucket, obj.object_name)
                removed += 1
            except Exception:
                pass
    except Exception:
        pass
    return removed


def check_health() -> dict[str, Any]:
    s = get_settings()
    try:
        ensure_bucket()
        ok = get_client().bucket_exists(s.minio_bucket)
        return {
            "ok": bool(ok),
            "endpoint": s.minio_endpoint,
            "bucket": s.minio_bucket,
            **({"error": "bucket 不存在"} if not ok else {}),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "endpoint": s.minio_endpoint, "bucket": s.minio_bucket, "error": str(exc)[:300]}
