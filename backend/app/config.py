import os
from pathlib import Path
from typing import List


class Settings:
    """Server-side configuration. No arbitrary duration, upload size, or storage quotas."""

    APP_ENV: str = os.getenv("APP_ENV", "development")
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))

    @property
    def CORS_ORIGINS(self) -> List[str]:
        raw = os.getenv("CORS_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000")
        return [o.strip() for o in raw.split(",") if o.strip()]

    @property
    def DATA_DIR(self) -> Path:
        p = Path(os.getenv("DATA_DIR", "./data")).resolve()
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def DB_PATH(self) -> Path:
        return self.DATA_DIR / "dubforge.db"

    STORAGE_BACKEND: str = os.getenv("STORAGE_BACKEND", "local")  # "local" or "s3"
    S3_BUCKET: str = os.getenv("S3_BUCKET", "")
    S3_ENDPOINT_URL: str = os.getenv("S3_ENDPOINT_URL", "")
    S3_ACCESS_KEY_ID: str = os.getenv("S3_ACCESS_KEY_ID", "")
    S3_SECRET_ACCESS_KEY: str = os.getenv("S3_SECRET_ACCESS_KEY", "")
    S3_REGION: str = os.getenv("S3_REGION", "us-east-1")

    # Long video segmentation & background queue settings
    SEGMENT_DURATION_SECONDS: int = int(os.getenv("SEGMENT_DURATION_SECONDS", "300"))
    MAX_CONCURRENT_JOBS: int = int(os.getenv("MAX_CONCURRENT_JOBS", "2"))
    MAX_RETRIES: int = int(os.getenv("MAX_RETRIES", "3"))
    CHUNK_SIZE_BYTES: int = int(os.getenv("CHUNK_SIZE_BYTES", str(5 * 1024 * 1024)))

    # Default interchangeable AI providers
    DEFAULT_STT_PROVIDER: str = os.getenv("DEFAULT_STT_PROVIDER", "openai_whisper")
    DEFAULT_TRANSLATION_PROVIDER: str = os.getenv("DEFAULT_TRANSLATION_PROVIDER", "openai")
    DEFAULT_TTS_PROVIDER: str = os.getenv("DEFAULT_TTS_PROVIDER", "openai_tts")
    DEFAULT_VOICE_CLONE_PROVIDER: str = os.getenv("DEFAULT_VOICE_CLONE_PROVIDER", "elevenlabs_clone")
    DEFAULT_LIPSYNC_PROVIDER: str = os.getenv("DEFAULT_LIPSYNC_PROVIDER", "none")

    # Server-only API keys (never exposed to clients)
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    OPENAI_BASE_URL: str = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1")
    OPENAI_TRANSLATION_MODEL: str = os.getenv("OPENAI_TRANSLATION_MODEL", "gpt-4o-mini")

    DEEPGRAM_API_KEY: str = os.getenv("DEEPGRAM_API_KEY", "")
    DEEPL_API_KEY: str = os.getenv("DEEPL_API_KEY", "")
    GOOGLE_TRANSLATE_API_KEY: str = os.getenv("GOOGLE_TRANSLATE_API_KEY", "")
    ELEVENLABS_API_KEY: str = os.getenv("ELEVENLABS_API_KEY", "")
    AZURE_SPEECH_KEY: str = os.getenv("AZURE_SPEECH_KEY", "")
    AZURE_SPEECH_REGION: str = os.getenv("AZURE_SPEECH_REGION", "eastus")
    XTTS_SERVER_URL: str = os.getenv("XTTS_SERVER_URL", "http://localhost:8020")
    FISH_AUDIO_API_KEY: str = os.getenv("FISH_AUDIO_API_KEY", "")
    SYNCLABS_API_KEY: str = os.getenv("SYNCLABS_API_KEY", "")
    WAV2LIP_SERVER_URL: str = os.getenv("WAV2LIP_SERVER_URL", "http://localhost:8030")


settings = Settings()

SUPPORTED_LANGUAGES = [
    {"code": "zh", "name": "Chinese (Mandarin)", "native": "中文"},
    {"code": "en", "name": "English", "native": "English"},
    {"code": "ja", "name": "Japanese", "native": "日本語"},
    {"code": "ko", "name": "Korean", "native": "한국어"},
    {"code": "fil", "name": "Filipino / Tagalog", "native": "Filipino"},
    {"code": "es", "name": "Spanish", "native": "Español"},
    {"code": "fr", "name": "French", "native": "Français"},
    {"code": "de", "name": "German", "native": "Deutsch"},
    {"code": "pt", "name": "Portuguese", "native": "Português"},
    {"code": "it", "name": "Italian", "native": "Italiano"},
    {"code": "ru", "name": "Russian", "native": "Русский"},
    {"code": "ar", "name": "Arabic", "native": "العربية"},
    {"code": "hi", "name": "Hindi", "native": "हिन्दी"},
    {"code": "vi", "name": "Vietnamese", "native": "Tiếng Việt"},
    {"code": "th", "name": "Thai", "native": "ไทย"},
    {"code": "id", "name": "Indonesian", "native": "Bahasa Indonesia"},
]
