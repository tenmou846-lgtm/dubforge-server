from pathlib import Path
from typing import List, Optional

import httpx

from app.config import settings
from app.providers.base import (
    ProviderConfigurationError,
    ProviderExecutionError,
    VoiceCloningProvider,
)


class ElevenLabsVoiceCloneProvider(VoiceCloningProvider):
    """Real voice cloning via ElevenLabs /v1/voices/add and multilingual v2 synthesis."""

    name = "elevenlabs_clone"

    async def create_voice_model(
        self,
        name: str,
        description: str,
        sample_paths: List[Path],
    ) -> str:
        if not settings.ELEVENLABS_API_KEY:
            raise ProviderConfigurationError(
                "ELEVENLABS_API_KEY is not configured on the server for ElevenLabs Voice Cloning."
            )
        url = "https://api.elevenlabs.io/v1/voices/add"
        headers = {"xi-api-key": settings.ELEVENLABS_API_KEY}
        data = {
            "name": name,
            "description": description or "Cloned voice model",
        }
        opened = []
        try:
            files = []
            for p in sample_paths:
                fh = open(p, "rb")
                opened.append(fh)
                files.append(("files", (p.name, fh, "audio/mpeg")))
            async with httpx.AsyncClient(timeout=180.0) as client:
                resp = await client.post(url, headers=headers, data=data, files=files)
        finally:
            for fh in opened:
                fh.close()

        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"ElevenLabs voice cloning failed ({resp.status_code}): {resp.text[:400]}"
            )
        voice_id = resp.json().get("voice_id")
        if not voice_id:
            raise ProviderExecutionError("ElevenLabs did not return a voice_id.")
        return str(voice_id)

    async def synthesize_cloned(
        self,
        provider_voice_id: str,
        text: str,
        language: str,
        output_path: Path,
        stability: float = 0.55,
        expressiveness: float = 0.65,
        emotion: str = "neutral",
        speed: float = 1.0,
        sample_path: Optional[Path] = None,
    ) -> Path:
        if not settings.ELEVENLABS_API_KEY:
            raise ProviderConfigurationError(
                "ELEVENLABS_API_KEY is not configured on the server for ElevenLabs Voice Cloning."
            )
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{provider_voice_id}"
        headers = {
            "xi-api-key": settings.ELEVENLABS_API_KEY,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        }
        body = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": max(0.0, min(1.0, stability)),
                "similarity_boost": 0.85,
                "style": max(0.0, min(1.0, expressiveness)),
                "use_speaker_boost": True,
                "speed": max(0.7, min(1.2, speed)),
            },
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, headers=headers, json=body)
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"ElevenLabs cloned synthesis failed ({resp.status_code}): {resp.text[:400]}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return output_path

    async def delete_voice_model(self, provider_voice_id: str) -> None:
        if not settings.ELEVENLABS_API_KEY:
            return
        url = f"https://api.elevenlabs.io/v1/voices/{provider_voice_id}"
        headers = {"xi-api-key": settings.ELEVENLABS_API_KEY}
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.delete(url, headers=headers)


