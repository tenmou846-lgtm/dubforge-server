"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Download,
  Loader2,
  Play,
  RefreshCw,
  Save,
  Sliders,
  Sparkles,
  Subtitles,
  Volume2,
} from "lucide-react";
import { api, API_URL, WS_URL } from "@/lib/api";
import {
  ClonedVoice,
  LanguageOption,
  Project,
  ProviderStatusPayload,
  SpeakerVoiceMapping,
  SubtitleStyle,
  TranscriptSegment,
} from "@/lib/types";

interface WorkspaceViewProps {
  projectId: string | null;
  languages: LanguageOption[];
  providers: ProviderStatusPayload | null;
  clonedVoices: ClonedVoice[];
  onGoDashboard: () => void;
}

export default function WorkspaceView({
  projectId,
  languages,
  providers,
  clonedVoices,
  onGoDashboard,
}: WorkspaceViewProps) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const dubAudioRef = useRef<HTMLAudioElement>(null);

  const [project, setProject] = useState<Project | null>(null);
  const [activeLang, setActiveLang] = useState("en");
  const [audioMode, setAudioMode] = useState<"original" | "dubbed">("dubbed");
  const [currentTime, setCurrentTime] = useState(0);
  const [wsStage, setWsStage] = useState<string>("");
  const [wsProgress, setWsProgress] = useState<number>(0);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  // Export modal state
  const [exportOpen, setExportOpen] = useState(false);
  const [exportType, setExportType] = useState("dub_with_subtitles");
  const [exportResolution, setExportResolution] = useState("original");
  const [exportFormat, setExportFormat] = useState("mp4");
  const [exporting, setExporting] = useState(false);
  const [activeRightTab, setActiveRightTab] = useState<"voices" | "subtitles">("voices");

  const loadProject = async (id: string) => {
    const p = await api.getProject(id);
    setProject(p);
    setWsProgress(p.progress);
    setWsStage(p.current_stage);
    setErrorMsg(p.error_message || null);
    if (p.target_languages.length > 0 && !p.target_languages.includes(activeLang)) {
      setActiveLang(p.target_languages[0]);
    }
  };

  useEffect(() => {
    if (!projectId) return;
    void loadProject(projectId);

    const ws = new WebSocket(`${WS_URL}/ws/projects/${projectId}`);
    ws.onmessage = (evt) => {
      try {
        const msg = JSON.parse(evt.data);
        setWsProgress(msg.progress ?? 0);
        setWsStage(msg.stage ?? "");
        if (msg.error) setErrorMsg(msg.error);
        if (msg.status === "completed" || msg.status === "failed") {
          void loadProject(projectId);
        } else {
          setProject((prev) =>
            prev
              ? { ...prev, status: msg.status, progress: msg.progress, current_stage: msg.stage }
              : prev
          );
        }
      } catch {
        // ignore malformed frames
      }
    };
    return () => ws.close();
  }, [projectId]);

  const hasDubbedAudio = Boolean(project?.dubbed_outputs?.[activeLang]);

  // Keep dubbed <audio> synchronized with <video>
  useEffect(() => {
    const v = videoRef.current;
    const a = dubAudioRef.current;
    if (!v || !a) return;

    const onPlay = () => {
      if (audioMode === "dubbed" && hasDubbedAudio) {
        a.currentTime = v.currentTime;
        void a.play().catch(() => {});
      }
    };
    const onPause = () => a.pause();
    const onSeeked = () => {
      a.currentTime = v.currentTime;
    };
    v.addEventListener("play", onPlay);
    v.addEventListener("pause", onPause);
    v.addEventListener("seeked", onSeeked);
    return () => {
      v.removeEventListener("play", onPlay);
      v.removeEventListener("pause", onPause);
      v.removeEventListener("seeked", onSeeked);
    };
  }, [audioMode, hasDubbedAudio, activeLang]);

  const activeSubtitleText = useMemo(() => {
    const segs = project?.segments || [];
    const match = segs.find((s) => currentTime >= s.start_time && currentTime <= s.end_time);
    if (!match) return "";
    return match.translations?.[activeLang] || match.original_text || "";
  }, [project?.segments, currentTime, activeLang]);

  if (!projectId) {
    return (
      <div className="flex flex-col items-center justify-center rounded-2xl border border-studio-border bg-studio-panel p-12 text-center">
        <Sparkles className="mb-3 h-10 w-10 text-indigo-400" />
        <h2 className="text-lg font-semibold text-white">No Active Translation Project</h2>
        <p className="mt-1 text-sm text-slate-400">
          Upload a video from the Dashboard or open an existing project to enter the workspace.
        </p>
        <button
          onClick={onGoDashboard}
          className="mt-4 rounded-xl bg-studio-accent px-4 py-2 text-sm font-semibold text-white hover:bg-studio-accentHover"
        >
          Go to Dashboard Upload
        </button>
      </div>
    );
  }

  if (!project) {
    return (
      <div className="flex items-center gap-2 text-sm text-slate-400">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading workspace...
      </div>
    );
  }

  const standardVoices =
    providers?.tts.find((t) => t.id === project.tts_provider)?.voices || [];

  const handleRunPipeline = async (mode: "full" | "translate_only" | "dub_only") => {
    setErrorMsg(null);
    try {
      await api.processProject(project.id, mode, activeLang);
      setProject({ ...project, status: "processing", current_stage: "queued", progress: 0 });
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Failed to start processing");
    }
  };

  const handleSaveProjectSettings = async (patch: Record<string, unknown>) => {
    setSaving(true);
    try {
      const updated = await api.updateProject(project.id, patch);
      setProject((prev) => (prev ? { ...prev, ...updated } : prev));
    } finally {
      setSaving(false);
    }
  };

  const handleSegmentChange = async (
    seg: TranscriptSegment,
    field: "original_text" | "translated_text" | "start_time" | "end_time",
    value: string | number
  ) => {
    const payload: Partial<TranscriptSegment> = {};
    if (field === "original_text") payload.original_text = String(value);
    if (field === "start_time") payload.start_time = Number(value);
    if (field === "end_time") payload.end_time = Number(value);
    if (field === "translated_text") {
      payload.translations = { ...seg.translations, [activeLang]: String(value) };
    }
    const updated = await api.updateSegment(project.id, seg.id, payload);
    setProject((prev) =>
      prev
        ? {
            ...prev,
            segments: prev.segments?.map((s) => (s.id === seg.id ? updated : s)),
          }
        : prev
    );
  };

  const updateSpeakerMapping = (idx: number, patch: Partial<SpeakerVoiceMapping>) => {
    const next = [...project.speaker_mappings];
    next[idx] = { ...next[idx], ...patch };
    setProject({ ...project, speaker_mappings: next });
  };

  const previewSpeakerVoice = async (m: SpeakerVoiceMapping) => {
    setErrorMsg(null);
    try {
      const blob =
        m.voice_source === "cloned"
          ? await api.generateClonedSpeech(m.voice_id, {
              text: "Hello, this is a preview of the assigned cloned dubbing voice.",
              language: activeLang,
              speed: m.speed,
              pitch: m.pitch,
              volume: m.volume,
              output_format: "mp3",
            })
          : await api.previewStandardVoice({
              voice_id: m.voice_id,
              provider: project.tts_provider,
              language: activeLang,
              speed: m.speed,
              pitch: m.pitch,
              volume: m.volume,
            });
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      await audio.play();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Voice preview failed");
    }
  };

  const handleExport = async () => {
    setExporting(true);
    setErrorMsg(null);
    try {
      const res = await api.exportProject(project.id, {
        export_type: exportType,
        target_language: activeLang,
        resolution: exportResolution,
        format: exportFormat,
      });
      window.open(`${API_URL}/api/projects/exports/${res.id}/download`, "_blank");
      setExportOpen(false);
      await loadProject(project.id);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Export failed");
    } finally {
      setExporting(false);
    }
  };

  const subStyle: SubtitleStyle = project.subtitle_style || {
    font_family: "Noto Sans",
    font_size: 24,
    primary_color: "#FFFFFF",
    outline_color: "#000000",
    outline_width: 2,
    position: "bottom",
    background_opacity: 0.45,
  };

  return (
    <div className="space-y-5">
      {/* Top Toolbar */}
      <div className="flex flex-col gap-3 rounded-2xl border border-studio-border bg-studio-panel p-4 lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl font-bold text-white">{project.title}</h1>
            <span className="rounded-full bg-indigo-500/15 px-2.5 py-0.5 text-xs font-medium text-indigo-300">
              {project.status}
            </span>
          </div>
          <div className="mt-1 text-xs text-slate-400">
            {project.width}×{project.height} • {project.fps} fps •{" "}
            {Math.round(project.duration_seconds)}s • Detected:{" "}
            {project.detected_language || project.source_language}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            value={activeLang}
            onChange={(e) => setActiveLang(e.target.value)}
            className="rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-xs text-white"
          >
            {languages.map((l) => (
              <option key={l.code} value={l.code}>
                Target: {l.name}
              </option>
            ))}
          </select>

          <button
            onClick={() => handleRunPipeline("full")}
            disabled={project.status === "processing"}
            className="inline-flex items-center gap-1.5 rounded-xl bg-studio-accent px-3.5 py-2 text-xs font-semibold text-white hover:bg-studio-accentHover disabled:opacity-50"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${project.status === "processing" ? "animate-spin" : ""}`} />
            Run Full Pipeline
          </button>

          <button
            onClick={() => handleRunPipeline("dub_only")}
            disabled={project.status === "processing"}
            className="inline-flex items-center gap-1.5 rounded-xl border border-studio-border bg-studio-card px-3.5 py-2 text-xs font-semibold text-slate-200 hover:bg-slate-800 disabled:opacity-50"
          >
            <Volume2 className="h-3.5 w-3.5" /> Re-Dub Audio
          </button>

          <button
            onClick={() => setExportOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
          >
            <Download className="h-3.5 w-3.5" /> Export
          </button>
        </div>
      </div>

      {/* Live Progress / Error Banner */}
      {project.status === "processing" && (
        <div className="rounded-xl border border-indigo-500/40 bg-indigo-500/10 p-3.5">
          <div className="flex items-center justify-between text-xs text-indigo-200">
            <span>Processing stage: {wsStage}</span>
            <span>{wsProgress}%</span>
          </div>
          <div className="mt-2 h-2 w-full overflow-hidden rounded-full bg-slate-900">
            <div className="h-full bg-indigo-500 transition-all" style={{ width: `${wsProgress}%` }} />
          </div>
        </div>
      )}

      {errorMsg && (
        <div className="flex items-start gap-3 rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
          <AlertTriangle className="h-5 w-5 shrink-0 text-red-400" />
          <div>
            <div className="font-semibold">AI Service / Processing Error</div>
            <div className="mt-0.5 text-xs text-red-300">{errorMsg}</div>
          </div>
        </div>
      )}

      {/* Main Split Studio */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Video Player + Controls */}
        <div className="space-y-4 xl:col-span-7">
          <div className="relative overflow-hidden rounded-2xl border border-studio-border bg-black">
            <video
              ref={videoRef}
              src={`${API_URL}/api/projects/${project.id}/media`}
              controls
              muted={audioMode === "dubbed" && hasDubbedAudio}
              onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime)}
              className="aspect-video w-full object-contain"
            />
            {hasDubbedAudio && (
              <audio
                ref={dubAudioRef}
                src={`${API_URL}/api/projects/${project.id}/dubbed-audio/${activeLang}`}
              />
            )}
            {activeSubtitleText && (
              <div
                className={`pointer-events-none absolute inset-x-4 flex justify-center ${
                  subStyle.position === "top"
                    ? "top-4"
                    : subStyle.position === "middle"
                    ? "top-1/2 -translate-y-1/2"
                    : "bottom-12"
                }`}
              >
                <span
                  className="rounded px-3 py-1 text-center font-medium"
                  style={{
                    fontSize: `${Math.max(14, Math.min(32, subStyle.font_size * 0.75))}px`,
                    color: subStyle.primary_color,
                    backgroundColor: `rgba(0,0,0,${subStyle.background_opacity})`,
                    textShadow: `0 0 ${subStyle.outline_width}px ${subStyle.outline_color}`,
                  }}
                >
                  {activeSubtitleText}
                </span>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-studio-border bg-studio-panel px-4 py-2.5 text-xs">
            <div className="flex items-center gap-2">
              <span className="text-slate-400">Preview Audio:</span>
              <button
                onClick={() => setAudioMode("original")}
                className={`rounded-lg px-2.5 py-1 ${
                  audioMode === "original" ? "bg-indigo-600 text-white" : "bg-studio-card text-slate-300"
                }`}
              >
                Original
              </button>
              <button
                onClick={() => setAudioMode("dubbed")}
                disabled={!hasDubbedAudio}
                className={`rounded-lg px-2.5 py-1 disabled:opacity-40 ${
                  audioMode === "dubbed" && hasDubbedAudio
                    ? "bg-indigo-600 text-white"
                    : "bg-studio-card text-slate-300"
                }`}
              >
                Dubbed ({activeLang.toUpperCase()})
              </button>
            </div>
            <label className="flex cursor-pointer items-center gap-2 text-slate-300">
              <input
                type="checkbox"
                checked={project.lipsync_enabled}
                onChange={(e) => handleSaveProjectSettings({ lipsync_enabled: e.target.checked })}
                className="h-3.5 w-3.5 rounded"
              />
              Enable AI Lip-Sync
            </label>
          </div>

          {/* Dual Transcript Panels */}
          <div className="rounded-2xl border border-studio-border bg-studio-panel p-4">
            <div className="mb-3 flex items-center justify-between">
              <h2 className="text-sm font-semibold text-white">
                Original & Translated Transcript ({project.segments?.length || 0} segments)
              </h2>
              <div className="flex gap-2">
                {(["srt", "vtt", "txt"] as const).map((ext) => (
                  <a
                    key={ext}
                    href={`${API_URL}/api/projects/${project.id}/subtitles/${activeLang}.${ext}`}
                    className="rounded-lg border border-studio-border bg-studio-card px-2.5 py-1 text-[11px] text-slate-300 hover:text-white"
                  >
                    .{ext.toUpperCase()}
                  </a>
                ))}
              </div>
            </div>

            <div className="max-h-[380px] space-y-2.5 overflow-y-auto pr-1">
              {(!project.segments || project.segments.length === 0) && (
                <div className="rounded-xl bg-studio-card/50 p-6 text-center text-xs text-slate-400">
                  No transcript segments yet. Click &ldquo;Run Full Pipeline&rdquo; to transcribe and translate.
                </div>
              )}
              {project.segments?.map((seg) => (
                <div
                  key={seg.id}
                  className="rounded-xl border border-studio-border bg-studio-card/70 p-3 text-xs"
                >
                  <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400">
                    <span className="rounded bg-indigo-500/15 px-2 py-0.5 font-medium text-indigo-300">
                      {seg.speaker_id}
                    </span>
                    <div className="flex items-center gap-1.5">
                      <button
                        onClick={() => {
                          if (videoRef.current) videoRef.current.currentTime = seg.start_time;
                        }}
                        className="rounded bg-slate-800 px-1.5 py-0.5 text-slate-300 hover:text-white"
                      >
                        <Play className="inline h-3 w-3" /> {seg.start_time.toFixed(1)}s -{" "}
                        {seg.end_time.toFixed(1)}s
                      </button>
                    </div>
                  </div>
                  <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                    <textarea
                      defaultValue={seg.original_text}
                      onBlur={(e) => handleSegmentChange(seg, "original_text", e.target.value)}
                      rows={2}
                      className="w-full rounded-lg border border-studio-border bg-studio-bg p-2 text-xs text-slate-200"
                      placeholder="Original dialogue"
                    />
                    <textarea
                      defaultValue={seg.translations?.[activeLang] || ""}
                      onBlur={(e) => handleSegmentChange(seg, "translated_text", e.target.value)}
                      rows={2}
                      className="w-full rounded-lg border border-studio-border bg-studio-bg p-2 text-xs text-cyan-100"
                      placeholder={`Translated (${activeLang})`}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Right Panel: Speaker Voice Mapping & Subtitle Styler */}
        <div className="space-y-4 xl:col-span-5">
          <div className="flex rounded-xl border border-studio-border bg-studio-panel p-1">
            <button
              onClick={() => setActiveRightTab("voices")}
              className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold ${
                activeRightTab === "voices" ? "bg-studio-accent text-white" : "text-slate-400"
              }`}
            >
              <Sliders className="h-3.5 w-3.5" /> Speakers & Voices
            </button>
            <button
              onClick={() => setActiveRightTab("subtitles")}
              className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg py-2 text-xs font-semibold ${
                activeRightTab === "subtitles" ? "bg-studio-accent text-white" : "text-slate-400"
              }`}
            >
              <Subtitles className="h-3.5 w-3.5" /> Subtitle Style
            </button>
          </div>

          {activeRightTab === "voices" ? (
            <div className="space-y-3 rounded-2xl border border-studio-border bg-studio-panel p-4">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">Multi-Speaker Voice Mapping</h3>
                <button
                  onClick={() =>
                    handleSaveProjectSettings({ speaker_mappings: project.speaker_mappings })
                  }
                  disabled={saving}
                  className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-500"
                >
                  <Save className="h-3.5 w-3.5" /> Save Mapping
                </button>
              </div>

              {project.speaker_mappings.length === 0 ? (
                <p className="text-xs text-slate-400">
                  Detected speakers will appear here after transcription. You can assign any standard AI voice or saved cloned voice per speaker.
                </p>
              ) : (
                project.speaker_mappings.map((m, idx) => (
                  <div
                    key={m.speaker_id}
                    className="space-y-2.5 rounded-xl border border-studio-border bg-studio-card p-3 text-xs"
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-indigo-300">
                        {m.display_name} ({m.speaker_id})
                      </span>
                      <button
                        onClick={() => previewSpeakerVoice(m)}
                        className="rounded-lg border border-studio-border px-2 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                      >
                        Preview Voice
                      </button>
                    </div>
                    <div className="grid grid-cols-2 gap-2">
                      <select
                        value={m.voice_source}
                        onChange={(e) =>
                          updateSpeakerMapping(idx, {
                            voice_source: e.target.value as "standard" | "cloned",
                            voice_id:
                              e.target.value === "cloned"
                                ? clonedVoices[0]?.id || ""
                                : standardVoices[0]?.voice_id || "alloy",
                          })
                        }
                        className="rounded-lg border border-studio-border bg-studio-bg px-2 py-1.5 text-xs text-white"
                      >
                        <option value="standard">Standard AI Voice</option>
                        <option value="cloned">Cloned Voice Library</option>
                      </select>

                      <select
                        value={m.voice_id}
                        onChange={(e) => updateSpeakerMapping(idx, { voice_id: e.target.value })}
                        className="rounded-lg border border-studio-border bg-studio-bg px-2 py-1.5 text-xs text-white"
                      >
                        {m.voice_source === "cloned" ? (
                          clonedVoices.length === 0 ? (
                            <option value="">No cloned voices saved</option>
                          ) : (
                            clonedVoices.map((cv) => (
                              <option key={cv.id} value={cv.id}>
                                {cv.name}
                              </option>
                            ))
                          )
                        ) : (
                          standardVoices.map((sv) => (
                            <option key={sv.voice_id} value={sv.voice_id}>
                              {sv.name} ({sv.gender})
                            </option>
                          ))
                        )}
                      </select>
                    </div>

                    <div className="grid grid-cols-3 gap-2 pt-1 text-[11px] text-slate-400">
                      <label>
                        Speed: {m.speed.toFixed(2)}x
                        <input
                          type="range"
                          min="0.7"
                          max="1.4"
                          step="0.05"
                          value={m.speed}
                          onChange={(e) =>
                            updateSpeakerMapping(idx, { speed: parseFloat(e.target.value) })
                          }
                          className="w-full"
                        />
                      </label>
                      <label>
                        Pitch: {m.pitch > 0 ? `+${m.pitch}` : m.pitch}st
                        <input
                          type="range"
                          min="-6"
                          max="6"
                          step="1"
                          value={m.pitch}
                          onChange={(e) =>
                            updateSpeakerMapping(idx, { pitch: parseFloat(e.target.value) })
                          }
                          className="w-full"
                        />
                      </label>
                      <label>
                        Vol: {Math.round(m.volume * 100)}%
                        <input
                          type="range"
                          min="0.3"
                          max="1.8"
                          step="0.1"
                          value={m.volume}
                          onChange={(e) =>
                            updateSpeakerMapping(idx, { volume: parseFloat(e.target.value) })
                          }
                          className="w-full"
                        />
                      </label>
                    </div>
                  </div>
                ))
              )}
            </div>
          ) : (
            <div className="space-y-3 rounded-2xl border border-studio-border bg-studio-panel p-4 text-xs">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-white">Subtitle Appearance</h3>
                <button
                  onClick={() => handleSaveProjectSettings({ subtitle_style: subStyle })}
                  className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-500"
                >
                  <Save className="h-3.5 w-3.5" /> Save Style
                </button>
              </div>
              <div className="grid grid-cols-2 gap-3">
                <label className="block text-slate-400">
                  Font Size ({subStyle.font_size}px)
                  <input
                    type="range"
                    min="14"
                    max="42"
                    value={subStyle.font_size}
                    onChange={(e) =>
                      setProject({
                        ...project,
                        subtitle_style: { ...subStyle, font_size: Number(e.target.value) },
                      })
                    }
                    className="mt-1 w-full"
                  />
                </label>
                <label className="block text-slate-400">
                  Position
                  <select
                    value={subStyle.position}
                    onChange={(e) =>
                      setProject({
                        ...project,
                        subtitle_style: {
                          ...subStyle,
                          position: e.target.value as "bottom" | "top" | "middle",
                        },
                      })
                    }
                    className="mt-1 w-full rounded-lg border border-studio-border bg-studio-card px-2 py-1.5 text-white"
                  >
                    <option value="bottom">Bottom</option>
                    <option value="middle">Middle</option>
                    <option value="top">Top</option>
                  </select>
                </label>
                <label className="block text-slate-400">
                  Text Color
                  <input
                    type="color"
                    value={subStyle.primary_color}
                    onChange={(e) =>
                      setProject({
                        ...project,
                        subtitle_style: { ...subStyle, primary_color: e.target.value },
                      })
                    }
                    className="mt-1 h-8 w-full rounded border border-studio-border bg-studio-card"
                  />
                </label>
                <label className="block text-slate-400">
                  Outline Color
                  <input
                    type="color"
                    value={subStyle.outline_color}
                    onChange={(e) =>
                      setProject({
                        ...project,
                        subtitle_style: { ...subStyle, outline_color: e.target.value },
                      })
                    }
                    className="mt-1 h-8 w-full rounded border border-studio-border bg-studio-card"
                  />
                </label>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Export Modal */}
      {exportOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4">
          <div className="w-full max-w-md space-y-4 rounded-2xl border border-studio-border bg-studio-panel p-6">
            <h2 className="text-lg font-bold text-white">Export Translated Media</h2>
            <div className="space-y-3 text-sm">
              <div>
                <label className="mb-1 block text-xs text-slate-400">Export Mode</label>
                <select
                  value={exportType}
                  onChange={(e) => setExportType(e.target.value)}
                  className="w-full rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-white"
                >
                  <option value="dub_with_subtitles">Translated Video + Burned Subtitles</option>
                  <option value="dub_without_subtitles">Translated Video (No Subtitles)</option>
                  <option value="original_with_dub">Original Audio + Translated Dub Mix</option>
                  <option value="audio_only">Dubbed Audio Only</option>
                  <option value="subtitles_only">Subtitles Only</option>
                </select>
              </div>

              {exportType !== "subtitles_only" && exportType !== "audio_only" && (
                <div>
                  <label className="mb-1 block text-xs text-slate-400">Resolution</label>
                  <select
                    value={exportResolution}
                    onChange={(e) => setExportResolution(e.target.value)}
                    className="w-full rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-white"
                  >
                    <option value="original">Original Resolution & FPS</option>
                    <option value="4k">4K (2160p)</option>
                    <option value="1080p">Full HD (1080p)</option>
                    <option value="720p">HD (720p)</option>
                    <option value="480p">SD (480p)</option>
                  </select>
                </div>
              )}

              <div>
                <label className="mb-1 block text-xs text-slate-400">Format</label>
                <select
                  value={exportFormat}
                  onChange={(e) => setExportFormat(e.target.value)}
                  className="w-full rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-white"
                >
                  {exportType === "audio_only" ? (
                    <>
                      <option value="mp3">MP3 (192kbps)</option>
                      <option value="wav">WAV (Lossless PCM)</option>
                    </>
                  ) : exportType === "subtitles_only" ? (
                    <>
                      <option value="srt">SRT</option>
                      <option value="vtt">VTT</option>
                      <option value="txt">TXT</option>
                    </>
                  ) : (
                    <>
                      <option value="mp4">MP4 (H.264 + AAC)</option>
                      <option value="mov">MOV</option>
                      <option value="mkv">MKV</option>
                      <option value="webm">WebM (VP9 + Opus)</option>
                    </>
                  )}
                </select>
              </div>
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                onClick={() => setExportOpen(false)}
                className="rounded-xl border border-studio-border px-4 py-2 text-xs text-slate-300"
              >
                Cancel
              </button>
              <button
                onClick={handleExport}
                disabled={exporting}
                className="inline-flex items-center gap-1.5 rounded-xl bg-emerald-600 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                {exporting && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Render & Download
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
