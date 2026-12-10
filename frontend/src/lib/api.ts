import {
  ClonedVoice,
  LanguageOption,
  Project,
  ProviderStatusPayload,
  TranscriptSegment,
  VoiceFolder,
  VoiceQualityReport,
} from "./types";

export const API_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
export const WS_URL =
  process.env.NEXT_PUBLIC_WS_URL || API_URL.replace(/^http/, "ws");

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, init);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      detail = body.detail || detail;
    } catch {
      detail = (await res.text()) || detail;
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export interface UploadProgressInfo {
  uploadId: string;
  filename: string;
  bytesUploaded: number;
  totalBytes: number;
  percent: number;
  status: "uploading" | "paused" | "completed" | "error";
  error?: string;
}

/**
 * Resumable chunked multipart uploader.
 * Persists upload_id per file fingerprint in localStorage so interrupted uploads resume from missing chunks.
 */
export async function uploadFileResumable(
  file: File,
  purpose: "video" | "voice_sample",
  onProgress: (info: UploadProgressInfo) => void,
  signal?: AbortSignal
): Promise<{ upload_id: string; storage_key: string; filename: string; size_bytes: number }> {
  const fingerprint = `dubforge_up_${purpose}_${file.name}_${file.size}_${file.lastModified}`;
  let uploadId = localStorage.getItem(fingerprint);
  let chunkSize = 5 * 1024 * 1024;
  let totalChunks = Math.max(1, Math.ceil(file.size / chunkSize));
  let received = new Set<number>();

  if (uploadId) {
    try {
      const status = await apiFetch<{
        upload_id: string;
        chunk_size: number;
        total_chunks: number;
        received_chunks: number[];
        status: string;
        storage_key: string;
      }>(`/api/uploads/${uploadId}/status`);
      if (status.status === "completed") {
        localStorage.removeItem(fingerprint);
        return {
          upload_id: uploadId,
          storage_key: status.storage_key,
          filename: file.name,
          size_bytes: file.size,
        };
      }
      chunkSize = status.chunk_size;
      totalChunks = status.total_chunks;
      received = new Set(status.received_chunks);
    } catch {
      uploadId = null;
      localStorage.removeItem(fingerprint);
    }
  }

  if (!uploadId) {
    const init = await apiFetch<{
      upload_id: string;
      chunk_size: number;
      total_chunks: number;
    }>("/api/uploads/init", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        filename: file.name,
        total_size: file.size,
        purpose,
        content_type: file.type || "application/octet-stream",
      }),
    });
    uploadId = init.upload_id;
    chunkSize = init.chunk_size;
    totalChunks = init.total_chunks;
    localStorage.setItem(fingerprint, uploadId);
  }

  for (let part = 1; part <= totalChunks; part++) {
    if (signal?.aborted) {
      onProgress({
        uploadId,
        filename: file.name,
        bytesUploaded: received.size * chunkSize,
        totalBytes: file.size,
        percent: Math.min(99, Math.round((received.size / totalChunks) * 100)),
        status: "paused",
      });
      throw new DOMException("Upload paused", "AbortError");
    }
    if (received.has(part)) continue;

    const start = (part - 1) * chunkSize;
    const end = Math.min(file.size, start + chunkSize);
    const blob = file.slice(start, end);

    let attempts = 0;
    while (true) {
      try {
        const res = await fetch(`${API_URL}/api/uploads/${uploadId}/chunk/${part}`, {
          method: "PUT",
          body: blob,
          signal,
        });
        if (!res.ok) throw new Error(`Chunk ${part} failed (${res.status})`);
        break;
      } catch (err) {
        if (signal?.aborted) throw err;
        attempts += 1;
        if (attempts >= 3) throw err;
        await new Promise((r) => setTimeout(r, 1000 * attempts));
      }
    }

    received.add(part);
    const bytesUploaded = Math.min(file.size, received.size * chunkSize);
    onProgress({
      uploadId,
      filename: file.name,
      bytesUploaded,
      totalBytes: file.size,
      percent: Math.min(99, Math.round((received.size / totalChunks) * 100)),
      status: "uploading",
    });
  }

  const completed = await apiFetch<{
    upload_id: string;
    storage_key: string;
    filename: string;
    size_bytes: number;
  }>(`/api/uploads/${uploadId}/complete`, { method: "POST" });

  localStorage.removeItem(fingerprint);
  onProgress({
    uploadId,
    filename: file.name,
    bytesUploaded: file.size,
    totalBytes: file.size,
    percent: 100,
    status: "completed",
  });
  return completed;
}

