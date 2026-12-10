"use client";

import React, { useState } from "react";
import {
  FolderKanban,
  History,
  LayoutDashboard,
  Menu,
  Mic2,
  PlusCircle,
  Settings,
  Sparkles,
  X,
} from "lucide-react";
import { NavTab } from "@/lib/types";

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  activeProjectTitle?: string;
}

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: "dashboard", label: "Dashboard", icon: LayoutDashboard },
  { id: "new_translation", label: "New Translation", icon: PlusCircle },
  { id: "projects", label: "My Projects", icon: FolderKanban },
  { id: "voice_library", label: "Voice Library", icon: Mic2 },
  { id: "history", label: "Translation History", icon: History },
  { id: "settings", label: "Settings", icon: Settings },
];

export default function Sidebar({ activeTab, onSelectTab, activeProjectTitle }: SidebarProps) {
  const [mobileOpen, setMobileOpen] = useState(false);

  const renderLinks = () => (
    <nav className="flex-1 space-y-1 px-3 py-4">
      {NAV_ITEMS.map((item) => {
        const Icon = item.icon;
        const active = activeTab === item.id;
        return (
          <button
            key={item.id}
            onClick={() => {
              onSelectTab(item.id);
              setMobileOpen(false);
            }}
            className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-sm font-medium transition ${
              active
                ? "bg-studio-accent text-white shadow-lg shadow-indigo-500/20"
                : "text-slate-400 hover:bg-studio-card hover:text-slate-100"
            }`}
          >
            <Icon className="h-4 w-4 shrink-0" />
            <span className="truncate">{item.label}</span>
          </button>
        );
      })}
    </nav>
  );

  return (
    <>
      {/* Mobile Header */}
      <div className="flex items-center justify-between border-b border-studio-border bg-studio-panel px-4 py-3 lg:hidden">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-studio-accent">
            <Sparkles className="h-4 w-4 text-white" />
          </div>
          <span className="font-semibold tracking-tight text-white">DubForge AI</span>
        </div>
        <button
          onClick={() => setMobileOpen(!mobileOpen)}
          className="rounded-lg p-2 text-slate-300 hover:bg-studio-card"
          aria-label="Toggle navigation"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="border-b border-studio-border bg-studio-panel lg:hidden">
          {renderLinks()}
        </div>
      )}

      {/* Desktop Sidebar */}
      <aside className="hidden w-64 shrink-0 flex-col border-r border-studio-border bg-studio-panel lg:flex">
        <div className="flex items-center gap-3 border-b border-studio-border px-5 py-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-indigo-500 to-cyan-500 shadow-lg shadow-indigo-500/25">
            <Sparkles className="h-5 w-5 text-white" />
          </div>
          <div>
            <div className="text-base font-bold tracking-tight text-white">DubForge AI</div>
            <div className="text-[11px] text-slate-400">Translation & Voice Studio</div>
          </div>
        </div>

        {renderLinks()}

        {activeProjectTitle && (
          <div className="m-3 rounded-xl border border-studio-border bg-studio-card/70 p-3">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
              Active Workspace
            </div>
            <div className="mt-1 truncate text-xs font-medium text-indigo-300">
              {activeProjectTitle}
            </div>
          </div>
        )}
      </aside>
    </>
  );
}
