from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional


class ProviderConfigurationError(RuntimeError):
    """Raised when a required server-side API key or endpoint URL is not configured."""


class ProviderExecutionError(RuntimeError):
    """Raised when an upstream AI provider returns an error or invalid response."""


@dataclass
class DiarizedSegment:
    speaker_id: str
    start_time: float
    end_time: float
    text: str


@dataclass
class STTResult:
    detected_language: str
    segments: List[DiarizedSegment]


class STTProvider(ABC):
    name: str

    @abstractmethod
    async def transcribe(self, audio_path: Path, source_language: str = "auto") -> STTResult:
        """Transcribe audio and return detected language + diarized segments."""


class TranslationProvider(ABC):
    name: str

    @abstractmethod
    async def translate_segments(
        self,
        segments: List[Dict[str, Any]],
        source_language: str,
        target_language: str,
    ) -> List[str]:
        """Translate a batch of dialogue segments preserving context and speaker tone."""


class TTSProvider(ABC):
    name: str

    @abstractmethod
    def list_voices(self) -> List[Dict[str, Any]]:
        """Return available standard voices for this provider."""

    @abstractmethod
    async def synthesize(
        self,
        text: str,
        voice_id: str,
        language: str,
        output_path: Path,
        speed: float = 1.0,
        pitch: float = 0.0,
    ) -> Path:
        """Generate speech audio to output_path."""


class VoiceCloningProvider(ABC):
    name: str

    @abstractmethod
    async def create_voice_model(
        self,
        name: str,
        description: str,
        sample_paths: List[Path],
    ) -> str:
        """Register/train a cloned voice model from audio samples and return provider_voice_id."""

    @abstractmethod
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
        """Synthesize speech using a cloned voice model."""

    @abstractmethod
    async def delete_voice_model(self, provider_voice_id: str) -> None:
        """Delete a cloned voice model from the provider."""


class LipSyncProvider(ABC):
    name: str

    @abstractmethod
    async def sync_lips(self, video_path: Path, audio_path: Path, output_path: Path) -> Path:
        """Synchronize video mouth movements with dubbed audio."""