export const api = {
  listProjects: () => apiFetch<{ projects: Project[] }>("/api/projects"),
  getProject: (id: string) => apiFetch<Project>(`/api/projects/${id}`),
  createProject: (payload: Record<string, unknown>) =>
    apiFetch<Project>("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  updateProject: (id: string, payload: Record<string, unknown>) =>
    apiFetch<Project>(`/api/projects/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteProject: (id: string) =>
    apiFetch<{ deleted: boolean }>(`/api/projects/${id}`, { method: "DELETE" }),
  processProject: (id: string, mode: string, target_language?: string) =>
    apiFetch<{ queued: boolean }>(`/api/projects/${id}/process`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode, target_language }),
    }),
  updateSegment: (projectId: string, segId: string, payload: Partial<TranscriptSegment>) =>
    apiFetch<TranscriptSegment>(`/api/projects/${projectId}/segments/${segId}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  exportProject: (projectId: string, payload: Record<string, unknown>) =>
    apiFetch<{ id: string; format: string; file_size: number }>(
      `/api/projects/${projectId}/export`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }
    ),
  listHistory: () =>
    apiFetch<{ history: Array<Record<string, unknown>> }>("/api/projects/history/all"),

  // Voices
  listStandardVoices: (provider?: string) =>
    apiFetch<{ provider: string; voices: Array<{ voice_id: string; name: string; gender: string; style: string }> }>(
      `/api/voices/standard${provider ? `?provider=${provider}` : ""}`
    ),
  previewStandardVoice: async (payload: Record<string, unknown>): Promise<Blob> => {
    const res = await fetch(`${API_URL}/api/voices/standard/preview`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Preview failed" }));
      throw new Error(err.detail || "Preview failed");
    }
    return res.blob();
  },
  listVoiceFolders: () => apiFetch<{ folders: VoiceFolder[] }>("/api/voices/folders"),
  createVoiceFolder: (name: string) =>
    apiFetch<VoiceFolder>("/api/voices/folders", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name }),
    }),
  deleteVoiceFolder: (id: string) =>
    apiFetch<{ deleted: boolean }>(`/api/voices/folders/${id}`, { method: "DELETE" }),
  analyzeVoiceSample: async (file: File): Promise<VoiceQualityReport> => {
    const fd = new FormData();
    fd.append("file", file);
    return apiFetch<VoiceQualityReport>("/api/voices/analyze", { method: "POST", body: fd });
  },
  cloneVoice: async (formData: FormData): Promise<ClonedVoice> =>
    apiFetch<ClonedVoice>("/api/voices/clone", { method: "POST", body: formData }),
  listClonedVoices: (folderId?: string) =>
    apiFetch<{ voices: ClonedVoice[] }>(
      `/api/voices/cloned${folderId ? `?folder_id=${folderId}` : ""}`
    ),
  updateClonedVoice: (id: string, payload: Record<string, unknown>) =>
    apiFetch<ClonedVoice>(`/api/voices/cloned/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }),
  deleteClonedVoice: (id: string) =>
    apiFetch<{ deleted: boolean }>(`/api/voices/cloned/${id}`, { method: "DELETE" }),
  generateClonedSpeech: async (voiceId: string, payload: Record<string, unknown>): Promise<Blob> => {
    const res = await fetch(`${API_URL}/api/voices/cloned/${voiceId}/generate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: "Voice generation failed" }));
      throw new Error(err.detail || "Voice generation failed");
    }
    return res.blob();
  },

  // Settings
  getProviders: () => apiFetch<ProviderStatusPayload>("/api/settings/providers"),
  getLanguages: () => apiFetch<{ languages: LanguageOption[] }>("/api/settings/languages"),
};
