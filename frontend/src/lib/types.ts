export type NavTab =
  | "dashboard"
  | "new_translation"
  | "projects"
  | "voice_library"
  | "history"
  | "settings";

export interface LanguageOption {
  code: string;
  name: string;
  native: string;
}

export interface SubtitleStyle {
  font_family: string;
  font_size: number;
  primary_color: string;
  outline_color: string;
  outline_width: number;
  position: "bottom" | "top" | "middle";
  background_opacity: number;
}

export interface SpeakerVoiceMapping {
  speaker_id: string;
  display_name: string;
  voice_id: string;
  voice_source: "standard" | "cloned";
  provider?: string;
  speed: number;
  pitch: number;
  volume: number;
}

export interface TranscriptSegment {
  id: string;
  project_id: string;
  segment_index: number;
  speaker_id: string;
  start_time: number;
  end_time: number;
  original_text: string;
  translations: Record<string, string>;
  voice_id?: string | null;
  voice_source: "standard" | "cloned";
  speed: number;
  pitch: number;
  volume: number;
}

export interface ExportRecord {
  id: string;
  project_id: string;
  export_type: string;
  target_language: string;
  resolution: string;
  format: string;
  file_size: number;
  status: string;
  created_at: string;
}

export interface Project {
  id: string;
  title: string;
  original_filename?: string;
  source_storage_key?: string;
  status: "draft" | "processing" | "completed" | "failed";
  progress: number;
  current_stage: string;
  error_message?: string | null;
  duration_seconds: number;
  width: number;
  height: number;
  fps: number;
  source_language: string;
  detected_language?: string | null;
  target_languages: string[];
  stt_provider: string;
  translation_provider: string;
  tts_provider: string;
  lipsync_enabled: boolean;
  lipsync_provider: string;
  subtitle_style: SubtitleStyle;
  speaker_mappings: SpeakerVoiceMapping[];
  dubbed_outputs: Record<string, string>;
  segments?: TranscriptSegment[];
  exports?: ExportRecord[];
  created_at: string;
  updated_at: string;
}

export interface VoiceFolder {
  id: string;
  name: string;
  created_at: string;
}

export interface VoiceQualityReport {
  duration_seconds: number;
  sample_rate: number;
  channels: number;
  rms_dbfs: number;
  peak_dbfs: number;
  clipping_ratio: number;
  estimated_snr_db: number;
  quality_score: number;
  verdict: string;
  warnings: string[];
}

export interface ClonedVoice {
  id: string;
  folder_id?: string | null;
  name: string;
  description: string;
  language_tags: string[];
  provider: string;
  provider_voice_id: string;
  sample_duration: number;
  quality_score: number;
  quality_report: VoiceQualityReport;
  consent_attested: boolean;
  created_at: string;
  updated_at: string;
}

export interface ProviderStatusPayload {
  stt: Array<{ id: string; label: string; configured: boolean; diarization: boolean }>;
  translation: Array<{ id: string; label: string; configured: boolean }>;
  tts: Array<{
    id: string;
    label: string;
    configured: boolean;
    voices: Array<{ voice_id: string; name: string; gender: string; style: string }>;
  }>;
  voice_cloning: Array<{ id: string; label: string; configured: boolean }>;
  lipsync: Array<{ id: string; label: string; configured: boolean }>;
  defaults: {
    stt: string;
    translation: string;
    tts: string;
    voice_cloning: string;
    lipsync: string;
  };
}
