"use client";

import React, { useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  FileVideo,
  Pause,
  Play,
  Sparkles,
  UploadCloud,
} from "lucide-react";
import { api, uploadFileResumable, UploadProgressInfo } from "@/lib/api";
import { LanguageOption, Project } from "@/lib/types";

interface DashboardViewProps {
  projects: Project[];
  languages: LanguageOption[];
  onOpenProject: (projectId: string) => void;
  onRefreshProjects: () => Promise<void>;
}

export default function DashboardView({
  projects,
  languages,
  onOpenProject,
  onRefreshProjects,
}: DashboardViewProps) {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const abortControllers = useRef<Record<string, AbortController>>({});
  const queuedFiles = useRef<Record<string, File>>({});

  const [dragActive, setDragActive] = useState(false);
  const [uploads, setUploads] = useState<Record<string, UploadProgressInfo>>({});
  const [sourceLang, setSourceLang] = useState("auto");
  const [targetLang, setTargetLang] = useState("en");
  const [autoStart, setAutoStart] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const startFileUpload = async (file: File) => {
    const key = `${file.name}_${file.size}_${file.lastModified}`;
    queuedFiles.current[key] = file;
    const ctrl = new AbortController();
    abortControllers.current[key] = ctrl;
    setErrorMsg(null);

    try {
      const done = await uploadFileResumable(
        file,
        "video",
        (info) => {
          setUploads((prev) => ({ ...prev, [key]: info }));
        },
        ctrl.signal
      );

      const title = file.name.replace(/\.[^/.]+$/, "");
      const proj = await api.createProject({
        title,
        upload_id: done.upload_id,
        source_language: sourceLang,
        target_languages: [targetLang],
      });

      if (autoStart) {
        try {
          await api.processProject(proj.id, "full");
        } catch {
          // User will see exact provider status inside workspace
        }
      }
      await onRefreshProjects();
      onOpenProject(proj.id);
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      const msg = err instanceof Error ? err.message : "Upload failed";
      setErrorMsg(msg);
      setUploads((prev) => ({
        ...prev,
        [key]: {
          ...(prev[key] || {
            uploadId: "",
            filename: file.name,
            bytesUploaded: 0,
            totalBytes: file.size,
            percent: 0,
          }),
          status: "error",
          error: msg,
        },
      }));
    }
  };

  const handleFiles = (fileList: FileList | null) => {
    if (!fileList) return;
    Array.from(fileList).forEach((f) => {
      void startFileUpload(f);
    });
  };

  const pauseUpload = (key: string) => {
    abortControllers.current[key]?.abort();
  };

  const resumeUpload = (key: string) => {
    const file = queuedFiles.current[key];
    if (file) void startFileUpload(file);
  };

  const activeJobs = projects.filter((p) => p.status === "processing");

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-white">Studio Dashboard</h1>
          <p className="text-sm text-slate-400">
            Upload videos of any duration for multi-speaker AI translation, dubbing, and subtitles.
          </p>
        </div>
        <button
          onClick={() => fileInputRef.current?.click()}
          className="inline-flex items-center gap-2 rounded-xl bg-studio-accent px-4 py-2.5 text-sm font-semibold text-white shadow-lg shadow-indigo-500/20 hover:bg-studio-accentHover"
        >
          <Sparkles className="h-4 w-4" />
          Quick Translation
        </button>
      </div>

      {errorMsg && (
        <div className="flex items-center gap-3 rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-red-200">
          <AlertCircle className="h-5 w-5 shrink-0 text-red-400" />
          <span>{errorMsg}</span>
        </div>
      )}

      {/* Quick Config + Drag-and-Drop Uploader */}
      <div className="rounded-2xl border border-studio-border bg-studio-panel p-5">
        <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">
              Original Spoken Language
            </label>
            <select
              value={sourceLang}
              onChange={(e) => setSourceLang(e.target.value)}
              className="w-full rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-sm text-slate-100"
            >
              <option value="auto">Auto-Detect Language</option>
              {languages.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.name} ({l.native})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-400">
              Target Translation Language
            </label>
            <select
              value={targetLang}
              onChange={(e) => setTargetLang(e.target.value)}
              className="w-full rounded-xl border border-studio-border bg-studio-card px-3 py-2 text-sm text-slate-100"
            >
              {languages.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.name} ({l.native})
                </option>
              ))}
            </select>
          </div>
          <div className="flex items-end pb-1">
            <label className="flex cursor-pointer items-center gap-2.5 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={autoStart}
                onChange={(e) => setAutoStart(e.target.checked)}
                className="h-4 w-4 rounded border-studio-border bg-studio-card text-indigo-500"
              />
              Start AI translation automatically after upload
            </label>
          </div>
        </div>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            handleFiles(e.dataTransfer.files);
          }}
          onClick={() => fileInputRef.current?.click()}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-2xl border-2 border-dashed px-6 py-12 text-center transition ${
            dragActive
              ? "border-indigo-400 bg-indigo-500/10"
              : "border-studio-border bg-studio-card/40 hover:border-indigo-500/60 hover:bg-studio-card/70"
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            multiple
            accept="video/*,.mp4,.mov,.mkv,.avi,.webm"
            className="hidden"
            onChange={(e) => handleFiles(e.target.files)}
          />
          <div className="mb-3 flex h-14 w-14 items-center justify-center rounded-2xl bg-indigo-500/15 text-indigo-400">
            <UploadCloud className="h-7 w-7" />
          </div>
          <p className="text-base font-semibold text-white">
            Drag & drop videos here, or click to browse
          </p>
          <p className="mt-1 text-xs text-slate-400">
            Supports MP4, MOV, MKV, AVI, WebM • Multi-file • Resumable chunked uploads • No arbitrary duration limit
          </p>
        </div>

        {/* Active Resumable Uploads */}
        {Object.keys(uploads).length > 0 && (
          <div className="mt-4 space-y-2.5">
            {Object.entries(uploads).map(([key, up]) => (
              <div
                key={key}
                className="flex flex-col gap-2 rounded-xl border border-studio-border bg-studio-card p-3 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between text-xs">
                    <span className="truncate font-medium text-slate-200">{up.filename}</span>
                    <span className="ml-2 text-slate-400">{up.percent}%</span>
                  </div>
                  <div className="mt-1.5 h-2 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full transition-all ${
                        up.status === "error"
                          ? "bg-red-500"
                          : up.status === "completed"
                          ? "bg-emerald-500"
                          : "bg-indigo-500"
                      }`}
                      style={{ width: `${up.percent}%` }}
                    />
                  </div>
                  {up.error && <div className="mt-1 text-xs text-red-400">{up.error}</div>}
                </div>
                <div className="flex items-center gap-2">
                  {up.status === "uploading" && (
                    <button
                      onClick={() => pauseUpload(key)}
                      className="inline-flex items-center gap-1 rounded-lg border border-studio-border px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
                    >
                      <Pause className="h-3.5 w-3.5" /> Pause
                    </button>
                  )}
                  {(up.status === "paused" || up.status === "error") && (
                    <button
                      onClick={() => resumeUpload(key)}
                      className="inline-flex items-center gap-1 rounded-lg bg-indigo-600 px-2.5 py-1 text-xs text-white hover:bg-indigo-500"
                    >
                      <Play className="h-3.5 w-3.5" /> Resume
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Processing Status */}
      {activeJobs.length > 0 && (
        <div className="rounded-2xl border border-indigo-500/30 bg-indigo-500/5 p-5">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-indigo-300">
            <Clock className="h-4 w-4 animate-spin" />
            Background Processing ({activeJobs.length})
          </h2>
          <div className="space-y-3">
            {activeJobs.map((p) => (
              <div
                key={p.id}
                onClick={() => onOpenProject(p.id)}
                className="cursor-pointer rounded-xl border border-studio-border bg-studio-card p-3 hover:border-indigo-500/50"
              >
                <div className="flex items-center justify-between text-sm">
                  <span className="font-medium text-white">{p.title}</span>
                  <span className="text-xs text-indigo-300">
                    {p.current_stage} • {p.progress}%
                  </span>
                </div>
                <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-slate-800">
                  <div
                    className="h-full bg-indigo-500 transition-all"
                    style={{ width: `${p.progress}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Recent Projects */}
      <div className="rounded-2xl border border-studio-border bg-studio-panel p-5">
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">Recent Projects</h2>
          <span className="text-xs text-slate-400">{projects.length} total</span>
        </div>
        {projects.length === 0 ? (
          <div className="rounded-xl border border-studio-border/60 bg-studio-card/40 p-8 text-center text-sm text-slate-400">
            No projects yet. Upload a video above to start translating and dubbing.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            {projects.slice(0, 6).map((p) => (
              <div
                key={p.id}
                onClick={() => onOpenProject(p.id)}
                className="group cursor-pointer rounded-xl border border-studio-border bg-studio-card p-4 transition hover:border-indigo-500/60"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileVideo className="h-5 w-5 shrink-0 text-indigo-400" />
                    <div className="truncate font-semibold text-white group-hover:text-indigo-300">
                      {p.title}
                    </div>
                  </div>
                  <span
                    className={`shrink-0 rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      p.status === "completed"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : p.status === "failed"
                        ? "bg-red-500/15 text-red-300"
                        : p.status === "processing"
                        ? "bg-indigo-500/15 text-indigo-300"
                        : "bg-slate-700/60 text-slate-300"
                    }`}
                  >
                    {p.status}
                  </span>
                </div>
                <div className="mt-3 flex items-center justify-between text-xs text-slate-400">
                  <span>
                    {p.detected_language || p.source_language} → {p.target_languages.join(", ")}
                  </span>
                  <span>
                    {p.duration_seconds > 0 ? `${Math.round(p.duration_seconds)}s` : "—"}
                  </span>
                </div>
                {p.status === "completed" && (
                  <div className="mt-2 flex items-center gap-1 text-[11px] text-emerald-400">
                    <CheckCircle2 className="h-3.5 w-3.5" /> Ready to preview & export
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
