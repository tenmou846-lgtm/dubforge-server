from pathlib import Path

import httpx

from app.config import settings
from app.providers.base import (
    LipSyncProvider,
    ProviderConfigurationError,
    ProviderExecutionError,
)


class SyncLabsLipSyncProvider(LipSyncProvider):
    name = "synclabs"

    async def sync_lips(self, video_path: Path, audio_path: Path, output_path: Path) -> Path:
        if not settings.SYNCLABS_API_KEY:
            raise ProviderConfigurationError(
                "SYNCLABS_API_KEY is not configured on the server for SyncLabs lip-sync."
            )
        raise ProviderExecutionError(
            "SyncLabs requires publicly reachable media URLs (configure S3_BUCKET with presigned URLs or use wav2lip_selfhosted)."
        )


class SelfHostedWav2LipProvider(LipSyncProvider):
    name = "wav2lip_selfhosted"

    async def sync_lips(self, video_path: Path, audio_path: Path, output_path: Path) -> Path:
        if not settings.WAV2LIP_SERVER_URL:
            raise ProviderConfigurationError("WAV2LIP_SERVER_URL is not configured.")
        url = f"{settings.WAV2LIP_SERVER_URL.rstrip('/')}/lipsync"
        try:
            with open(video_path, "rb") as vf, open(audio_path, "rb") as af:
                files = {
                    "video": (video_path.name, vf, "video/mp4"),
                    "audio": (audio_path.name, af, "audio/wav"),
                }
                async with httpx.AsyncClient(timeout=600.0) as client:
                    resp = await client.post(url, files=files)
        except httpx.HTTPError as exc:
            raise ProviderExecutionError(
                f"Cannot reach self-hosted Wav2Lip server at {settings.WAV2LIP_SERVER_URL}: {exc}"
            ) from exc
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"Wav2Lip lip-sync failed ({resp.status_code}): {resp.text[:400]}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return output_path
