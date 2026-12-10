"use client";

import React from "react";
import { CheckCircle2, KeyRound, XCircle } from "lucide-react";
import { LanguageOption, ProviderStatusPayload } from "@/lib/types";

interface SettingsViewProps {
  providers: ProviderStatusPayload | null;
  languages: LanguageOption[];
}

export default function SettingsView({ providers, languages }: SettingsViewProps) {
  const sections: Array<{
    title: string;
    items: Array<{ id: string; label: string; configured: boolean }>;
  }> = providers
    ? [
        { title: "Speech-to-Text (STT & Diarization)", items: providers.stt },
        { title: "Translation Engines", items: providers.translation },
        { title: "Standard AI Voice Dubbing (TTS)", items: providers.tts },
        { title: "AI Voice Cloning Providers", items: providers.voice_cloning },
        { title: "Lip Synchronization (Optional)", items: providers.lipsync },
      ]
    : [];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-white">Platform Settings & AI Providers</h1>
        <p className="text-sm text-slate-400">
          All API keys are stored securely on the backend server (.env) and are never exposed to the browser.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {sections.map((sec) => (
          <div
            key={sec.title}
            className="rounded-2xl border border-studio-border bg-studio-panel p-5"
          >
            <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
              <KeyRound className="h-4 w-4 text-indigo-400" /> {sec.title}
            </h2>
            <div className="space-y-2">
              {sec.items.map((item) => (
                <div
                  key={item.id}
                  className="flex items-center justify-between rounded-xl border border-studio-border bg-studio-card px-3.5 py-2.5 text-xs"
                >
                  <span className="font-medium text-slate-200">{item.label}</span>
                  {item.configured ? (
                    <span className="inline-flex items-center gap-1 text-emerald-400">
                      <CheckCircle2 className="h-3.5 w-3.5" /> Configured
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 text-slate-400">
                      <XCircle className="h-3.5 w-3.5 text-amber-400" /> Server Key Missing
                    </span>
                  )}
                </div>
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="rounded-2xl border border-studio-border bg-studio-panel p-5">
        <h2 className="mb-3 text-sm font-semibold text-white">
          Supported Languages ({languages.length})
        </h2>
        <div className="flex flex-wrap gap-2">
          {languages.map((l) => (
            <span
              key={l.code}
              className="rounded-lg border border-studio-border bg-studio-card px-2.5 py-1 text-xs text-slate-300"
            >
              {l.name} ({l.native})
            </span>
          ))}
        </div>
      </div>
    </div>
  );
}
