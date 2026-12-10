import shutil
from typing import Any, Dict, Optional

from app.config import settings
from app.providers.base import (
    LipSyncProvider,
    STTProvider,
    TranslationProvider,
    TTSProvider,
    VoiceCloningProvider,
)
from app.providers.lipsync import SelfHostedWav2LipProvider, SyncLabsLipSyncProvider
from app.providers.stt import DeepgramProvider, LocalWhisperProvider, OpenAIWhisperProvider
from app.providers.translation import (
    DeepLTranslationProvider,
    GoogleTranslateProvider,
    OpenAITranslationProvider,
)
from app.providers.tts import AzureTTSProvider, ElevenLabsTTSProvider, OpenAITTSProvider
from app.providers.voice_cloning import (
    ElevenLabsVoiceCloneProvider,
    FishAudioCloneProvider,
    XTTSv2SelfHostedProvider,
)

STT_PROVIDERS = {
    "openai_whisper": OpenAIWhisperProvider,
    "deepgram": DeepgramProvider,
    "local_whisper": LocalWhisperProvider,
}

TRANSLATION_PROVIDERS = {
    "openai": OpenAITranslationProvider,
    "deepl": DeepLTranslationProvider,
    "google_translate": GoogleTranslateProvider,
}

TTS_PROVIDERS = {
    "openai_tts": OpenAITTSProvider,
    "elevenlabs": ElevenLabsTTSProvider,
    "azure": AzureTTSProvider,
}

VOICE_CLONE_PROVIDERS = {
    "elevenlabs_clone": ElevenLabsVoiceCloneProvider,
    "xtts_v2": XTTSv2SelfHostedProvider,
    "fish_audio": FishAudioCloneProvider,
}

LIPSYNC_PROVIDERS = {
    "synclabs": SyncLabsLipSyncProvider,
    "wav2lip_selfhosted": SelfHostedWav2LipProvider,
}


def get_stt_provider(name: Optional[str] = None) -> STTProvider:
    key = name or settings.DEFAULT_STT_PROVIDER
    cls = STT_PROVIDERS.get(key)
    if not cls:
        raise ValueError(f"Unknown STT provider: {key}")
    return cls()


def get_translation_provider(name: Optional[str] = None) -> TranslationProvider:
    key = name or settings.DEFAULT_TRANSLATION_PROVIDER
    cls = TRANSLATION_PROVIDERS.get(key)
    if not cls:
        raise ValueError(f"Unknown Translation provider: {key}")
    return cls()


def get_tts_provider(name: Optional[str] = None) -> TTSProvider:
    key = name or settings.DEFAULT_TTS_PROVIDER
    cls = TTS_PROVIDERS.get(key)
    if not cls:
        raise ValueError(f"Unknown TTS provider: {key}")
    return cls()


def get_voice_clone_provider(name: Optional[str] = None) -> VoiceCloningProvider:
    key = name or settings.DEFAULT_VOICE_CLONE_PROVIDER
    cls = VOICE_CLONE_PROVIDERS.get(key)
    if not cls:
        raise ValueError(f"Unknown Voice Cloning provider: {key}")
    return cls()


def get_lipsync_provider(name: Optional[str] = None) -> Optional[LipSyncProvider]:
    key = name or settings.DEFAULT_LIPSYNC_PROVIDER
    if not key or key == "none":
        return None
    cls = LIPSYNC_PROVIDERS.get(key)
    if not cls:
        raise ValueError(f"Unknown Lip-Sync provider: {key}")
    return cls()


def get_provider_status() -> Dict[str, Any]:
    """Return server-side provider availability without ever exposing secret API keys."""
    return {
        "stt": [
            {
                "id": "openai_whisper",
                "label": "OpenAI Whisper",
                "configured": bool(settings.OPENAI_API_KEY),
                "diarization": False,
            },
            {
                "id": "deepgram",
                "label": "Deepgram Nova-2 (Multi-Speaker Diarization)",
                "configured": bool(settings.DEEPGRAM_API_KEY),
                "diarization": True,
            },
            {
                "id": "local_whisper",
                "label": "Local Whisper CLI",
                "configured": bool(shutil.which("whisper")),
                "diarization": False,
            },
        ],
        "translation": [
            {
                "id": "openai",
                "label": f"OpenAI ({settings.OPENAI_TRANSLATION_MODEL})",
                "configured": bool(settings.OPENAI_API_KEY),
            },
            {
                "id": "deepl",
                "label": "DeepL API",
                "configured": bool(settings.DEEPL_API_KEY),
            },
            {
                "id": "google_translate",
                "label": "Google Cloud Translation",
                "configured": bool(settings.GOOGLE_TRANSLATE_API_KEY),
            },
        ],
        "tts": [
            {
                "id": "openai_tts",
                "label": "OpenAI TTS",
                "configured": bool(settings.OPENAI_API_KEY),
                "voices": OpenAITTSProvider().list_voices(),
            },
            {
                "id": "elevenlabs",
                "label": "ElevenLabs Standard TTS",
                "configured": bool(settings.ELEVENLABS_API_KEY),
                "voices": ElevenLabsTTSProvider().list_voices(),
            },
            {
                "id": "azure",
                "label": "Azure Cognitive Speech",
                "configured": bool(settings.AZURE_SPEECH_KEY),
                "voices": AzureTTSProvider().list_voices(),
            },
        ],
        "voice_cloning": [
            {
                "id": "elevenlabs_clone",
                "label": "ElevenLabs Voice Cloning",
                "configured": bool(settings.ELEVENLABS_API_KEY),
            },
            {
                "id": "xtts_v2",
                "label": "Self-Hosted Coqui XTTS-v2",
                "configured": bool(settings.XTTS_SERVER_URL),
            },
            {
                "id": "fish_audio",
                "label": "Fish Audio Voice Cloning",
                "configured": bool(settings.FISH_AUDIO_API_KEY),
            },
        ],
        "lipsync": [
            {"id": "none", "label": "Disabled (Fastest)", "configured": True},
            {
                "id": "wav2lip_selfhosted",
                "label": "Self-Hosted Wav2Lip / MuseTalk",
                "configured": bool(settings.WAV2LIP_SERVER_URL),
            },
            {
                "id": "synclabs",
                "label": "SyncLabs API",
                "configured": bool(settings.SYNCLABS_API_KEY),
            },
        ],
        "defaults": {
            "stt": settings.DEFAULT_STT_PROVIDER,
            "translation": settings.DEFAULT_TRANSLATION_PROVIDER,
            "tts": settings.DEFAULT_TTS_PROVIDER,
            "voice_cloning": settings.DEFAULT_VOICE_CLONE_PROVIDER,
            "lipsync": settings.DEFAULT_LIPSYNC_PROVIDER,
        },
    }
