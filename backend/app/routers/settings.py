import shutil

from fastapi import APIRouter

from app.config import SUPPORTED_LANGUAGES, settings
from app.providers.registry import get_provider_status

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("/providers")
def list_providers():
    return get_provider_status()


@router.get("/languages")
def list_languages():
    return {"languages": SUPPORTED_LANGUAGES}


@router.get("/system")
def system_info():
    return {
        "storage_backend": settings.STORAGE_BACKEND,
        "segment_duration_seconds": settings.SEGMENT_DURATION_SECONDS,
        "max_concurrent_jobs": settings.MAX_CONCURRENT_JOBS,
        "chunk_size_bytes": settings.CHUNK_SIZE_BYTES,
        "ffmpeg_available": bool(shutil.which("ffmpeg")),
        "ffprobe_available": bool(shutil.which("ffprobe")),
    }
