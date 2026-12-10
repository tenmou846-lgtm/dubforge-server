"use client";

import React, { useCallback, useEffect, useState } from "react";
import DashboardView from "@/components/DashboardView";
import ProjectsView from "@/components/ProjectsView";
import SettingsView from "@/components/SettingsView";
import Sidebar from "@/components/Sidebar";
import VoiceLibraryView from "@/components/VoiceLibraryView";
import WorkspaceView from "@/components/WorkspaceView";
import { api } from "@/lib/api";
import {
  ClonedVoice,
  LanguageOption,
  NavTab,
  Project,
  ProviderStatusPayload,
  VoiceFolder,
} from "@/lib/types";

export default function HomePage() {
  const [activeTab, setActiveTab] = useState<NavTab>("dashboard");
  const [activeProjectId, setActiveProjectId] = useState<string | null>(null);

  const [projects, setProjects] = useState<Project[]>([]);
  const [history, setHistory] = useState<Array<Record<string, unknown>>>([]);
  const [languages, setLanguages] = useState<LanguageOption[]>([]);
  const [providers, setProviders] = useState<ProviderStatusPayload | null>(null);
  const [clonedVoices, setClonedVoices] = useState<ClonedVoice[]>([]);
  const [voiceFolders, setVoiceFolders] = useState<VoiceFolder[]>([]);
  const [backendError, setBackendError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    try {
      setBackendError(null);
      const [projRes, histRes, langRes, provRes, voiceRes, folderRes] =
        await Promise.all([
          api.listProjects(),
          api.listHistory(),
          api.getLanguages(),
          api.getProviders(),
          api.listClonedVoices(),
          api.listVoiceFolders(),
        ]);
      setProjects(projRes.projects);
      setHistory(histRes.history);
      setLanguages(langRes.languages);
      setProviders(provRes);
      setClonedVoices(voiceRes.voices);
      setVoiceFolders(folderRes.folders);
    } catch (err: unknown) {
      setBackendError(
        err instanceof Error
          ? `Cannot connect to DubForge Backend API: ${err.message}`
          : "Cannot connect to DubForge Backend API"
      );
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const openProject = (id: string) => {
    setActiveProjectId(id);
    setActiveTab("new_translation");
  };

  const activeProjectTitle = projects.find((p) => p.id === activeProjectId)?.title;

  return (
    <div className="flex min-h-screen flex-col lg:flex-row">
      <Sidebar
        activeTab={activeTab}
        onSelectTab={setActiveTab}
        activeProjectTitle={activeProjectTitle}
      />

      <main className="flex-1 overflow-y-auto p-4 sm:p-6 lg:p-8">
        {backendError && (
          <div className="mb-5 rounded-xl border border-amber-500/40 bg-amber-500/10 p-4 text-sm text-amber-200">
            {backendError}
          </div>
        )}

        {activeTab === "dashboard" && (
          <DashboardView
            projects={projects}
            languages={languages}
            onOpenProject={openProject}
            onRefreshProjects={loadAll}
          />
        )}

        {activeTab === "new_translation" && (
          <WorkspaceView
            projectId={activeProjectId}
            languages={languages}
            providers={providers}
            clonedVoices={clonedVoices}
            onGoDashboard={() => setActiveTab("dashboard")}
          />
        )}

        {activeTab === "projects" && (
          <ProjectsView
            mode="projects"
            projects={projects}
            history={history}
            onOpenProject={openProject}
            onRefresh={loadAll}
          />
        )}

        {activeTab === "history" && (
          <ProjectsView
            mode="history"
            projects={projects}
            history={history}
            onOpenProject={openProject}
            onRefresh={loadAll}
          />
        )}

        {activeTab === "voice_library" && (
          <VoiceLibraryView
            voices={clonedVoices}
            folders={voiceFolders}
            languages={languages}
            providers={providers}
            onRefresh={loadAll}
          />
        )}

        {activeTab === "settings" && (
          <SettingsView providers={providers} languages={languages} />
        )}
      </main>
    </div>
  );
}
