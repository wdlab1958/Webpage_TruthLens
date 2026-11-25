"""MinIO object storage client for TruthLens file management."""

import os
import io
from pathlib import Path
from typing import Optional
from loguru import logger

try:
    from minio import Minio
    from minio.error import S3Error
    MINIO_AVAILABLE = True
except ImportError:
    MINIO_AVAILABLE = False
    logger.warning("minio package not installed - using local file storage fallback")


MINIO_ENDPOINT = os.getenv("MINIO_ENDPOINT", "localhost:9000")
# 2026-11-26: no default credentials. MinIO is used only when both variables are set explicitly;
# otherwise the client runs on the local-disk fallback (and says so in the boot log).
MINIO_ACCESS_KEY = os.getenv("MINIO_ROOT_USER", "").strip()
MINIO_SECRET_KEY = os.getenv("MINIO_ROOT_PASSWORD", "").strip()
MINIO_CONFIGURED = bool(MINIO_ACCESS_KEY and MINIO_SECRET_KEY)
MINIO_SECURE = os.getenv("MINIO_SECURE", "false").lower() == "true"

BUCKET_UPLOADS = "truthlens-uploads"
BUCKET_REPORTS = "truthlens-reports"
BUCKET_EVIDENCE = "truthlens-evidence"
BUCKET_BACKUPS = "truthlens-backups"

LOCAL_STORAGE_PATH = Path(os.getenv("LOCAL_STORAGE_PATH") or ("/app/data/storage" if Path("/app").exists()
                                                              else str(Path.home() / "ai_project/TruthLens/data/storage")))


