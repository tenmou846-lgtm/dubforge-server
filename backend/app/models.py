from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class SubtitleStyle(BaseModel):
    font_family: str = "Noto Sans"
    font_size: int = 24
    primary_color: str = "#FFFFFF"
    outline_color: str = "#000000"
    outline_width: int = 2
    position: Literal["bottom", "top", "middle"] = "bottom"
    background_opacity: float = 0.45


class SpeakerVoiceMapping(BaseModel):
    speaker_id: str
    display_name: str
    voice_id: str = "alloy"
    voice_source: Literal["standard", "cloned"] = "standard"
    provider: Optional[str] = None
    speed: float = 1.0
    pitch: float = 0.0  # semitones -12 to +12
    volume: float = 1.0


class TranscriptSegment(BaseModel):
    id: str
    project_id: str
    segment_index: int
    speaker_id: str = "SPEAKER_00"
    start_time: float
    end_time: float
    original_text: str
    translations: Dict[str, str] = Field(default_factory=dict)
    voice_id: Optional[str] = None
    voice_source: Literal["standard", "cloned"] = "standard"
    speed: float = 1.0
    pitch: float = 0.0
    volume: float = 1.0


class TranscriptSegmentUpdate(BaseModel):
    speaker_id: Optional[str] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    original_text: Optional[str] = None
    translations: Optional[Dict[str, str]] = None
    voice_id: Optional[str] = None
    voice_source: Optional[Literal["standard", "cloned"]] = None
    speed: Optional[float] = None
    pitch: Optional[float] = None
    volume: Optional[float] = None


class ProjectCreate(BaseModel):
    title: str
    upload_id: Optional[str] = None
    source_storage_key: Optional[str] = None
    original_filename: Optional[str] = None
    source_language: str = "auto"
    target_languages: List[str] = Field(default_factory=lambda: ["en"])
    stt_provider: Optional[str] = None
    translation_provider: Optional[str] = None
    tts_provider: Optional[str] = None
    lipsync_enabled: bool = False
    lipsync_provider: Optional[str] = None


class ProjectUpdate(BaseModel):
    title: Optional[str] = None
    source_language: Optional[str] = None
    target_languages: Optional[List[str]] = None
    stt_provider: Optional[str] = None
    translation_provider: Optional[str] = None
    tts_provider: Optional[str] = None
    lipsync_enabled: Optional[bool] = None
    lipsync_provider: Optional[str] = None
    subtitle_style: Optional[SubtitleStyle] = None
    speaker_mappings: Optional[List[SpeakerVoiceMapping]] = None


class ProcessRequest(BaseModel):
    mode: Literal["full", "transcribe_only", "translate_only", "dub_only"] = "full"
    target_language: Optional[str] = None


class ExportRequest(BaseModel):
    export_type: Literal[
        "original_with_dub",
        "dub_with_subtitles",
        "dub_without_subtitles",
        "subtitles_only",
        "audio_only",
    ] = "dub_with_subtitles"
    target_language: str = "en"
    resolution: Literal["original", "480p", "720p", "1080p", "4k"] = "original"
    format: Literal["mp4", "mov", "mkv", "webm", "mp3", "wav", "srt", "vtt", "txt"] = "mp4"


class UploadInitRequest(BaseModel):
    filename: str
    total_size: int
    chunk_size: Optional[int] = None
    content_type: Optional[str] = "application/octet-stream"
    purpose: Literal["video", "voice_sample"] = "video"


class VoiceFolderCreate(BaseModel):
    name: str


class VoiceUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    language_tags: Optional[List[str]] = None
    folder_id: Optional[str] = None


class VoiceGenerateRequest(BaseModel):
    text: str
    language: str = "en"
    speed: float = 1.0
    pitch: float = 0.0
    stability: float = 0.55
    expressiveness: float = 0.65
    emotion: str = "neutral"
    volume: float = 1.0
    output_format: Literal["mp3", "wav", "aac"] = "mp3"
    provider: Optional[str] = None


class StandardVoicePreviewRequest(BaseModel):
    voice_id: str
    text: str = "Hello, this is a preview of the selected dubbing voice."
    language: str = "en"
    provider: Optional[str] = None
    speed: float = 1.0
    pitch: float = 0.0
    volume: float = 1.0
