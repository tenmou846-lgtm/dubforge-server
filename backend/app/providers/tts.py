from pathlib import Path
from typing import Any, Dict, List
from xml.sax.saxutils import escape

import httpx

from app.config import settings
from app.providers.base import (
    ProviderConfigurationError,
    ProviderExecutionError,
    TTSProvider,
)


class OpenAITTSProvider(TTSProvider):
    name = "openai_tts"

    VOICES = [
        {"voice_id": "alloy", "name": "Alloy", "gender": "neutral", "style": "balanced"},
        {"voice_id": "echo", "name": "Echo", "gender": "male", "style": "warm"},
        {"voice_id": "fable", "name": "Fable", "gender": "neutral", "style": "expressive"},
        {"voice_id": "onyx", "name": "Onyx", "gender": "male", "style": "deep"},
        {"voice_id": "nova", "name": "Nova", "gender": "female", "style": "bright"},
        {"voice_id": "shimmer", "name": "Shimmer", "gender": "female", "style": "clear"},
    ]

    def list_voices(self) -> List[Dict[str, Any]]:
        return self.VOICES

    async def synthesize(
        self,
        text: str,
        voice_id: str,
        language: str,
        output_path: Path,
        speed: float = 1.0,
        pitch: float = 0.0,
    ) -> Path:
        if not settings.OPENAI_API_KEY:
            raise ProviderConfigurationError(
                "OPENAI_API_KEY is not configured on the server for OpenAI TTS."
            )
        url = f"{settings.OPENAI_BASE_URL.rstrip('/')}/audio/speech"
        headers = {
            "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
            "Content-Type": "application/json",
        }
        body = {
            "model": "gpt-4o-mini-tts",
            "voice": voice_id or "alloy",
            "input": text,
            "speed": max(0.25, min(4.0, speed)),
            "response_format": "mp3",
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, headers=headers, json=body)
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"OpenAI TTS failed ({resp.status_code}): {resp.text[:400]}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return output_path


class ElevenLabsTTSProvider(TTSProvider):
    name = "elevenlabs"

    VOICES = [
        {"voice_id": "21m00Tcm4TlvDq8ikWAM", "name": "Rachel", "gender": "female", "style": "calm"},
        {"voice_id": "AZnzlk1XvdvUeBnXmlld", "name": "Domi", "gender": "female", "style": "strong"},
        {"voice_id": "EXAVITQu4vr4xnSDxMaL", "name": "Bella", "gender": "female", "style": "soft"},
        {"voice_id": "ErXwobaYiN019PkySvjV", "name": "Antoni", "gender": "male", "style": "well-rounded"},
        {"voice_id": "VR6AewLTigWG4xSOukaG", "name": "Arnold", "gender": "male", "style": "crisp"},
        {"voice_id": "pNInz6obpgDQGcFmaJgB", "name": "Adam", "gender": "male", "style": "deep"},
    ]

    def list_voices(self) -> List[Dict[str, Any]]:
        return self.VOICES

    async def synthesize(
        self,
        text: str,
        voice_id: str,
        language: str,
        output_path: Path,
        speed: float = 1.0,
        pitch: float = 0.0,
    ) -> Path:
        if not settings.ELEVENLABS_API_KEY:
            raise ProviderConfigurationError(
                "ELEVENLABS_API_KEY is not configured on the server for ElevenLabs TTS."
            )
        vid = voice_id or "21m00Tcm4TlvDq8ikWAM"
        url = f"https://api.elevenlabs.io/v1/text-to-speech/{vid}"
        headers = {
            "xi-api-key": settings.ELEVENLABS_API_KEY,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        }
        body = {
            "text": text,
            "model_id": "eleven_multilingual_v2",
            "voice_settings": {
                "stability": 0.5,
                "similarity_boost": 0.75,
                "speed": max(0.7, min(1.2, speed)),
            },
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, headers=headers, json=body)
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"ElevenLabs TTS failed ({resp.status_code}): {resp.text[:400]}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return output_path


class AzureTTSProvider(TTSProvider):
    name = "azure"

    VOICES = [
        {"voice_id": "en-US-JennyNeural", "name": "Jenny (EN-US)", "gender": "female", "style": "conversational"},
        {"voice_id": "en-US-GuyNeural", "name": "Guy (EN-US)", "gender": "male", "style": "newscast"},
        {"voice_id": "zh-CN-XiaoxiaoNeural", "name": "Xiaoxiao (ZH-CN)", "gender": "female", "style": "warm"},
        {"voice_id": "zh-CN-YunxiNeural", "name": "Yunxi (ZH-CN)", "gender": "male", "style": "narration"},
        {"voice_id": "ja-JP-NanamiNeural", "name": "Nanami (JA-JP)", "gender": "female", "style": "natural"},
        {"voice_id": "ko-KR-SunHiNeural", "name": "SunHi (KO-KR)", "gender": "female", "style": "natural"},
        {"voice_id": "fil-PH-BlessicaNeural", "name": "Blessica (FIL-PH)", "gender": "female", "style": "natural"},
        {"voice_id": "es-ES-ElviraNeural", "name": "Elvira (ES-ES)", "gender": "female", "style": "natural"},
    ]

    def list_voices(self) -> List[Dict[str, Any]]:
        return self.VOICES

    async def synthesize(
        self,
        text: str,
        voice_id: str,
        language: str,
        output_path: Path,
        speed: float = 1.0,
        pitch: float = 0.0,
    ) -> Path:
        if not settings.AZURE_SPEECH_KEY:
            raise ProviderConfigurationError(
                "AZURE_SPEECH_KEY is not configured on the server for Azure TTS."
            )
        vid = voice_id or "en-US-JennyNeural"
        rate_pct = int((speed - 1.0) * 100)
        rate_str = f"{rate_pct:+d}%"
        pitch_str = f"{int(pitch):+d}st"
        ssml = (
            "<speak version='1.0' xml:lang='en-US'>"
            f"<voice name='{escape(vid)}'>"
            f"<prosody rate='{rate_str}' pitch='{pitch_str}'>{escape(text)}</prosody>"
            "</voice></speak>"
        )
        url = f"https://{settings.AZURE_SPEECH_REGION}.tts.speech.microsoft.com/cognitiveservices/v1"
        headers = {
            "Ocp-Apim-Subscription-Key": settings.AZURE_SPEECH_KEY,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-96kbitrate-mono-mp3",
        }
        async with httpx.AsyncClient(timeout=120.0) as client:
            resp = await client.post(url, headers=headers, content=ssml.encode("utf-8"))
        if resp.status_code >= 400:
            raise ProviderExecutionError(
                f"Azure TTS failed ({resp.status_code}): {resp.text[:400]}"
            )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(resp.content)
        return output_path
