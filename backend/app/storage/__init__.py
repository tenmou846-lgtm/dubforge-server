from app.config import settings
from app.storage.base import StorageBackend
from app.storage.local import LocalObjectStorage
from app.storage.s3 import S3MultipartStorage


def get_storage() -> StorageBackend:
    if settings.STORAGE_BACKEND.lower() == "s3":
        return S3MultipartStorage()
    return LocalObjectStorage(settings.DATA_DIR / "objects")
