"use client";

import React, { useState } from "react";
import { FolderOpen, Search, Trash2 } from "lucide-react";
import { api } from "@/lib/api";
import { Project } from "@/lib/types";

interface ProjectsViewProps {
  mode: "projects" | "history";
  projects: Project[];
  history: Array<Record<string, unknown>>;
  onOpenProject: (id: string) => void;
  onRefresh: () => Promise<void>;
}

export default function ProjectsView({
  mode,
  projects,
  history,
  onOpenProject,
  onRefresh,
}: ProjectsViewProps) {
  const [query, setQuery] = useState("");

  const handleDelete = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm("Delete this project and its stored media?")) return;
    await api.deleteProject(id);
    await onRefresh();
  };

  if (mode === "history") {
    return (
      <div className="space-y-4">
        <h1 className="text-2xl font-bold text-white">Translation History</h1>
        <div className="overflow-x-auto rounded-2xl border border-studio-border bg-studio-panel">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-studio-border text-xs uppercase text-slate-400">
              <tr>
                <th className="px-4 py-3">Project</th>
                <th className="px-4 py-3">Job Type</th>
                <th className="px-4 py-3">Languages</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Created</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-studio-border/60">
              {history.length === 0 ? (
                <tr>
                  <td colSpan={5} className="px-4 py-8 text-center text-slate-400">
                    No translation jobs recorded yet.
                  </td>
                </tr>
              ) : (
                history.map((h) => (
                  <tr
                    key={String(h.id)}
                    onClick={() => onOpenProject(String(h.project_id))}
                    className="cursor-pointer hover:bg-studio-card/60"
                  >
                    <td className="px-4 py-3 font-medium text-white">
                      {String(h.project_title)}
                    </td>
                    <td className="px-4 py-3 text-slate-300">{String(h.job_type)}</td>
                    <td className="px-4 py-3 text-slate-400">
                      {String(h.source_language)} →{" "}
                      {Array.isArray(h.target_languages) ? h.target_languages.join(", ") : ""}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2 py-0.5 text-xs ${
                          h.status === "completed"
                            ? "bg-emerald-500/15 text-emerald-300"
                            : h.status === "failed"
                            ? "bg-red-500/15 text-red-300"
                            : "bg-indigo-500/15 text-indigo-300"
                        }`}
                      >
                        {String(h.status)}
                      </span>
                      {Boolean(h.error_message) && (
                        <div className="mt-1 max-w-xs truncate text-xs text-red-400">
                          {String(h.error_message)}
                        </div>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs text-slate-400">
                      {new Date(String(h.created_at)).toLocaleString()}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    );
  }

  const filtered = projects.filter((p) =>
    p.title.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div className="space-y-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <h1 className="text-2xl font-bold text-white">My Projects</h1>
        <div className="relative w-full sm:w-72">
          <Search className="absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search projects..."
            className="w-full rounded-xl border border-studio-border bg-studio-panel py-2 pl-9 pr-3 text-sm text-white"
          />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
        {filtered.map((p) => (
          <div
            key={p.id}
            onClick={() => onOpenProject(p.id)}
            className="cursor-pointer rounded-2xl border border-studio-border bg-studio-panel p-4 transition hover:border-indigo-500/60"
          >
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <div className="truncate font-semibold text-white">{p.title}</div>
                <div className="mt-0.5 truncate text-xs text-slate-400">
                  {p.original_filename || "No media"}
                </div>
              </div>
              <button
                onClick={(e) => handleDelete(p.id, e)}
                className="rounded-lg p-1.5 text-slate-400 hover:bg-red-500/15 hover:text-red-400"
                title="Delete project"
              >
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
            <div className="mt-4 flex items-center justify-between text-xs text-slate-400">
              <span>
                {p.width}×{p.height} • {Math.round(p.duration_seconds)}s
              </span>
              <span className="inline-flex items-center gap-1 text-indigo-300">
                <FolderOpen className="h-3.5 w-3.5" /> Open Workspace
              </span>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
