"use client";

import React, { useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Download,
  FolderPlus,
  Loader2,
  Mic2,
  Play,
  ShieldCheck,
  Trash2,
  Volume2,
} from "lucide-react";
import { api, API_URL } from "@/lib/api";
import {
  ClonedVoice,
  LanguageOption,
  ProviderStatusPayload,
  VoiceFolder,
  VoiceQualityReport,
} from "@/lib/types";

interface VoiceLibraryViewProps {
  voices: ClonedVoice[];
  folders: VoiceFolder[];
  languages: LanguageOption[];
  providers: ProviderStatusPayload | null;
  onRefresh: () => Promise<void>;
}

export default function VoiceLibraryView({
  voices,
  folders,
  languages,
  providers,
  onRefresh,
}: VoiceLibraryViewProps) {
  const [selectedFolder, setSelectedFolder] = useState<string>("");
  const [newFolderName, setNewFolderName] = useState("");

  // Clone form state
  const [sampleFile, setSampleFile] = useState<File | null>(null);
  const [qualityReport, setQualityReport] = useState<VoiceQualityReport | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [cloning, setCloning] = useState(false);
  const [voiceName, setVoiceName] = useState("");
  const [voiceDesc, setVoiceDesc] = useState("");
  const [voiceTags, setVoiceTags] = useState("zh,en");
  const [cloneProvider, setCloneProvider] = useState(
    providers?.defaults.voice_cloning || "elevenlabs_clone"
  );
  const [consent, setConsent] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Voice Generation Studio state
  const [genVoiceId, setGenVoiceId] = useState("");
  const [genText, setGenText] = useState(
    "Welcome to our global presentation. This speech is generated with a saved voice model."
  );
  const [genLang, setGenLang] = useState("en");
  const [genSpeed, setGenSpeed] = useState(1.0);
  const [genPitch, setGenPitch] = useState(0);
  const [genStability, setGenStability] = useState(0.55);
  const [genExpressiveness, setGenExpressiveness] = useState(0.65);
  const [genEmotion, setGenEmotion] = useState("neutral");
  const [genVolume, setGenVolume] = useState(1.0);
  const [genFormat, setGenFormat] = useState<"mp3" | "wav" | "aac">("mp3");
  const [generating, setGenerating] = useState(false);
  const [generatedAudioUrl, setGeneratedAudioUrl] = useState<string | null>(null);

  const handleSampleSelect = async (file: File | null) => {
    setSampleFile(file);
    setQualityReport(null);
    setErrorMsg(null);
    if (!file) return;
    setAnalyzing(true);
    try {
      const report = await api.analyzeVoiceSample(file);
      setQualityReport(report);
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Audio analysis failed");
    } finally {
      setAnalyzing(false);
    }
  };

  const handleCloneSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!sampleFile || !voiceName.trim()) return;
    setErrorMsg(null);
    setCloning(true);
    try {
      const fd = new FormData();
      fd.append("name", voiceName.trim());
      fd.append("description", voiceDesc.trim());
      fd.append(
        "language_tags",
        JSON.stringify(
          voiceTags
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean)
        )
      );
      if (selectedFolder) fd.append("folder_id", selectedFolder);
      fd.append("provider", cloneProvider);
      fd.append("consent_attested", String(consent));
      fd.append("file", sampleFile);

      const created = await api.cloneVoice(fd);
      setVoiceName("");
      setVoiceDesc("");
      setSampleFile(null);
      setQualityReport(null);
      setConsent(false);
      setGenVoiceId(created.id);
      await onRefresh();
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Voice cloning failed");
    } finally {
      setCloning(false);
    }
  };

  const handleGenerateSpeech = async () => {
    const vid = genVoiceId || voices[0]?.id;
    if (!vid) {
      setErrorMsg("Select or clone a voice first.");
      return;
    }
    setGenerating(true);
    setErrorMsg(null);
    try {
      const blob = await api.generateClonedSpeech(vid, {
        text: genText,
        language: genLang,
        speed: genSpeed,
        pitch: genPitch,
        stability: genStability,
        expressiveness: genExpressiveness,
        emotion: genEmotion,
        volume: genVolume,
        output_format: genFormat,
      });
      if (generatedAudioUrl) URL.revokeObjectURL(generatedAudioUrl);
      setGeneratedAudioUrl(URL.createObjectURL(blob));
    } catch (err: unknown) {
      setErrorMsg(err instanceof Error ? err.message : "Speech generation failed");
    } finally {
      setGenerating(false);
    }
  };

  const visibleVoices = selectedFolder
    ? voices.filter((v) => v.folder_id === selectedFolder)
    : voices;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">AI Voice Cloning Studio & Library</h1>
        <p className="text-sm text-slate-400">
          Analyze voice recordings, clone voices with interchangeable providers, organize folders, and synthesize multilingual speech.
        </p>
      </div>

      {errorMsg && (
        <div className="flex items-center gap-3 rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
          <AlertCircle className="h-5 w-5 shrink-0 text-red-400" />
          <span>{errorMsg}</span>
        </div>
      )}

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Clone New Voice */}
        <form
          onSubmit={handleCloneSubmit}
          className="space-y-4 rounded-2xl border border-studio-border bg-studio-panel p-5 xl:col-span-5"
        >
          <h2 className="flex items-center gap-2 text-base font-semibold text-white">
            <Mic2 className="h-4 w-4 text-indigo-400" /> Clone a Voice
          </h2>

          <div>
            <label className="mb-1 block text-xs text-slate-400">Voice Name</label>
            <input
              required
              value={voiceName}
              onChange={(e) => setVoiceName(e.target.value)}
              placeholder="e.g., Founder Studio Voice"
              className="w-full rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-sm text-white"
            />
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="mb-1 block text-xs text-slate-400">Cloning Provider</label>
              <select
                value={cloneProvider}
                onChange={(e) => setCloneProvider(e.target.value)}
                className="w-full rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-xs text-white"
              >
                {providers?.voice_cloning.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label} {p.configured ? "✓" : "(Key Needed)"}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-xs text-slate-400">Language Tags</label>
              <input
                value={voiceTags}
                onChange={(e) => setVoiceTags(e.target.value)}
                placeholder="zh, en, ja"
                className="w-full rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-xs text-white"
              />
            </div>
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-400">Description</label>
            <input
              value={voiceDesc}
              onChange={(e) => setVoiceDesc(e.target.value)}
              placeholder="Warm baritone narration style"
              className="w-full rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-sm text-white"
            />
          </div>

          <div>
            <label className="mb-1 block text-xs text-slate-400">
              Voice Recording (MP3, WAV, M4A, AAC, FLAC — any duration)
            </label>
            <input
              type="file"
              accept="audio/*,.mp3,.wav,.m4a,.aac,.flac,.ogg"
              onChange={(e) => handleSampleSelect(e.target.files?.[0] || null)}
              className="w-full rounded-xl border border-studio-border bg-studio-card p-2 text-xs text-slate-300"
            />
          </div>

          {analyzing && (
            <div className="flex items-center gap-2 text-xs text-indigo-300">
              <Loader2 className="h-3.5 w-3.5 animate-spin" /> Analyzing voice recording quality...
            </div>
          )}

          {qualityReport && (
            <div className="rounded-xl border border-studio-border bg-studio-card p-3 text-xs">
              <div className="flex items-center justify-between font-semibold text-white">
                <span>Quality Score: {qualityReport.quality_score}/100</span>
                <span className="text-emerald-400">{qualityReport.verdict}</span>
              </div>
              <div className="mt-1.5 grid grid-cols-3 gap-2 text-[11px] text-slate-400">
                <span>Duration: {qualityReport.duration_seconds}s</span>
                <span>SNR: {qualityReport.estimated_snr_db} dB</span>
                <span>RMS: {qualityReport.rms_dbfs} dBFS</span>
              </div>
              {qualityReport.warnings.length > 0 && (
                <ul className="mt-2 list-disc pl-4 text-[11px] text-amber-300">
                  {qualityReport.warnings.map((w, i) => (
                    <li key={i}>{w}</li>
                  ))}
                </ul>
              )}
            </div>
          )}

          <label className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-studio-border bg-studio-card/50 p-3 text-xs text-slate-300">
            <input
              type="checkbox"
              checked={consent}
              onChange={(e) => setConsent(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded"
            />
            <span>
              <ShieldCheck className="mr-1 inline h-3.5 w-3.5 text-emerald-400" />
              I confirm I own this voice or have explicit permission from the speaker to clone it, and will not use it for unauthorized impersonation.
            </span>
          </label>

          <button
            type="submit"
            disabled={cloning || !sampleFile}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-studio-accent py-2.5 text-sm font-semibold text-white hover:bg-studio-accentHover disabled:opacity-50"
          >
            {cloning && <Loader2 className="h-4 w-4 animate-spin" />}
            Create Cloned Voice Model
          </button>
        </form>

        {/* Personal Voice Library + Generation Studio */}
        <div className="space-y-6 xl:col-span-7">
          {/* Folders & Saved Voices */}
          <div className="rounded-2xl border border-studio-border bg-studio-panel p-5">
            <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-base font-semibold text-white">
                Saved Voice Library ({visibleVoices.length})
              </h2>
              <div className="flex items-center gap-2">
                <input
                  value={newFolderName}
                  onChange={(e) => setNewFolderName(e.target.value)}
                  placeholder="New folder..."
                  className="rounded-lg border border-studio-border bg-studio-card px-2.5 py-1 text-xs text-white"
                />
                <button
                  type="button"
                  onClick={async () => {
                    if (!newFolderName.trim()) return;
                    await api.createVoiceFolder(newFolderName.trim());
                    setNewFolderName("");
                    await onRefresh();
                  }}
                  className="inline-flex items-center gap-1 rounded-lg bg-studio-card px-2.5 py-1 text-xs text-slate-200 hover:bg-slate-800"
                >
                  <FolderPlus className="h-3.5 w-3.5" /> Add
                </button>
              </div>
            </div>

            <div className="mb-3 flex flex-wrap gap-1.5">
              <button
                onClick={() => setSelectedFolder("")}
                className={`rounded-lg px-2.5 py-1 text-xs ${
                  selectedFolder === "" ? "bg-indigo-600 text-white" : "bg-studio-card text-slate-400"
                }`}
              >
                All Voices
              </button>
              {folders.map((f) => (
                <button
                  key={f.id}
                  onClick={() => setSelectedFolder(f.id)}
                  className={`rounded-lg px-2.5 py-1 text-xs ${
                    selectedFolder === f.id
                      ? "bg-indigo-600 text-white"
                      : "bg-studio-card text-slate-400"
                  }`}
                >
                  {f.name}
                </button>
              ))}
            </div>

            {visibleVoices.length === 0 ? (
              <div className="rounded-xl bg-studio-card/40 p-6 text-center text-xs text-slate-400">
                No saved cloned voices yet.
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {visibleVoices.map((v) => (
                  <div
                    key={v.id}
                    className="rounded-xl border border-studio-border bg-studio-card p-3.5 text-xs"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold text-white">{v.name}</div>
                        <div className="text-[11px] text-slate-400">
                          {v.provider} • Score {v.quality_score}/100
                        </div>
                      </div>
                      <div className="flex items-center gap-1">
                        <button
                          onClick={() => {
                            const audio = new Audio(`${API_URL}/api/voices/cloned/${v.id}/sample`);
                            void audio.play();
                          }}
                          className="rounded p-1 text-slate-300 hover:bg-slate-800"
                          title="Play original sample"
                        >
                          <Play className="h-3.5 w-3.5" />
                        </button>
                        <a
                          href={`${API_URL}/api/voices/cloned/${v.id}/backup`}
                          className="rounded p-1 text-slate-300 hover:bg-slate-800"
                          title="Download backup metadata"
                        >
                          <Download className="h-3.5 w-3.5" />
                        </a>
                        <button
                          onClick={async () => {
                            await api.deleteClonedVoice(v.id);
                            await onRefresh();
                          }}
                          className="rounded p-1 text-slate-400 hover:text-red-400"
                          title="Delete voice"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>
                    {v.language_tags.length > 0 && (
                      <div className="mt-2 flex flex-wrap gap-1">
                        {v.language_tags.map((t) => (
                          <span
                            key={t}
                            className="rounded bg-indigo-500/15 px-1.5 py-0.5 text-[10px] text-indigo-300"
                          >
                            {t}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Voice Generation Studio */}
          <div className="space-y-3 rounded-2xl border border-studio-border bg-studio-panel p-5">
            <h2 className="flex items-center gap-2 text-base font-semibold text-white">
              <Volume2 className="h-4 w-4 text-cyan-400" /> Voice Generation Studio
            </h2>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <select
                value={genVoiceId || voices[0]?.id || ""}
                onChange={(e) => setGenVoiceId(e.target.value)}
                className="rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-xs text-white"
              >
                {voices.length === 0 ? (
                  <option value="">No cloned voices</option>
                ) : (
                  voices.map((v) => (
                    <option key={v.id} value={v.id}>
                      {v.name}
                    </option>
                  ))
                )}
              </select>
              <select
                value={genLang}
                onChange={(e) => setGenLang(e.target.value)}
                className="rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-xs text-white"
              >
                {languages.map((l) => (
                  <option key={l.code} value={l.code}>
                    {l.name}
                  </option>
                ))}
              </select>
              <select
                value={genEmotion}
                onChange={(e) => setGenEmotion(e.target.value)}
                className="rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-xs text-white"
              >
                <option value="neutral">Emotion: Neutral</option>
                <option value="warm">Emotion: Warm</option>
                <option value="excited">Emotion: Energetic</option>
                <option value="serious">Emotion: Serious</option>
              </select>
            </div>

            <textarea
              rows={3}
              value={genText}
              onChange={(e) => setGenText(e.target.value)}
              className="w-full rounded-xl border border-studio-border bg-studio-card p-3 text-sm text-white"
              placeholder="Enter text to synthesize with your cloned voice..."
            />

            <div className="grid grid-cols-2 gap-3 text-xs text-slate-400 sm:grid-cols-5">
              <label>
                Speed ({genSpeed}x)
                <input
                  type="range"
                  min="0.7"
                  max="1.3"
                  step="0.05"
                  value={genSpeed}
                  onChange={(e) => setGenSpeed(parseFloat(e.target.value))}
                  className="w-full"
                />
              </label>
              <label>
                Pitch ({genPitch}st)
                <input
                  type="range"
                  min="-6"
                  max="6"
                  step="1"
                  value={genPitch}
                  onChange={(e) => setGenPitch(parseFloat(e.target.value))}
                  className="w-full"
                />
              </label>
              <label>
                Stability ({genStability})
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={genStability}
                  onChange={(e) => setGenStability(parseFloat(e.target.value))}
                  className="w-full"
                />
              </label>
              <label>
                Expressive ({genExpressiveness})
                <input
                  type="range"
                  min="0"
                  max="1"
                  step="0.05"
                  value={genExpressiveness}
                  onChange={(e) => setGenExpressiveness(parseFloat(e.target.value))}
                  className="w-full"
                />
              </label>
              <label>
                Format
                <select
                  value={genFormat}
                  onChange={(e) => setGenFormat(e.target.value as "mp3" | "wav" | "aac")}
                  className="mt-1 w-full rounded-lg border border-studio-border bg-studio-card px-2 py-1 text-white"
                >
                  <option value="mp3">MP3</option>
                  <option value="wav">WAV</option>
                  <option value="aac">AAC</option>
                </select>
              </label>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={handleGenerateSpeech}
                disabled={generating || voices.length === 0}
                className="inline-flex items-center gap-2 rounded-xl bg-cyan-600 px-4 py-2 text-xs font-semibold text-white hover:bg-cyan-500 disabled:opacity-50"
              >
                {generating && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Generate Cloned Speech
              </button>
              {generatedAudioUrl && (
                <div className="flex items-center gap-2">
                  <audio controls src={generatedAudioUrl} className="h-8" />
                  <a
                    href={generatedAudioUrl}
                    download={`cloned_speech.${genFormat}`}
                    className="inline-flex items-center gap-1 rounded-lg border border-studio-border px-2.5 py-1.5 text-xs text-slate-200"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" /> Download
                  </a>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
