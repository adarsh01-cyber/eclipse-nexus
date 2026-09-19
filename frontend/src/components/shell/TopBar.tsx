"use client";

import * as React from "react";
import { Menu, ShieldCheck, Bell } from "lucide-react";
import { cn } from "@/components/ui/cn";
import type { Project } from "@/types/api";

interface TopBarProps {
  projectName: string | null;
  projects: Project[] | null;
  selectedProjectId: number | null;
  onSelectProject: (id: number | null) => void;
  unackAlertCount: number;
  onMenuClick?: () => void;
  onAlertsClick?: () => void;
}

/**
 * TopBar — 56px header with logo, project selector dropdown, and alert
 * bell with count.
 *
 * Layer 3: the project selector is now functional. Changing it sets
 * `selectedProjectId` in the UI store, which triggers a viewport-aware
 * refetch of parcels + stats with the `project_id` filter applied.
 */
export function TopBar({
  projectName,
  projects,
  selectedProjectId,
  onSelectProject,
  unackAlertCount,
  onMenuClick,
  onAlertsClick,
}: TopBarProps) {
  return (
    <div className="flex h-full w-full items-center justify-between px-3">
      <div className="flex min-w-0 items-center gap-3">
        {/* Hamburger — visible only below md */}
        <button
          type="button"
          onClick={onMenuClick}
          className="rounded-md p-2 text-slate-600 hover:bg-slate-100 md:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-4 w-4" />
        </button>

        <div className="flex items-center gap-2">
          <div className="flex h-7 w-7 items-center justify-center rounded-md bg-slate-900 text-white">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div className="hidden flex-col leading-tight sm:flex">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-900">
              Eclipse Nexus
            </span>
            <span className="text-[10px] text-slate-500">
              Land Acquisition Command Center
            </span>
          </div>
        </div>

        <div className="mx-2 hidden h-6 w-px bg-slate-200 md:block" />

        {/* Layer 3: functional project selector */}
        <div className="hidden min-w-0 md:flex md:items-center md:gap-1.5">
          <span className="text-xs text-slate-500">Project:</span>
          <select
            value={selectedProjectId ?? ""}
            onChange={(e) => {
              const v = e.target.value;
              onSelectProject(v === "" ? null : Number(v));
            }}
            className="max-w-[200px] truncate rounded-md border border-slate-200 bg-white px-2 py-1 text-xs text-slate-900 focus:border-slate-400 focus:outline-none"
            aria-label="Filter by project"
          >
            <option value="">All projects</option>
            {projects?.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
          {projectName && selectedProjectId != null ? null : (
            <span className="text-[10px] text-slate-400">
              {projectName ?? "—"}
            </span>
          )}
        </div>
      </div>

      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={onAlertsClick}
          className={cn(
            "relative rounded-md p-2 text-slate-600 hover:bg-slate-100",
            unackAlertCount > 0 && "text-amber-700",
          )}
          aria-label={`Alerts: ${unackAlertCount} unacknowledged`}
        >
          <Bell className="h-4 w-4" />
          {unackAlertCount > 0 ? (
            <span
              className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-amber-500 px-1 text-[10px] font-semibold text-white"
              aria-hidden
            >
              {unackAlertCount > 99 ? "99+" : unackAlertCount}
            </span>
          ) : null}
        </button>
      </div>
    </div>
  );
}