class StorageClient:
    """Unified storage client with MinIO primary and local filesystem fallback."""

    def __init__(self):
        self._client: Optional[Minio] = None
        self._initialized = False

    def is_real_backend(self) -> bool:
        """True only when a live MinIO object store is connected (G-67)."""
        self._ensure_client()
        return self._client is not None

    def _ensure_client(self):
        if self._initialized:
            return
        self._initialized = True

        if not MINIO_AVAILABLE:
            logger.info("Using local file storage")
            return
        if not MINIO_CONFIGURED:
            logger.warning("MINIO_ROOT_USER / MINIO_ROOT_PASSWORD not set — object storage disabled, "
                           "using local file storage (no default credentials are tried)")
            return
        if MINIO_ACCESS_KEY.lower() == "minioadmin" and MINIO_SECRET_KEY.lower() == "minioadmin":
            logger.error("MinIO is configured with the vendor default credentials (minioadmin/minioadmin) — "
                         "refusing to use them; using local file storage. Set real credentials.")
            return

        try:
            self._client = Minio(
                MINIO_ENDPOINT,
                access_key=MINIO_ACCESS_KEY,
                secret_key=MINIO_SECRET_KEY,
                secure=MINIO_SECURE,
            )
            for bucket in [BUCKET_UPLOADS, BUCKET_REPORTS, BUCKET_EVIDENCE, BUCKET_BACKUPS]:
                if not self._client.bucket_exists(bucket):
                    self._client.make_bucket(bucket)
                    logger.info(f"Created MinIO bucket: {bucket}")
            logger.info("MinIO storage initialized")
        except Exception as e:
            logger.warning(f"MinIO connection failed, using local storage: {e}")
            self._client = None

    def upload_file(self, bucket: str, object_name: str, file_path: str, content_type: str = "application/octet-stream") -> str:
        """Upload a file to storage. Returns the storage path."""
        self._ensure_client()

        if self._client:
            try:
                self._client.fput_object(bucket, object_name, file_path, content_type=content_type)
                return f"minio://{bucket}/{object_name}"
            except S3Error as e:
                logger.error(f"MinIO upload failed: {e}")

        # Local fallback
        dest = LOCAL_STORAGE_PATH / bucket / object_name
        dest.parent.mkdir(parents=True, exist_ok=True)
        import shutil
        shutil.copy2(file_path, dest)
        return f"local://{bucket}/{object_name}"

    def upload_bytes(self, bucket: str, object_name: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Upload bytes to storage."""
        self._ensure_client()

        if self._client:
            try:
                self._client.put_object(
                    bucket, object_name, io.BytesIO(data), len(data),
                    content_type=content_type,
                )
                return f"minio://{bucket}/{object_name}"
            except S3Error as e:
                logger.error(f"MinIO upload failed: {e}")

        dest = LOCAL_STORAGE_PATH / bucket / object_name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        return f"local://{bucket}/{object_name}"

    def download_file(self, bucket: str, object_name: str, file_path: str) -> bool:
        """Download a file from storage."""
        self._ensure_client()

        if self._client:
            try:
                self._client.fget_object(bucket, object_name, file_path)
                return True
            except S3Error as e:
                logger.error(f"MinIO download failed: {e}")

        src = LOCAL_STORAGE_PATH / bucket / object_name
        if src.exists():
            import shutil
            shutil.copy2(src, file_path)
            return True
        return False

    def get_bytes(self, bucket: str, object_name: str) -> Optional[bytes]:
        """Download file as bytes."""
        self._ensure_client()

        if self._client:
            try:
                response = self._client.get_object(bucket, object_name)
                return response.read()
            except S3Error as e:
                logger.error(f"MinIO download failed: {e}")

        src = LOCAL_STORAGE_PATH / bucket / object_name
        if src.exists():
            return src.read_bytes()
        return None

    def delete_file(self, bucket: str, object_name: str) -> bool:
        """Delete a file from storage."""
        self._ensure_client()

        if self._client:
            try:
                self._client.remove_object(bucket, object_name)
                return True
            except S3Error as e:
                logger.error(f"MinIO delete failed: {e}")

        src = LOCAL_STORAGE_PATH / bucket / object_name
        if src.exists():
            src.unlink()
            return True
        return False

    def get_presigned_url(self, bucket: str, object_name: str, expires_hours: int = 24) -> Optional[str]:
        """Get a presigned download URL (MinIO only)."""
        self._ensure_client()

        if self._client:
            try:
                from datetime import timedelta
                return self._client.presigned_get_object(
                    bucket, object_name, expires=timedelta(hours=expires_hours)
                )
            except S3Error as e:
                logger.error(f"MinIO presigned URL failed: {e}")
        return None


_storage_client: Optional[StorageClient] = None


def _storage_purge(self, bucket: str, prefix: str = "", older_than_ts: Optional[float] = None) -> int:
    """Retention/deletion support (T6): remove objects under `prefix` and/or older than a timestamp,
    from MinIO when connected and always from the local fallback directory. Returns objects removed."""
    self._ensure_client()
    removed = 0
    if self._client:
        try:
            for obj in self._client.list_objects(bucket, prefix=prefix or None, recursive=True):
                lm = getattr(obj, "last_modified", None)
                if older_than_ts is not None and (lm is None or lm.timestamp() >= older_than_ts):
                    continue
                self._client.remove_object(bucket, obj.object_name)
                removed += 1
        except Exception as e:  # noqa: BLE001
            logger.warning(f"Storage purge on MinIO bucket {bucket} failed: {e}")
    base = (LOCAL_STORAGE_PATH / bucket).resolve() if LOCAL_STORAGE_PATH else None
    root = (base / prefix).resolve() if (base is not None and prefix) else base
    if base is not None and root is not None and (root == base or base in root.parents) and root.exists():
        for f in ([root] if root.is_file() else sorted(root.rglob("*"), reverse=True)):
            try:
                if f.is_file():
                    if older_than_ts is not None and f.stat().st_mtime >= older_than_ts:
                        continue
                    f.unlink()
                    removed += 1
                elif f.is_dir() and not any(f.iterdir()):
                    f.rmdir()
            except OSError:
                continue
    return removed


StorageClient.purge = _storage_purge


def get_storage_client() -> StorageClient:
    global _storage_client
    if _storage_client is None:
        _storage_client = StorageClient()
    return _storage_client