class XTTSv2SelfHostedProvider(VoiceCloningProvider):
    """Self-hosted Coqui XTTS-v2 voice cloning worker adapter."""

    name = "xtts_v2"

    async def create_voice_model(
        self,
        name: str,
        description: str,
        sample_paths: List[Path],
    ) -> str:
        if not settings.XTTS_SERVER_URL:
            raise ProviderConfigurationError("XTTS_SERVER_URL is not configured.")
        url = f"{settings.XTTS_SERVER_URL.rstrip('/')}/clone_speaker"
        opened = []
        try:
            files = []
            for p in sample_paths:
                fh = open(p, "rb")
                opened.append(fh)
                files.append(("files", (p.name, fh, "audio/wav")))
            async with httpx.AsyncClient(timeout=120.0) as client:
                resp = await client.post(url, data={"name": name}, files=files)
        except httpx.HTTPError as exc:
            raise ProviderExecutionError(
                f"Cannot reach self-hosted XTTS-v2 server at {settings.XTTS_SERVER_URL}: {exc}"
            ) from exc
        finally:
            for fh in opened:
                fh.close()
        if resp.status_code >= 400:
            raise ProviderExecutionError(f"XTTS-v2 clone failed ({resp.status_code}): {resp.text[:400]}")
        return str(resp.json().get("speaker_id") or name)

    async def synthesize_cloned(
        self,
        provider_voice_id: str,
        text: str,
        language: str,
        output_path: Path,
        stability: float = 0.55,
        expressiveness: float = 0.65,
        emotion: str = "neutral",
        speed: float = 1.0,
        sample_path: Optional[Path] = None,
    ) -> Path:
        if not settings.XTTS_SERVER_URL:
            raise ProviderConfigurationError("XTTS_SERVER_URL is not configured.")
        url = f"{settings.XTTS_SERVER_URL.rstrip('/')}/tts"
        lang_code = "zh-cn" if language.lower() == "zh" else language.lower()
        payload = {
            "text": text,
            "speaker_id": provider_voice_id,
            "language": lang_code,
            "speed": speed,
            "temperature": max(0.1, min(1.0, expressiveness)),
        }
        try:
            async with httpx.AsyncClient(timeout=180.0) as client:
                resp = await client.post(url, json=payload)
        except httpx.HTTPError as exc:
            raise ProviderExecutionError(
                f"Cannot reach self-hosted XTTS-v2 server at {settings.XTTS_SERVER_URL}: {exc}"
            ) from exc
        if resp.status_code >= 400:
            raise ProviderExecutionError(f"XTTS-v2 TTS failed ({resp.status_code}): {resp.text[:400]}")
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return output_path

    async def delete_voice_model(self, provider_voice_id: str) -> None:
        return None


class FishAudioCloneProvider(VoiceCloningProvider):
    """Fish Audio API voice cloning adapter."""

    name = "fish_audio"

    async def create_voice_model(
        self,
        name: str,
        description: str,
        sample_paths: List[Path],
    ) -> str:
        if not settings.FISH_AUDIO_API_KEY:
            raise ProviderConfigurationError(
                "FISH_AUDIO_API_KEY is not configured on the server for Fish Audio cloning."
            )
        url = "https://api.fish.audio/model"
        headers = {"Authorization": f"Bearer {settings.FISH_AUDIO_API_KEY}"}
        opened = []
        try:
            files = []
            for p in sample_paths:
                fh = open(p, "rb")
                opened.append(fh)
                files.append(("voices", (p.name, fh, "audio/wav")))
            async with httpx.AsyncClient(timeout=180.0) as client:
                resp = await client.post(
                    url,
                    headers=headers,
                    data={"title": name, "description": description, "type": "tts", "train_mode": "fast"},
                    files=files,
                )
        finally:
            for fh in opened:
                fh.close()
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"Fish Audio voice cloning failed ({resp.status_code}): {resp.text[:400]}"
            )
        return str(resp.json()["_id"])

    async def synthesize_cloned(
        self,
        provider_voice_id: str,
        text: str,
        language: str,
        output_path: Path,
        stability: float = 0.55,
        expressiveness: float = 0.65,
        emotion: str = "neutral",
        speed: float = 1.0,
        sample_path: Optional[Path] = None,
    ) -> Path:
        if not settings.FISH_AUDIO_API_KEY:
            raise ProviderConfigurationError(
                "FISH_AUDIO_API_KEY is not configured on the server for Fish Audio cloning."
            )
        url = "https://api.fish.audio/v1/tts"
        headers = {
            "Authorization": f"Bearer {settings.FISH_AUDIO_API_KEY}",
            "Content-Type": "application/json",
        }
        payload = {
            "text": text,
            "reference_id": provider_voice_id,
            "format": "mp3",
            "prosody": {"speed": speed},
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"Fish Audio synthesis failed ({resp.status_code}): {resp.text[:400]}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return output_path

    async def delete_voice_model(self, provider_voice_id: str) -> None:
        if not settings.FISH_AUDIO_API_KEY:
            return
        url = f"https://api.fish.audio/model/{provider_voice_id}"
        headers = {"Authorization": f"Bearer {settings.FISH_AUDIO_API_KEY}"}
        async with httpx.AsyncClient(timeout=30.0) as client:
            await client.delete(url, headers=headers)
